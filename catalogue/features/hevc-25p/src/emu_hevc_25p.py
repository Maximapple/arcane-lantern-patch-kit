#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 Maximapple
"""Standalone Unicorn ARM64 harness for the `hevc-25p` catalogue feature.

Status: OFFLINE-EMULATED ONLY — not yet tested on physical hardware (see the
feature README for upstream camera notes on ILME-FX2/1.01 and ILCE-7M4/6.02).

Optional dependency: `unicorn` (e.g. `pip install unicorn`). This script is NOT
imported by `catalogue/tools/` or `catalogue/tests/`, which remain stdlib-only.

For every `catalogue/cameras/*/*/hevc-25p.json` and matching `appFw.so`:
  1. Verifies the `appFw.so` SHA-256 and every `app` `write` op's stock bytes.
  2. Skips non-`app` ops explicitly (e.g. `avcam` guards on `ILCE-7M4/6.02` and
     `ILCE-7CM2/2.01`; no non-`app` `write` ops exist in the catalogue).
  3. Executes every `app` `write` op together with its immediately following
     instruction in Unicorn (stock vs patched):
     - Record path (`mov w0, #2` -> `mov w0, #7; b <target>`): confirms `w0`
       changes from `2` (VideoParamComb 2, AVC 4:2:2 10-bit) to `7` (HEVC 4:2:2
       10-bit) and control transfers to the exact `b <target>` address.
     - Status path (`mov w0, #2` -> `mov w0, #7; str w0, [x19]`): confirms both
       `w0` and `*(uint32_t *)x19` change from `2` to `7`.

Scope note: this harness emulates only those isolated 2-instruction `appFw.so`
selector sites and their immediate handoff; it does not emulate the encoder,
container muxer, or `avcam` coprocessor image.

Usage:
    python catalogue/features/hevc-25p/src/emu_hevc_25p.py --firmware-root DIR
    AL_FIRMWARE_ROOT=DIR python catalogue/features/hevc-25p/src/emu_hevc_25p.py
"""

import argparse
import os
import struct
import sys
from pathlib import Path

from unicorn import UC_ARCH_ARM64, UC_MODE_ARM, UC_PROT_ALL, UC_PROT_EXEC, UC_PROT_READ, Uc
from unicorn.arm64_const import (
    UC_ARM64_REG_PC,
    UC_ARM64_REG_W0,
    UC_ARM64_REG_X19,
)

CATALOGUE = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(CATALOGUE / "tools"))
import catalib  # noqa: E402

PAGE = 0x1000
MOCK_X19 = 0x20000

MOV_W0_2 = struct.pack("<I", 0x52800040)
MOV_W0_7 = struct.pack("<I", 0x528000E0)
STR_W0_X19 = 0xB9000260  # str w0, [x19]


def _align_down(addr):
    return addr & ~(PAGE - 1)


def _align_up(addr):
    return (addr + PAGE - 1) & ~(PAGE - 1)


def _decode_b_target(word, pc):
    if (word & 0xFC000000) != 0x14000000:
        return None
    imm26 = word & 0x3FFFFFF
    if imm26 & (1 << 25):
        imm26 -= 1 << 26
    return pc + (imm26 << 2)


def _map_code_and_target(uc, va, code_bytes, extra_va=None):
    pages = set()
    for a in range(_align_down(va), _align_up(va + len(code_bytes)), PAGE):
        pages.add(a)
    if extra_va is not None:
        pages.add(_align_down(extra_va))
    for p in sorted(pages):
        uc.mem_map(p, PAGE, UC_PROT_READ | UC_PROT_EXEC)
    uc.mem_write(va, code_bytes)


def _run_branch_site(va, insn_bytes, next_bytes, target):
    uc = Uc(UC_ARCH_ARM64, UC_MODE_ARM)
    _map_code_and_target(uc, va, insn_bytes + next_bytes, extra_va=target)
    uc.reg_write(UC_ARM64_REG_W0, 0xFF)
    uc.emu_start(va, target, count=2)
    return uc.reg_read(UC_ARM64_REG_W0), uc.reg_read(UC_ARM64_REG_PC)


def _run_store_site(va, insn_bytes, next_bytes):
    uc = Uc(UC_ARCH_ARM64, UC_MODE_ARM)
    _map_code_and_target(uc, va, insn_bytes + next_bytes)
    uc.mem_map(MOCK_X19, PAGE, UC_PROT_ALL)
    uc.mem_write(MOCK_X19, struct.pack("<I", 0xFFFFFFFF))
    uc.reg_write(UC_ARM64_REG_W0, 0xFF)
    uc.reg_write(UC_ARM64_REG_X19, MOCK_X19)
    uc.emu_start(va, va + 8, count=2)
    stored = struct.unpack("<I", uc.mem_read(MOCK_X19, 4))[0]
    return uc.reg_read(UC_ARM64_REG_W0), stored, uc.reg_read(UC_ARM64_REG_PC)


