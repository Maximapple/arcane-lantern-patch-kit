#!/usr/bin/env python3
"""Verify target JSONs for maximapple.vertical-display (2/2 gated PID 0x02cf1906 bodies).

Checks each target's 40-byte appFw.so getter guard and RAM-only BSS flag write (0=ON, 1=OFF).
Zero /usr remounts, zero UXC flash symlinks (per AGENTS.md).
"""
from __future__ import annotations

import argparse
import json
import struct
from pathlib import Path

HERE = Path(__file__).resolve().parent
TARGETS_DIR = HERE.parent / "targets"

SPECS = [
    ("ILCE-7CM2_2.01", "a7c2_201"),
    ("ILCE-7CR_2.01",  "a7cr_201"),
]


def in_bss(data: bytes, va: int, size: int) -> bool:
    e_phoff = struct.unpack_from("<Q", data, 32)[0]
    e_phentsize, e_phnum = struct.unpack_from("<HH", data, 54)
    for i in range(e_phnum):
        pt, pf, po, pv, pp, fs, ms, al = struct.unpack_from("<IIQQQQQQ", data, e_phoff + i * e_phentsize)
        if pt == 1 and (pf & 2) and pv + fs <= va and va + size <= pv + ms:
            return True
    return False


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
        tjson = json.loads((TARGETS_DIR / f"{tgt}.json").read_text(encoding="utf-8"))
        ops = tjson["modules"][0]["ops"]
        for op in ops:
            addr = int(op["addr"], 16)
            if op["op"] == "guard":
                exp = bytes.fromhex(op["bytes"])
                assert data[addr : addr + len(exp)] == exp, f"{tgt} guard fail @ {addr:#x}"
            elif op["op"] == "write":
                ob = bytes.fromhex(op["old"])
                nb = bytes.fromhex(op["new"])
                assert ob == b"\x01\x00\x00\x00" and nb == b"\x00\x00\x00\x00"
                assert in_bss(data, addr, len(nb)), f"{tgt} write {addr:#x} not inside RW BSS"
        print(f"OK {tgt:15s} (40 B getter guard + RW BSS 1->0)")


if __name__ == "__main__":
    main()
