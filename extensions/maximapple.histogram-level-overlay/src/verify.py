#!/usr/bin/env python3
"""Verify target JSONs for maximapple.histogram-level-overlay (12/12 non-FX BIONZ XR).

Checks each target's 2 raw .rodata visibility-byte flips (EVF + LCD 0x00 -> 0x01)
and exact apply -> putback SHA-256 identity against unpacked appFw.so binaries.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
TARGETS_DIR = HERE.parent / "targets"

SPECS = [
    ("ILCE-1_4.00",    "a1_400"),
    ("ILCE-1M2_4.00",  "a1m2_400"),
    ("ILCE-6700_2.00", "a6700_200"),
    ("ILCE-7CM2_2.01", "a7c2_201"),
    ("ILCE-7CR_2.01",  "a7cr_201"),
    ("ILCE-7M4_6.02",  "a7iv_602"),
    ("ILCE-7RM5_4.00", "a7r5_400"),
    ("ILCE-7SM3_5.01", "a7s3_501"),
    ("ILCE-9M3_4.00",  "a9m3_400"),
    ("ILME-FX2_1.01",  "fx2_101"),
    ("ZV-E1_2.02",     "zve1_202"),
    ("ZV-E10M2_1.02",  "zve10m2_102"),
]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--fw-root", type=Path, required=True)
    ap.add_argument("--verify", action="store_true")
    args = ap.parse_args()
    if not args.verify:
        ap.error("pass --verify")

    for tgt, fw_dir in SPECS:
        app_path = args.fw_root / fw_dir / "0700_part_image/dev/nflasha15/lib/appFw.so"
        data = app_path.read_bytes()
        orig_sha = hashlib.sha256(data).hexdigest()
        tjson = json.loads((TARGETS_DIR / f"{tgt}.json").read_text(encoding="utf-8"))
        ops = tjson["modules"][0]["ops"]
        buf = bytearray(data)
        writes = 0
        for op in ops:
            addr = int(op["addr"], 16)
            if op["op"] == "guard":
                exp = bytes.fromhex(op["bytes"])
                assert bytes(buf[addr : addr + len(exp)]) == exp, f"{tgt} guard fail @ {addr:#x}"
            elif op["op"] == "write":
                ob = bytes.fromhex(op["old"])
                nb = bytes.fromhex(op["new"])
                assert ob == b"\x00" and nb == b"\x01", f"{tgt} unexpected byte flip"
                assert bytes(buf[addr : addr + 1]) == ob, f"{tgt} old fail @ {addr:#x}"
                buf[addr : addr + 1] = nb
                writes += 1
        assert writes == 2, f"{tgt} expected 2 writes, got {writes}"
        for op in reversed(ops):
            if op["op"] == "write":
                addr = int(op["addr"], 16)
                buf[addr : addr + 1] = bytes.fromhex(op["old"])
        assert hashlib.sha256(buf).hexdigest() == orig_sha, f"{tgt} putback SHA mismatch"
        print(f"OK {tgt:15s} (2 bytes 00->01, putback SHA-256 exact)")


if __name__ == "__main__":
    main()