def verify_body(json_path, fw_root):
    doc = catalib.load_json(json_path)
    label = "%s/%s" % (doc["model"], doc["firmware"])
    fw = catalib.load_toml(json_path.parent / "firmware.toml")
    fw_dir = catalib.firmware_dir(fw, firmware_root=fw_root)
    blob = catalib.read_files(fw, ["appFw.so"], fw_dir)["appFw.so"]
    elf = catalib.Elf(blob)

    app_writes = []
    skipped_non_app_guards = 0
    skipped_non_app_writes = 0
    for mod in doc["target"]["modules"]:
        for op in mod["ops"]:
            if op["space"] != "app":
                if op["op"] == "write":
                    skipped_non_app_writes += 1
                else:
                    skipped_non_app_guards += 1
                continue
            if op["op"] == "write":
                va = int(op["addr"], 16)
                old_b = bytes.fromhex(op["old"])
                new_b = bytes.fromhex(op["new"])
                actual = elf.at(va, len(old_b))
                if actual != old_b:
                    raise AssertionError(
                        "%s: stock mismatch at %#x (got %s, expected %s)"
                        % (label, va, actual.hex(), old_b.hex())
                    )
                app_writes.append((va, old_b, new_b))

    if not app_writes:
        raise AssertionError("%s: no app write ops found" % label)

    kinds = []
    for va, old_b, new_b in app_writes:
        if old_b != MOV_W0_2 or new_b != MOV_W0_7:
            raise AssertionError(
                "%s: site %#x unexpected opcode change %s -> %s (expected mov w0,#2 -> mov w0,#7)"
                % (label, va, old_b.hex(), new_b.hex())
            )
        next_b = elf.at(va + 4, 4)
        next_w = struct.unpack_from("<I", next_b, 0)[0]
        b_target = _decode_b_target(next_w, va + 4)
        if b_target is not None:
            s_w0, s_pc = _run_branch_site(va, old_b, next_b, b_target)
            p_w0, p_pc = _run_branch_site(va, new_b, next_b, b_target)
            if (s_w0, s_pc) != (2, b_target) or (p_w0, p_pc) != (7, b_target):
                raise AssertionError(
                    "%s: branch site %#x: stock=(%d, %#x) patched=(%d, %#x) expected (2/7, %#x)"
                    % (label, va, s_w0, s_pc, p_w0, p_pc, b_target)
                )
            kinds.append("b->%#x" % b_target)
        elif next_w == STR_W0_X19:
            s_w0, s_mem, s_pc = _run_store_site(va, old_b, next_b)
            p_w0, p_mem, p_pc = _run_store_site(va, new_b, next_b)
            if (s_w0, s_mem, s_pc) != (2, 2, va + 8) or (p_w0, p_mem, p_pc) != (7, 7, va + 8):
                raise AssertionError(
                    "%s: store site %#x: stock=(%d, mem=%d, %#x) patched=(%d, mem=%d, %#x)"
                    % (label, va, s_w0, s_mem, s_pc, p_w0, p_mem, p_pc)
                )
            kinds.append("str [x19]")
        else:
            raise AssertionError(
                "%s: site %#x has unexpected following instruction %#x" % (label, va, next_w)
            )

    return label, len(app_writes), kinds, skipped_non_app_guards, skipped_non_app_writes


def main(argv=None):
    ap = argparse.ArgumentParser(description="Unicorn ARM64 harness for hevc-25p.")
    ap.add_argument(
        "--firmware-root",
        default=os.environ.get("AL_FIRMWARE_ROOT"),
        help="Root directory of extracted firmwares (default: $AL_FIRMWARE_ROOT).",
    )
    args = ap.parse_args(argv)
    if not args.firmware_root:
        ap.error("provide --firmware-root DIR or set AL_FIRMWARE_ROOT")

    fw_root = Path(args.firmware_root)
    files = sorted((CATALOGUE / "cameras").glob("*/*/hevc-25p.json"))
    if not files:
        print("No hevc-25p.json files found.", file=sys.stderr)
        return 1

    total_sites = 0
    for path in files:
        label, n_sites, kinds, skip_g, skip_w = verify_body(path, fw_root)
        total_sites += n_sites
        skip_note = ""
        if skip_g or skip_w:
            skip_note = " (skipped non-app: %d guards, %d writes)" % (skip_g, skip_w)
        print("PASS %-15s sites=%d/%d [%s]%s" % (label, n_sites, n_sites, ", ".join(kinds), skip_note))

    print(
        "\nhevc-25p: %d/%d bodies passed (%d/%d appFw.so write sites; OFFLINE-EMULATED ONLY)"
        % (len(files), len(files), total_sites, total_sites)
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
