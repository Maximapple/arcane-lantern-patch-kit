#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 Maximapple
"""Standalone Unicorn ARM64 harness for the `cardspeed-off` catalogue feature.

Status: OFFLINE-EMULATED ONLY — not yet tested on physical hardware.

Optional dependency: `unicorn` (e.g. `pip install unicorn`). This script is NOT
imported by `catalogue/tools/` or `catalogue/tests/`, which remain stdlib-only.

For every `catalogue/cameras/*/*/cardspeed-off.json` and matching `appFw.so`:
  1. Verifies the `appFw.so` SHA-256 and every `app` `write` op's stock bytes.
  2. Executes `inhibit_map` in Unicorn (stock vs patched):
     - bitmask 0x0    -> 0 stock, 0 patched
     - bitmask 0x400  -> 1 stock, 1 patched (non-speed inhibit preserved)
     - bitmask 0x800  -> 2 stock, 0 patched
     - bitmask 0x1000 -> 3 stock, 0 patched
     - bitmask 0x2000 -> 4 stock, 0 patched
     - bitmask 0x4000 -> 5 stock, 0 patched
     - bitmask 0x8000 -> 6 stock, 0 patched
  3. Executes both Slot 1 and Slot 2 `bl + 8` wrapper sequences
     (`ldrb w0, [x21, #0xc]; cmp w0, #0; csel w0, wzr, w6, ne` -> 3x `nop`)
     with mocked `x21` memory and confirms the patched wrapper leaves `w0`
     unchanged from `inhibit_map`.

Usage:
    python catalogue/features/cardspeed-off/src/emu_cardspeed_off.py --firmware-root DIR
    AL_FIRMWARE_ROOT=DIR python catalogue/features/cardspeed-off/src/emu_cardspeed_off.py
"""

import argparse
import os
import sys
from pathlib import Path

from unicorn import UC_ARCH_ARM64, UC_MODE_ARM, UC_PROT_ALL, UC_PROT_READ, UC_PROT_EXEC, Uc
from unicorn.arm64_const import (
    UC_ARM64_REG_LR,
    UC_ARM64_REG_PC,
    UC_ARM64_REG_SP,
    UC_ARM64_REG_W0,
    UC_ARM64_REG_W6,
    UC_ARM64_REG_X0,
    UC_ARM64_REG_X21,
)

CATALOGUE = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(CATALOGUE / "tools"))
import catalib  # noqa: E402

PAGE = 0x1000
STOP_ADDR = 0x1000
STACK_BASE = 0x10000
MOCK_BASE = 0x20000

INHIBIT_CASES = [
    (0x0, 0, 0),
    (0x400, 1, 1),
    (0x800, 2, 0),
    (0x1000, 3, 0),
    (0x2000, 4, 0),
    (0x4000, 5, 0),
    (0x8000, 6, 0),
]


def _align_down(addr):
    return addr & ~(PAGE - 1)


def _align_up(addr):
    return (addr + PAGE - 1) & ~(PAGE - 1)


def _new_uc():
    uc = Uc(UC_ARCH_ARM64, UC_MODE_ARM)
    uc.mem_map(STOP_ADDR, PAGE, UC_PROT_READ | UC_PROT_EXEC)
    uc.mem_map(STACK_BASE, PAGE, UC_PROT_ALL)
    uc.mem_map(MOCK_BASE, PAGE, UC_PROT_ALL)
    uc.reg_write(UC_ARM64_REG_SP, STACK_BASE + PAGE - 0x100)
    uc.reg_write(UC_ARM64_REG_LR, STOP_ADDR)
    return uc


def _map_code(uc, addr, data):
    start = _align_down(addr)
    end = _align_up(addr + len(data))
    uc.mem_map(start, end - start, UC_PROT_READ | UC_PROT_EXEC)
    uc.mem_write(addr, data)


def _patch_slice(base_addr, raw, writes):
    buf = bytearray(raw)
    end = base_addr + len(raw)
    for va, new_b in writes.items():
        if base_addr <= va and va + len(new_b) <= end:
            off = va - base_addr
            buf[off:off + len(new_b)] = new_b
    return bytes(buf)


def _run_inhibit_map(imap_va, code_bytes, bitmask):
    uc = _new_uc()
    _map_code(uc, imap_va, code_bytes)
    uc.reg_write(UC_ARM64_REG_X0, bitmask)
    uc.emu_start(imap_va, STOP_ADDR, count=64)
    if uc.reg_read(UC_ARM64_REG_PC) != STOP_ADDR:
        raise AssertionError(
            "inhibit_map at %#x did not return to LR for mask %#x" % (imap_va, bitmask)
        )
    return uc.reg_read(UC_ARM64_REG_W0)


