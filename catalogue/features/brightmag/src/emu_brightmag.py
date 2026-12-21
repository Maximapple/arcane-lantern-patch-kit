#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 Maximapple
"""Standalone Unicorn ARM64 harness for the `brightmag` catalogue feature.

Status: OFFLINE-EMULATED ONLY — not yet tested on physical hardware.

Optional dependency: `unicorn` (e.g. `pip install unicorn`). This script is NOT
imported by `catalogue/tools/` or `catalogue/tests/`, which remain stdlib-only.

For every `catalogue/cameras/*/*/brightmag.json` and matching `appFw.so`:
  1. Verifies the `appFw.so` SHA-256 and every `app` `write` op's stock bytes.
  2. `fm_rodata` mode (11 bodies):
     - Maps the real `feature_manager` getter, its `.rodata` table (stock vs
       patched), and a mocked `feature_index` global word.
     - Executes the getter: stock returns `1`, patched returns `0`.
     - Executes the caller (`bl getter; cbnz w0, target`): stock takes the
       skip branch, patched falls through to `caller + 8`.
  3. `code_branch` mode (3 bodies):
     - Verifies `site - 8` is a `bl` to `helper`.
     - Executes `site - 4 .. site + 0x14` (`tst w0, #0xff; b.ne +0x18; ...`)
       with mocked `x20` vtable memory:
       - With `w0 = 1`: stock takes `b.ne +0x18` (skip), patched falls through
         to `vtable + 0x10` with `x0 == x20`.
       - With `w0 = 0`: both stock and patched reach `vtable + 0x10`.

Usage:
    python catalogue/features/brightmag/src/emu_brightmag.py --firmware-root DIR
    AL_FIRMWARE_ROOT=DIR python catalogue/features/brightmag/src/emu_brightmag.py
"""

import argparse
import os
import struct
import sys
from pathlib import Path

from unicorn import (
    UC_ARCH_ARM64,
    UC_HOOK_CODE,
    UC_MODE_ARM,
    UC_PROT_ALL,
    UC_PROT_EXEC,
    UC_PROT_READ,
    Uc,
)
from unicorn.arm64_const import (
    UC_ARM64_REG_LR,
    UC_ARM64_REG_PC,
    UC_ARM64_REG_SP,
    UC_ARM64_REG_W0,
    UC_ARM64_REG_X0,
    UC_ARM64_REG_X20,
)

CATALOGUE = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(CATALOGUE / "tools"))
import catalib  # noqa: E402

PAGE = 0x1000
STOP_ADDR = 0x1000
OPEN_SENTINEL = 0x2000
STACK_BASE = 0x10000
MOCK_OBJ = 0x20000
MOCK_VTABLE = 0x21000


def _align_down(addr):
    return addr & ~(PAGE - 1)


def _align_up(addr):
    return (addr + PAGE - 1) & ~(PAGE - 1)


def _map_range(uc, mapped, addr, size, perms):
    start = _align_down(addr)
    end = _align_up(addr + size)
    for page in range(start, end, PAGE):
        if page not in mapped:
            uc.mem_map(page, PAGE, perms)
            mapped.add(page)


def _new_uc():
    uc = Uc(UC_ARCH_ARM64, UC_MODE_ARM)
    mapped = set()
    _map_range(uc, mapped, STOP_ADDR, PAGE, UC_PROT_READ | UC_PROT_EXEC)
    _map_range(uc, mapped, OPEN_SENTINEL, PAGE, UC_PROT_READ | UC_PROT_EXEC)
    _map_range(uc, mapped, STACK_BASE, PAGE, UC_PROT_ALL)
    uc.reg_write(UC_ARM64_REG_SP, STACK_BASE + PAGE - 0x100)
    uc.reg_write(UC_ARM64_REG_LR, STOP_ADDR)
    return uc, mapped


def _decode_cbnz_target(word, pc):
    if (word & 0xFF000000) != 0x35000000:
        raise AssertionError("expected cbnz wN, target, got %#x at %#x" % (word, pc))
    imm19 = (word >> 5) & 0x7FFFF
    if imm19 & (1 << 18):
        imm19 -= 1 << 19
    return pc + (imm19 << 2)


def _decode_ldrsw_uimm(word, pc):
    if (word & 0xFFC00000) != 0xB9800000:
        raise AssertionError("expected ldrsw xD, [xN, #imm], got %#x at %#x" % (word, pc))
    return ((word >> 10) & 0xFFF) << 2


