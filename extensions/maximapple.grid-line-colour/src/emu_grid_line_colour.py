#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 Maximapple

"""Offline AArch64 Unicorn verification harness for maximapple.grid-line-colour.

Requires the optional `unicorn` Python package.
Reads `extension.json` and all 15 `targets/*.json` files directly, checks every
guard and old-value byte against each body's unpacked `appFw.so`, executes the
real `view_grid_line` `mov wR, #-1` .. `strb wR, [xN, #0x43]` sequence in
AArch64 Unicorn, verifies stock opaque white `(255, 255, 255, 255)` and all 6
presets (with alpha guarded at `255`), and confirms exact SHA-256 restoration.

Usage:
    python extensions/maximapple.grid-line-colour/src/emu_grid_line_colour.py --firmware-root <dir>
    AL_FIRMWARE_ROOT=<dir> python extensions/maximapple.grid-line-colour/src/emu_grid_line_colour.py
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
    ("ZV-E1", "2.02"): "zve1_202",
    ("ZV-E10M2", "1.02"): "zve10m2_102",
}

PRESET_RGBA = {
    "cyan": (0, 255, 255, 255),
    "green": (0, 255, 0, 255),
    "magenta": (255, 0, 255, 255),
    "yellow": (255, 255, 0, 255),
    "red": (255, 0, 0, 255),
    "blue": (0, 0, 255, 255),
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


def emu_grid_rgba(app: bytes, mov_addr: int, a_addr: int, base_reg_idx: int) -> tuple[int, int, int, int]:
    """Execute view_grid_line `mov wR, #-1` .. `strb wR, [xN, #0x43]` and read RGBA."""
    code_base = mov_addr & ~0xFFF
    code_end = (a_addr + 0x10 + 0xFFF) & ~0xFFF
    obj_base = 0x70000000

    mu = Uc(UC_ARCH_ARM64, UC_MODE_ARM)
    mu.mem_map(code_base, code_end - code_base)
    mu.mem_write(code_base, app[code_base:code_end])
    mu.mem_map(obj_base, 0x1000)

    reg_const = getattr(A64, f"UC_ARM64_REG_X{base_reg_idx}")
    mu.reg_write(reg_const, obj_base)
    mu.emu_start(mov_addr, a_addr + 4, count=32)
    out = bytes(mu.mem_read(obj_base + 0x40, 4))
    return (out[0], out[1], out[2], out[3])


def verify_target(fw_root: Path, entry: dict) -> int:
    model, fw = entry["model"], entry["firmware"]
    tpath = EXT_DIR / entry["file"]
    tdoc = json.loads(tpath.read_text(encoding="utf8"))
    assert tdoc["model"] == model and tdoc["firmware"] == fw
    assert entry["status"] == "emulated", (model, fw, entry["status"])

    app_path = find_appfw(fw_root, model, fw)
    orig = app_path.read_bytes()
    orig_sha = hashlib.sha256(orig).hexdigest()

    guards0 = [op for op in tdoc["modules"][0]["ops"] if op["op"] == "guard"]
    mov_addr = int(guards0[1]["addr"], 16)
    a_addr = int(guards0[2]["addr"], 16)
    a_insn = struct.unpack_from("<I", orig, a_addr)[0]
    base_reg_idx = (a_insn >> 5) & 0x1F

    checks = 0
    stk = emu_grid_rgba(orig, mov_addr, a_addr, base_reg_idx)
    assert stk == (255, 255, 255, 255), (model, fw, "stock", stk)
    checks += 1

    seen_presets = set()
    for mod in tdoc["modules"]:
        cid = mod["if"]["is"]
        seen_presets.add(cid)
        want = PRESET_RGBA[cid]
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

        got = emu_grid_rgba(bytes(buf), mov_addr, a_addr, base_reg_idx)
        assert got == want, (model, fw, cid, got, want)
        assert got[3] == 255, (model, fw, cid, "alpha changed")
        checks += 1

        for a, old_b in writes:
            buf[a:a + len(old_b)] = old_b
        assert hashlib.sha256(buf).hexdigest() == orig_sha, (model, fw, cid, "restore")
        checks += 1

    assert seen_presets == set(PRESET_RGBA.keys()), (model, fw, seen_presets)
    print(f"PASS {model:10s} {fw:5s}  base=x{base_reg_idx} mov={hex(mov_addr)} a={hex(a_addr)}  ({checks} checks)")
    return checks


def main() -> int:
    ap = argparse.ArgumentParser(description="Verify maximapple.grid-line-colour in AArch64 Unicorn.")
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
