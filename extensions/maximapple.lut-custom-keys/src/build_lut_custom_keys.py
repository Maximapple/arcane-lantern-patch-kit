#!/usr/bin/env python3
"""Verify or regenerate target JSONs for maximapple.lut-custom-keys (RAM-only).

Strictly patches the 8 non-zero Custom Key/Dial Set flag bytes for Display LUT Switch
(Movie + Playback) and Select LUT (Movie only) in appFw.so, keeping Still mode (mtype 8..13)
strictly zero. Requires Unicorn and Capstone only when --verify is passed.
"""
from __future__ import annotations

import argparse
import json
import struct
from pathlib import Path

HERE = Path(__file__).resolve().parent
EXT_DIR = HERE.parent
TARGETS_DIR = EXT_DIR / "targets"

MOVIE_PB_FLAGS = bytes((0, 0, 0, 0, 0, 0, 1, 1, 0, 0, 0, 1, 1, 1))
MOVIE_FLAGS = bytes((0, 0, 0, 0, 0, 0, 1, 1, 0, 0, 0, 1, 0, 0))
ZERO14 = b"\x00" * 14

# (target, fw_dir, dcol, ncols, fn_va, pb_va, pb_mid, sl_va, sl_mid, ref_col)
SPECS = [
    ("ILCE-1_4.00",     "a1_400",      16, 17, 0x188C2C4, 0x37549C0, 0x516, 0x37199E8, 0x1C6, 15),
    ("ILCE-1M2_4.00",   "a1m2_400",    18, 19, 0x1A30D40, 0x3ACD7F4, 0x555, 0x3A88E5C, 0x1DD, 17),
    ("ILCE-6700_2.00",  "a6700_200",    9, 10, 0x22D71D4, 0x3796B70, 0x4BF, 0x3777178, 0x19A,  8),
    ("ILCE-7CM2_2.01",  "a7c2_201",    18, 19, 0x1B6E1C4, 0x3EADB9C, 0x575, 0x3E5DB44, 0x1E4, 17),
    ("ILCE-7CR_2.01",   "a7cr_201",    18, 19, 0x1B6E2A4, 0x3EAE08C, 0x575, 0x3E5E034, 0x1E4, 17),
    ("ILCE-7M4_6.02",   "a7iv_602",    19, 20, 0x1C17B78, 0x3F9E5BC, 0x59C, 0x3F44E90, 0x1F5, 18),
    ("ILCE-7RM5_4.00",  "a7r5_400",    19, 20, 0x1BD8A2C, 0x3F0A5CC, 0x59C, 0x3EB0EA0, 0x1F5, 18),
    ("ILCE-7SM3_5.01",  "a7s3_501",    19, 20, 0x1BD6958, 0x3F1A584, 0x59C, 0x3EC0E58, 0x1F5, 18),
    ("ILCE-9M3_4.00",   "a9m3_400",    16, 17, 0x1C932F4, 0x3A18190, 0x517, 0x39DA8BC, 0x1C6, 15),
    ("ILME-FX2_1.01",   "fx2_101",     18, 19, 0x1EAC91C, 0x40C3A5C, 0x576, 0x406DF90, 0x1E7, 17),
    ("ILME-FX30_6.01",  "fx30_601",     8,  9, 0x1DC6C24, 0x30C7390, 0x45A, 0x30A8EF8, 0x16F,  7),
    ("ILME-FX3_7.02",   "fx3_702",      8,  9, 0x1DC7030, 0x30C43B0, 0x45A, 0x30A5F18, 0x16F,  7),
    ("ILME-FX3A_2.02",  "fx3a_202",     8,  9, 0x1DC7030, 0x30C43E0, 0x45A, 0x30A5F48, 0x16F,  7),
    ("ZV-E10M2_1.02",   "zve10m2_102", 17, 18, 0x1ACB420, 0x37EE1F4, 0x511, 0x37B03CC, 0x1C4, 16),
    ("ZV-E1_2.02",      "zve1_202",    18, 19, 0x1CAD404, 0x3B1A8B4, 0x537, 0x3AD5F1C, 0x1D6, 17),
]


def verify_target(fw_root: Path, spec: tuple) -> None:
    tgt, fw_dir, dcol, nc, fn_va, pb_va, pb_mid, sl_va, sl_mid, ref_col = spec
    app_p = fw_root / fw_dir / "0700_part_image/dev/nflasha15/lib/appFw.so"
    data = app_p.read_bytes()
    tgt_json = json.loads((TARGETS_DIR / f"{tgt}.json").read_text())
    ops = tgt_json["modules"][0]["ops"]

    assert struct.unpack_from("<I", data, pb_va)[0] == pb_mid, (tgt, "pb_mid")
    assert struct.unpack_from("<I", data, sl_va)[0] == sl_mid, (tgt, "sl_mid")
    assert data[pb_va + 4 + ref_col * 14 : pb_va + 4 + (ref_col + 1) * 14] == MOVIE_PB_FLAGS
    assert data[sl_va + 4 + ref_col * 14 : sl_va + 4 + (ref_col + 1) * 14] == MOVIE_FLAGS

    # Check every guard & old bytes match stock appFw.so exactly
    patched = bytearray()
    for op in ops:
        addr = int(op["addr"], 16)
        if op["op"] == "guard":
            exp = bytes.fromhex(op["bytes"])
            assert data[addr : addr + len(exp)] == exp, (tgt, "guard", hex(addr))
        elif op["op"] == "write":
            old = bytes.fromhex(op["old"])
            assert data[addr : addr + len(old)] == old, (tgt, "old", hex(addr))
            patched.extend(bytes.fromhex(op["new"]))
    assert len(patched) == 8 and set(patched) == {1}, (tgt, "writes")

    # Apply writes to a copy of each row & check final 14-byte column flags
    pb_col_va = pb_va + 4 + dcol * 14
    sl_col_va = sl_va + 4 + dcol * 14
    pb_col = bytearray(data[pb_col_va : pb_col_va + 14])
    sl_col = bytearray(data[sl_col_va : sl_col_va + 14])
    for op in ops:
        if op["op"] != "write":
            continue
        addr = int(op["addr"], 16)
        nw = bytes.fromhex(op["new"])
        if pb_col_va <= addr < pb_col_va + 14:
            pb_col[addr - pb_col_va : addr - pb_col_va + len(nw)] = nw
        elif sl_col_va <= addr < sl_col_va + 14:
            sl_col[addr - sl_col_va : addr - sl_col_va + len(nw)] = nw
        else:
            raise AssertionError((tgt, "unexpected write addr", hex(addr)))
    assert bytes(pb_col) == MOVIE_PB_FLAGS, (tgt, "pb result")
    assert bytes(sl_col) == MOVIE_FLAGS, (tgt, "sl result")
    print(f"OK {tgt:15s} (col={dcol}/{nc}, PB={pb_mid:#x}, SL={sl_mid:#x})")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--fw-root", type=Path, required=True)
    ap.add_argument("--verify", action="store_true")
    args = ap.parse_args()
    if not args.verify:
        ap.error("pass --verify")
    for spec in SPECS:
        verify_target(args.fw_root, spec)
    print(f"Verified {len(SPECS)}/{len(SPECS)} targets cleanly.")


if __name__ == "__main__":
    main()