def _run_fm_rodata(label, inp, elf, writes):
    getter = int(inp["getter"], 16)
    caller = int(inp["caller"], 16)
    table = int(inp["table"], 16)
    site = int(inp["site"], 16)
    feat_idx = inp["feature_index"]

    adrp = catalib.a64_adrp(elf.u32(getter), getter)
    if adrp is None or adrp[0] != 0:
        raise AssertionError("%s: getter+0 is not adrp x0" % label)
    global_addr = adrp[1] + _decode_ldrsw_uimm(elf.u32(getter + 4), getter + 4)

    table_size = (feat_idx + 2) * 4
    table_stock = elf.at(table, table_size)
    table_patched = bytearray(table_stock)
    new_b = writes[site]
    off = site - table
    table_patched[off:off + len(new_b)] = new_b
    table_patched = bytes(table_patched)

    getter_code = elf.at(getter, 24)
    caller_code = elf.at(caller, 8)
    cbnz_target = _decode_cbnz_target(elf.u32(caller + 4), caller + 4)

    results = {}
    for variant, tbl_bytes in (("stock", table_stock), ("patched", table_patched)):
        # 1. Execute getter directly
        uc, mapped = _new_uc()
        _map_range(uc, mapped, getter, 24, UC_PROT_READ | UC_PROT_EXEC)
        _map_range(uc, mapped, table, table_size, UC_PROT_READ)
        _map_range(uc, mapped, global_addr, 4, UC_PROT_ALL)
        uc.mem_write(getter, getter_code)
        uc.mem_write(table, tbl_bytes)
        uc.mem_write(global_addr, struct.pack("<i", feat_idx))
        uc.emu_start(getter, STOP_ADDR, count=32)
        if uc.reg_read(UC_ARM64_REG_PC) != STOP_ADDR:
            raise AssertionError("%s: %s getter did not return to LR" % (label, variant))
        g_ret = uc.reg_read(UC_ARM64_REG_W0)

        # 2. Execute caller: bl getter; cbnz w0, cbnz_target
        uc, mapped = _new_uc()
        _map_range(uc, mapped, getter, 24, UC_PROT_READ | UC_PROT_EXEC)
        _map_range(uc, mapped, caller, 8, UC_PROT_READ | UC_PROT_EXEC)
        _map_range(uc, mapped, table, table_size, UC_PROT_READ)
        _map_range(uc, mapped, global_addr, 4, UC_PROT_ALL)
        uc.mem_write(getter, getter_code)
        uc.mem_write(caller, caller_code)
        uc.mem_write(table, tbl_bytes)
        uc.mem_write(global_addr, struct.pack("<i", feat_idx))
        # Step through bl getter, getter body (6 insns), and cbnz (total 8 insns)
        uc.emu_start(caller, STOP_ADDR, count=8)
        end_pc = uc.reg_read(UC_ARM64_REG_PC)
        results[variant] = (g_ret, end_pc)

    if results["stock"] != (1, cbnz_target):
        raise AssertionError(
            "%s: stock unexpected result %r (expected (1, %#x))"
            % (label, results["stock"], cbnz_target)
        )
    if results["patched"] != (0, caller + 8):
        raise AssertionError(
            "%s: patched unexpected result %r (expected (0, %#x))"
            % (label, results["patched"], caller + 8)
        )
    return "fm_rodata idx=%d getter 1->0, caller skip->fallthrough" % feat_idx


