#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 Maximapple

"""Offline AArch64 Unicorn verification harness for maximapple.peaking-colour.

Requires the optional `unicorn` Python package.
Reads `extension.json` and all 16 `targets/*.json` files directly, checks every
guard and old-value byte against each body's unpacked `appFw.so`, executes the
real `vdf_set_peaking` switch dispatch (cases 0..3) in AArch64 Unicorn, verifies
stock + all 4 custom Red-slot presets (leaving Yellow/Blue/White untouched), and
confirms exact SHA-256 round-trip restoration.

Usage:
    python extensions/maximapple.peaking-colour/src/emu_peaking_colour.py --firmware-root <dir>
    AL_FIRMWARE_ROOT=<dir> python extensions/maximapple.peaking-colour/src/emu_peaking_colour.py
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import struct
import sys
from pathlib import Path

from unicorn import UC_ARCH_ARM64, UC_MODE_ARM, Uc
from unicorn import arm64_const as A64

EXT_DIR = Path(__file__).resolve().parent.parent

DIR_MAP = {
    ("ILCE-1", "4.00"): "a1_400",
    ("ILCE-1M2", "4.00"): "a1m2_400",
    ("ILCE-6700", "2.00"): "a6700_200",
    ("ILCE-7CM2", "2.01"): "a7c2_201",
    ("ILCE-7CR", "2.01"): "a7cr_201",
    ("ILCE-7M4", "6.02"): "a7iv_602",
    ("ILCE-7RM5", "4.00"): "a7r5_400",
    ("ILCE-7SM3", "5.01"): "a7s3_501",
    ("ILCE-9M3", "4.00"): "a9m3_400",
    ("ILME-FX2", "1.01"): "fx2_101",
    ("ILME-FX3", "7.02"): "fx3_702",
    ("ILME-FX30", "6.01"): "fx30_601",
    ("ILME-FX3A", "2.02"): "fx3a_202",
    ("ILME-FX6", "6.02"): "fx6_602",
    ("ZV-E1", "2.02"): "zve1_202",
    ("ZV-E10M2", "1.02"): "zve10m2_102",
}

STOCK_YCBCR = {
    0: (0x51, 0x5A, 0xF0),  # Red
    1: (0xD2, 0x10, 0x92),  # Yellow
    2: (0x1D, 0xFF, 0x53),  # Blue
    3: (0xEB, 0x80, 0x80),  # White
}

PRESET_YCBCR = {
    "cyan": (170, 166, 16),
    "neon-green": (145, 54, 34),
    "magenta": (106, 202, 222),
    "orange": (158, 44, 196),
}


def find_appfw(fw_root: Path, model: str, fw: str) -> Path:
    dirname = DIR_MAP[(model, fw)]
    for candidate in (
        fw_root / dirname / "0700_part_image/dev/nflasha15/lib/appFw.so",
        fw_root / dirname / "appFw.so",
        fw_root / f"{model}_{fw}" / "appFw.so",
    ):
        if candidate.is_file():
            return candidate
    raise FileNotFoundError(f"appFw.so not found for {model}@{fw} under {fw_root}")


def decode_switch_table_page(app: bytes, r0: int) -> tuple[int, int]:
    """Decode `adrp x0, page; add x0, x0, #off` at r0 - 0x28 .. r0 - 0x24."""
    adrp, add = struct.unpack_from("<2I", app, r0 - 0x28)
    assert (adrp & 0x9F000000) == 0x90000000, hex(adrp)
    immlo = (adrp >> 29) & 0x3
    immhi = (adrp >> 5) & 0x7FFFF
    imm = (immhi << 2) | immlo
    if imm & (1 << 20):
        imm -= 1 << 21
    page = ((r0 - 0x28) & ~0xFFF) + (imm << 12)
    off = (add >> 10) & 0xFFF
    return page, page + off


def emu_peaking_case(app: bytes, r0: int, stk_y: int, color_idx: int) -> tuple[int, int, int]:
    """Execute the real vdf_set_peaking switch dispatch and YCbCr stores in Unicorn."""
    tbl_page, _tbl_va = decode_switch_table_page(app, r0)
    code_base = (r0 - 0x100) & ~0xFFF
    code_end = (r0 + 0x200 + 0xFFF) & ~0xFFF
    data_base = tbl_page & ~0xFFF
    frame_base = 0x70000000
    x29 = frame_base + 0x400

    # Find stop addresses (each branch writes Y/Cb/Cr then either sets up IPC args or jumps to common epilogue).
    # In all 16 bodies, case 0 falls through to `add x3, x29, ...` at r0 + 0x18,
    # while cases 1..3 jump back to r0 + 0x18 via `b` right after their last store.
    stop_addr = r0 + 0x18

    mu = Uc(UC_ARCH_ARM64, UC_MODE_ARM)
    mu.mem_map(code_base, code_end - code_base)
    mu.mem_write(code_base, app[code_base:code_end])
    mu.mem_map(data_base, 0x2000)
    mu.mem_write(data_base, app[data_base:data_base + 0x2000])
    mu.mem_map(frame_base, 0x1000)

    mu.reg_write(A64.UC_ARM64_REG_W1, color_idx)
    mu.reg_write(A64.UC_ARM64_REG_X29, x29)
    mu.emu_start(r0 - 0x28, stop_addr, count=64)
    out = bytes(mu.mem_read(x29 + stk_y, 3))
    return (out[0], out[1], out[2])


def verify_target(fw_root: Path, entry: dict) -> int:
    model, fw = entry["model"], entry["firmware"]
    tpath = EXT_DIR / entry["file"]
    tdoc = json.loads(tpath.read_text(encoding="utf8"))
    assert tdoc["model"] == model and tdoc["firmware"] == fw
    assert entry["status"] == "emulated", (model, fw, entry["status"])

    app_path = find_appfw(fw_root, model, fw)
    orig = app_path.read_bytes()
    orig_sha = hashlib.sha256(orig).hexdigest()

    # Discover r0 and stk_y from the first module's first write op
    first_write = next(op for op in tdoc["modules"][0]["ops"] if op["op"] == "write")
    r0 = int(first_write["addr"], 16)
    stk_y = (struct.unpack_from("<I", orig, r0 + 4)[0] >> 10) & 0xFFF

    # ILME-FX6 6.02 orders its jump table with White at index 4 (index 3 is default/error).
    case_idx = {0: 0, 1: 1, 2: 2, 3: (4 if model == "ILME-FX6" else 3)}

    checks = 0
    # Stock cases (Red, Yellow, Blue, White)
    for logical, want in STOCK_YCBCR.items():
        got = emu_peaking_case(orig, r0, stk_y, case_idx[logical])
        assert got == want, (model, fw, "stock", logical, got, want)
        checks += 1

    # Each preset module
    seen_presets = set()
    for mod in tdoc["modules"]:
        cid = mod["if"]["is"]
        seen_presets.add(cid)
        want_red = PRESET_YCBCR[cid]
        buf = bytearray(orig)
        writes = []
        for op in mod["ops"]:
            if op["op"] == "guard":
                a = int(op["addr"], 16)
                b = bytes.fromhex(op["bytes"])
                assert orig[a:a + len(b)] == b, (model, fw, cid, "guard", hex(a))
                checks += 1
            elif op["op"] == "write":
                a = int(op["addr"], 16)
                old_b = bytes.fromhex(op["old"])
                new_b = bytes.fromhex(op["new"])
                assert buf[a:a + len(old_b)] == old_b, (model, fw, cid, "old", hex(a))
                buf[a:a + len(new_b)] = new_b
                writes.append((a, old_b))
            else:
                raise AssertionError(f"unexpected op {op['op']}")

        patched = bytes(buf)
        assert emu_peaking_case(patched, r0, stk_y, case_idx[0]) == want_red, (model, fw, cid, "red")
        for logical in (1, 2, 3):
            assert emu_peaking_case(patched, r0, stk_y, case_idx[logical]) == STOCK_YCBCR[logical], (model, fw, cid, logical)
        checks += 4

        # Exact restore
        for a, old_b in writes:
            buf[a:a + len(old_b)] = old_b
        assert hashlib.sha256(buf).hexdigest() == orig_sha, (model, fw, cid, "restore")
        checks += 1

    assert seen_presets == set(PRESET_YCBCR.keys()), (model, fw, seen_presets)
    print(f"PASS {model:10s} {fw:5s}  r0={hex(r0)} stk_y={hex(stk_y)}  ({checks} checks)")
    return checks


def main() -> int:
    ap = argparse.ArgumentParser(description="Verify maximapple.peaking-colour in AArch64 Unicorn.")
    ap.add_argument("--firmware-root", default=os.environ.get("AL_FIRMWARE_ROOT"), help="Directory of unpacked firmwares")
    args = ap.parse_args()
    if not args.firmware_root:
        ap.error("--firmware-root or AL_FIRMWARE_ROOT is required")

    fw_root = Path(args.firmware_root)
    manifest = json.loads((EXT_DIR / "extension.json").read_text(encoding="utf8"))
    total_checks = 0
    for entry in manifest["targets"]:
        total_checks += verify_target(fw_root, entry)

    print(f"\nDONE: {len(manifest['targets'])}/{len(manifest['targets'])} bodies PASS ({total_checks} Unicorn/guard/restore checks)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