def _run_slot_wrapper(wrap_va, code_bytes, w0_in, w6_in, flag_byte):
    uc = _new_uc()
    _map_code(uc, wrap_va, code_bytes)
    uc.mem_write(MOCK_BASE + 0xC, bytes([flag_byte]))
    uc.reg_write(UC_ARM64_REG_X21, MOCK_BASE)
    uc.reg_write(UC_ARM64_REG_W0, w0_in)
    uc.reg_write(UC_ARM64_REG_W6, w6_in)
    end = wrap_va + len(code_bytes)
    uc.emu_start(wrap_va, end, count=16)
    if uc.reg_read(UC_ARM64_REG_PC) != end:
        raise AssertionError("slot wrapper at %#x did not fall through to %#x" % (wrap_va, end))
    return uc.reg_read(UC_ARM64_REG_W0)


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
    imap_va = int(inp["inhibit_map"], 16)
    imap_stock = elf.at(imap_va, 56)
    imap_patched = _patch_slice(imap_va, imap_stock, writes)

    for mask, exp_stock, exp_patched in INHIBIT_CASES:
        got_stock = _run_inhibit_map(imap_va, imap_stock, mask)
        got_patched = _run_inhibit_map(imap_va, imap_patched, mask)
        if got_stock != exp_stock:
            raise AssertionError(
                "%s: inhibit_map stock(%#x) = %d, expected %d" % (label, mask, got_stock, exp_stock)
            )
        if got_patched != exp_patched:
            raise AssertionError(
                "%s: inhibit_map patched(%#x) = %d, expected %d"
                % (label, mask, got_patched, exp_patched)
            )

    for slot_key in ("slot1_bl", "slot2_bl"):
        wrap_va = int(inp[slot_key], 16) + 8
        wrap_stock = elf.at(wrap_va, 12)
        wrap_patched = _patch_slice(wrap_va, wrap_stock, writes)

        # flag=0: stock overrides w0 with w6 (9); patched leaves w0 unchanged (0)
        s0 = _run_slot_wrapper(wrap_va, wrap_stock, w0_in=0, w6_in=9, flag_byte=0)
        p0 = _run_slot_wrapper(wrap_va, wrap_patched, w0_in=0, w6_in=9, flag_byte=0)
        if s0 != 9 or p0 != 0:
            raise AssertionError(
                "%s: %s (flag=0, w0=0, w6=9): stock=%d patched=%d (expected 9, 0)"
                % (label, slot_key, s0, p0)
            )

        # flag=1: stock zeroes w0; patched leaves w0 unchanged (1, e.g. from 0x400)
        s1 = _run_slot_wrapper(wrap_va, wrap_stock, w0_in=1, w6_in=9, flag_byte=1)
        p1 = _run_slot_wrapper(wrap_va, wrap_patched, w0_in=1, w6_in=9, flag_byte=1)
        if s1 != 0 or p1 != 1:
            raise AssertionError(
                "%s: %s (flag=1, w0=1, w6=9): stock=%d patched=%d (expected 0, 1)"
                % (label, slot_key, s1, p1)
            )

    return label, len(INHIBIT_CASES), 2


def main(argv=None):
    ap = argparse.ArgumentParser(description="Unicorn ARM64 harness for cardspeed-off.")
    ap.add_argument(
        "--firmware-root",
        default=os.environ.get("AL_FIRMWARE_ROOT"),
        help="Root directory of extracted firmwares (default: $AL_FIRMWARE_ROOT).",
    )
    args = ap.parse_args(argv)
    if not args.firmware_root:
        ap.error("provide --firmware-root DIR or set AL_FIRMWARE_ROOT")

    fw_root = Path(args.firmware_root)
    files = sorted((CATALOGUE / "cameras").glob("*/*/cardspeed-off.json"))
    if not files:
        print("No cardspeed-off.json files found.", file=sys.stderr)
        return 1

    passed = 0
    for path in files:
        label, n_masks, n_slots = verify_body(path, fw_root)
        print("PASS %-15s inhibit_map=%d/%d masks  slots=%d/%d wrappers" % (label, n_masks, n_masks, n_slots, n_slots))
        passed += 1

    print("\ncardspeed-off: %d/%d bodies passed (OFFLINE-EMULATED ONLY)" % (passed, len(files)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
