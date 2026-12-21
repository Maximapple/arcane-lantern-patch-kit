#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 Maximapple
"""Standalone Unicorn ARM64 harness for the `third-party-battery-pct` feature.

Status: OFFLINE-EMULATED ONLY — not yet tested on physical hardware.

Optional dependency: `unicorn` (e.g. `pip install unicorn`). This script is NOT
imported by `catalogue/tools/` or `catalogue/tests/`, which remain stdlib-only.

For every `catalogue/cameras/*/*/third-party-battery-pct.json` and matching `appFw.so`:
  1. Verifies the `appFw.so` SHA-256 and every `app` `write` op's stock bytes.
  2. Executes every `pct_sites` instruction in Unicorn (stock `ldrb wD, [xN, #imm]`
     vs patched `mov wD, #0`) with mocked struct memory:
     - When struct byte `[xN + imm] == 1` (NG flag set): stock loads `1` into `wD`,
       patched sets `wD = 0`.
     - When struct byte `[xN + imm] == 0` (authentic / OK): both load `0`.

Usage:
    python catalogue/features/third-party-battery-pct/src/emu_battery_pct.py --firmware-root DIR
    AL_FIRMWARE_ROOT=DIR python catalogue/features/third-party-battery-pct/src/emu_battery_pct.py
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
    UC_ARM64_REG_W1,
    UC_ARM64_REG_W2,
    UC_ARM64_REG_W3,
    UC_ARM64_REG_W4,
    UC_ARM64_REG_W5,
    UC_ARM64_REG_W6,
    UC_ARM64_REG_W7,
    UC_ARM64_REG_W8,
    UC_ARM64_REG_W9,
    UC_ARM64_REG_W10,
    UC_ARM64_REG_W11,
    UC_ARM64_REG_W12,
    UC_ARM64_REG_W13,
    UC_ARM64_REG_W14,
    UC_ARM64_REG_W15,
    UC_ARM64_REG_W16,
    UC_ARM64_REG_W17,
    UC_ARM64_REG_W18,
    UC_ARM64_REG_W19,
    UC_ARM64_REG_W20,
    UC_ARM64_REG_W21,
    UC_ARM64_REG_W22,
    UC_ARM64_REG_W23,
    UC_ARM64_REG_W24,
    UC_ARM64_REG_W25,
    UC_ARM64_REG_W26,
    UC_ARM64_REG_W27,
    UC_ARM64_REG_W28,
    UC_ARM64_REG_W29,
    UC_ARM64_REG_W30,
    UC_ARM64_REG_X0,
    UC_ARM64_REG_X1,
    UC_ARM64_REG_X2,
    UC_ARM64_REG_X3,
    UC_ARM64_REG_X4,
    UC_ARM64_REG_X5,
    UC_ARM64_REG_X6,
    UC_ARM64_REG_X7,
    UC_ARM64_REG_X8,
    UC_ARM64_REG_X9,
    UC_ARM64_REG_X10,
    UC_ARM64_REG_X11,
    UC_ARM64_REG_X12,
    UC_ARM64_REG_X13,
    UC_ARM64_REG_X14,
    UC_ARM64_REG_X15,
    UC_ARM64_REG_X16,
    UC_ARM64_REG_X17,
    UC_ARM64_REG_X18,
    UC_ARM64_REG_X19,
    UC_ARM64_REG_X20,
    UC_ARM64_REG_X21,
    UC_ARM64_REG_X22,
    UC_ARM64_REG_X23,
    UC_ARM64_REG_X24,
    UC_ARM64_REG_X25,
    UC_ARM64_REG_X26,
    UC_ARM64_REG_X27,
    UC_ARM64_REG_X28,
    UC_ARM64_REG_X29,
    UC_ARM64_REG_X30,
)

CATALOGUE = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(CATALOGUE / "tools"))
import catalib  # noqa: E402

PAGE = 0x1000
MOCK_BASE = 0x20000

W_REGS = [
    UC_ARM64_REG_W0, UC_ARM64_REG_W1, UC_ARM64_REG_W2, UC_ARM64_REG_W3,
    UC_ARM64_REG_W4, UC_ARM64_REG_W5, UC_ARM64_REG_W6, UC_ARM64_REG_W7,
    UC_ARM64_REG_W8, UC_ARM64_REG_W9, UC_ARM64_REG_W10, UC_ARM64_REG_W11,
    UC_ARM64_REG_W12, UC_ARM64_REG_W13, UC_ARM64_REG_W14, UC_ARM64_REG_W15,
    UC_ARM64_REG_W16, UC_ARM64_REG_W17, UC_ARM64_REG_W18, UC_ARM64_REG_W19,
    UC_ARM64_REG_W20, UC_ARM64_REG_W21, UC_ARM64_REG_W22, UC_ARM64_REG_W23,
    UC_ARM64_REG_W24, UC_ARM64_REG_W25, UC_ARM64_REG_W26, UC_ARM64_REG_W27,
    UC_ARM64_REG_W28, UC_ARM64_REG_W29, UC_ARM64_REG_W30,
]

X_REGS = [
    UC_ARM64_REG_X0, UC_ARM64_REG_X1, UC_ARM64_REG_X2, UC_ARM64_REG_X3,
    UC_ARM64_REG_X4, UC_ARM64_REG_X5, UC_ARM64_REG_X6, UC_ARM64_REG_X7,
    UC_ARM64_REG_X8, UC_ARM64_REG_X9, UC_ARM64_REG_X10, UC_ARM64_REG_X11,
    UC_ARM64_REG_X12, UC_ARM64_REG_X13, UC_ARM64_REG_X14, UC_ARM64_REG_X15,
    UC_ARM64_REG_X16, UC_ARM64_REG_X17, UC_ARM64_REG_X18, UC_ARM64_REG_X19,
    UC_ARM64_REG_X20, UC_ARM64_REG_X21, UC_ARM64_REG_X22, UC_ARM64_REG_X23,
    UC_ARM64_REG_X24, UC_ARM64_REG_X25, UC_ARM64_REG_X26, UC_ARM64_REG_X27,
    UC_ARM64_REG_X28, UC_ARM64_REG_X29, UC_ARM64_REG_X30,
]


def _align_down(addr):
    return addr & ~(PAGE - 1)


def _align_up(addr):
    return (addr + PAGE - 1) & ~(PAGE - 1)


def _decode_ldrb_uimm(insn_bytes, va):
    word = struct.unpack_from("<I", insn_bytes, 0)[0]
    if (word & 0xFFC00000) != 0x39400000:
        raise AssertionError("site %#x: expected ldrb wD, [xN, #imm], got %#x" % (va, word))
    dst = word & 0x1F
    base = (word >> 5) & 0x1F
    imm = (word >> 10) & 0xFFF
    if dst == 31 or base == 31:
        raise AssertionError("site %#x: unsupported register encoding %#x" % (va, word))
    return dst, base, imm


def _run_site(va, insn_bytes, dst, base, imm, flag_byte):
    uc = Uc(UC_ARCH_ARM64, UC_MODE_ARM)
    start = _align_down(va)
    end = _align_up(va + 4)
    uc.mem_map(start, end - start, UC_PROT_READ | UC_PROT_EXEC)
    uc.mem_map(MOCK_BASE, PAGE, UC_PROT_ALL)
    uc.mem_write(va, insn_bytes)
    uc.mem_write(MOCK_BASE + imm, bytes([flag_byte]))
    uc.reg_write(X_REGS[base], MOCK_BASE)
    if base != dst:
        uc.reg_write(W_REGS[dst], 0xAA)
    uc.emu_start(va, va + 4, count=1)
    if uc.reg_read(UC_ARM64_REG_PC) != va + 4:
        raise AssertionError("site %#x: did not advance to %#x" % (va, va + 4))
    return uc.reg_read(W_REGS[dst])


def verify_body(json_path, fw_root):
    doc = catalib.load_json(json_path)
    label = "%s/%s" % (doc["model"], doc["firmware"])
    variant = doc["inputs"].get("variant", "pct_12")
    fw = catalib.load_toml(json_path.parent / "firmware.toml")
    fw_dir = catalib.firmware_dir(fw, firmware_root=fw_root)
    blob = catalib.read_files(fw, ["appFw.so"], fw_dir)["appFw.so"]
    elf = catalib.Elf(blob)

    writes = {}
    for mod in doc["target"]["modules"]:
        for op in mod["ops"]:
            if op["op"] == "write" and op["space"] == "app":
                va = int(op["addr"], 16)
                old_b = bytes.fromhex(op["old"])
                new_b = bytes.fromhex(op["new"])
                actual = elf.at(va, len(old_b))
                if actual != old_b:
                    raise AssertionError(
                        "%s: stock mismatch at %#x (got %s, expected %s)"
                        % (label, va, actual.hex(), old_b.hex())
                    )
                writes[va] = new_b

    pct_sites = [int(x, 16) for x in doc["inputs"]["pct_sites"]]
    if len(writes) != len(pct_sites):
        raise AssertionError(
            "%s: expected %d write ops, found %d" % (label, len(pct_sites), len(writes))
        )

    for va in pct_sites:
        stock_b = elf.at(va, 4)
        patched_b = writes[va]
        dst, base, imm = _decode_ldrb_uimm(stock_b, va)

        s1 = _run_site(va, stock_b, dst, base, imm, flag_byte=1)
        p1 = _run_site(va, patched_b, dst, base, imm, flag_byte=1)
        if s1 != 1 or p1 != 0:
            raise AssertionError(
                "%s: site %#x (flag=1): stock=%d patched=%d (expected 1, 0)" % (label, va, s1, p1)
            )

        s0 = _run_site(va, stock_b, dst, base, imm, flag_byte=0)
        p0 = _run_site(va, patched_b, dst, base, imm, flag_byte=0)
        if s0 != 0 or p0 != 0:
            raise AssertionError(
                "%s: site %#x (flag=0): stock=%d patched=%d (expected 0, 0)" % (label, va, s0, p0)
            )

    return label, variant, len(pct_sites)


def main(argv=None):
    ap = argparse.ArgumentParser(description="Unicorn ARM64 harness for third-party-battery-pct.")
    ap.add_argument(
        "--firmware-root",
        default=os.environ.get("AL_FIRMWARE_ROOT"),
        help="Root directory of extracted firmwares (default: $AL_FIRMWARE_ROOT).",
    )
    args = ap.parse_args(argv)
    if not args.firmware_root:
        ap.error("provide --firmware-root DIR or set AL_FIRMWARE_ROOT")

    fw_root = Path(args.firmware_root)
    files = sorted((CATALOGUE / "cameras").glob("*/*/third-party-battery-pct.json"))
    if not files:
        print("No third-party-battery-pct.json files found.", file=sys.stderr)
        return 1

    total_sites = 0
    for path in files:
        label, variant, n_sites = verify_body(path, fw_root)
        total_sites += n_sites
        print("PASS %-15s variant=%-9s sites=%d/%d" % (label, variant, n_sites, n_sites))

    print(
        "\nthird-party-battery-pct: %d/%d bodies passed (%d/%d sites; OFFLINE-EMULATED ONLY)"
        % (len(files), len(files), total_sites, total_sites)
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