def _run_code_branch(label, inp, elf, writes):
    helper = int(inp["helper"], 16)
    site = int(inp["site"], 16)
    if catalib.a64_bl(elf.u32(site - 8), site - 8) != helper:
        raise AssertionError("%s: site-8 does not BL to helper %#x" % (label, helper))

    # site - 4: tst w0, #0xff
    # site:     b.ne +0x18 (patched: nop)
    # site + 4: ldr x0, [x20]; ldr x1, [x0, #0x10]; mov x0, x20; blr x1
    start = site - 4
    skip_target = site + 0x18
    code_stock = elf.at(start, 24)
    code_patched = bytearray(code_stock)
    new_b = writes[site]
    off = site - start
    code_patched[off:off + len(new_b)] = new_b
    code_patched = bytes(code_patched)

    def run_once(code_bytes, w0_in):
        uc, mapped = _new_uc()
        _map_range(uc, mapped, start, len(code_bytes), UC_PROT_READ | UC_PROT_EXEC)
        _map_range(uc, mapped, skip_target, 4, UC_PROT_READ | UC_PROT_EXEC)
        _map_range(uc, mapped, MOCK_OBJ, 16, UC_PROT_ALL)
        _map_range(uc, mapped, MOCK_VTABLE, 32, UC_PROT_ALL)
        uc.mem_write(start, code_bytes)
        uc.mem_write(MOCK_OBJ, struct.pack("<Q", MOCK_VTABLE))
        uc.mem_write(MOCK_VTABLE + 0x10, struct.pack("<Q", OPEN_SENTINEL))
        uc.reg_write(UC_ARM64_REG_W0, w0_in)
        uc.reg_write(UC_ARM64_REG_X20, MOCK_OBJ)

        def _stop_hook(mu, address, _size, _user_data):
            if address in (OPEN_SENTINEL, skip_target):
                mu.emu_stop()

        uc.hook_add(UC_HOOK_CODE, _stop_hook)
        uc.emu_start(start, 0, count=16)
        return uc.reg_read(UC_ARM64_REG_PC), uc.reg_read(UC_ARM64_REG_X0)

    s_pc1, _ = run_once(code_stock, w0_in=1)
    p_pc1, p_x01 = run_once(code_patched, w0_in=1)
    if s_pc1 != skip_target:
        raise AssertionError(
            "%s: stock w0=1 landed at %#x, expected skip %#x" % (label, s_pc1, skip_target)
        )
    if p_pc1 != OPEN_SENTINEL or p_x01 != MOCK_OBJ:
        raise AssertionError(
            "%s: patched w0=1 landed at (%#x, x0=%#x), expected (%#x, %#x)"
            % (label, p_pc1, p_x01, OPEN_SENTINEL, MOCK_OBJ)
        )

    s_pc0, s_x00 = run_once(code_stock, w0_in=0)
    p_pc0, p_x00 = run_once(code_patched, w0_in=0)
    if (s_pc0, s_x00) != (OPEN_SENTINEL, MOCK_OBJ) or (p_pc0, p_x00) != (OPEN_SENTINEL, MOCK_OBJ):
        raise AssertionError("%s: w0=0 open path changed: stock=(%#x,%#x) patched=(%#x,%#x)" % (label, s_pc0, s_x00, p_pc0, p_x00))

    return "code_branch w0=1 skip->vtable+0x10, w0=0 unchanged"


def verify_body(json_path, fw_root):
    doc = catalib.load_json(json_path)
    label = "%s/%s" % (doc["model"], doc["firmware"])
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

    inp = doc["inputs"]
    mode = inp.get("mode", "fm_rodata")
    if mode == "fm_rodata":
        detail = _run_fm_rodata(label, inp, elf, writes)
    elif mode == "code_branch":
        detail = _run_code_branch(label, inp, elf, writes)
    else:
        raise AssertionError("%s: unsupported mode %r" % (label, mode))
    return label, mode, detail


def main(argv=None):
    ap = argparse.ArgumentParser(description="Unicorn ARM64 harness for brightmag.")
    ap.add_argument(
        "--firmware-root",
        default=os.environ.get("AL_FIRMWARE_ROOT"),
        help="Root directory of extracted firmwares (default: $AL_FIRMWARE_ROOT).",
    )
    args = ap.parse_args(argv)
    if not args.firmware_root:
        ap.error("provide --firmware-root DIR or set AL_FIRMWARE_ROOT")

    fw_root = Path(args.firmware_root)
    files = sorted((CATALOGUE / "cameras").glob("*/*/brightmag.json"))
    if not files:
        print("No brightmag.json files found.", file=sys.stderr)
        return 1

    counts = {"fm_rodata": 0, "code_branch": 0}
    for path in files:
        label, mode, detail = verify_body(path, fw_root)
        counts[mode] = counts.get(mode, 0) + 1
        print("PASS %-15s %s" % (label, detail))

    print(
        "\nbrightmag: %d/%d bodies passed (fm_rodata=%d, code_branch=%d; OFFLINE-EMULATED ONLY)"
        % (sum(counts.values()), len(files), counts["fm_rodata"], counts["code_branch"])
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
