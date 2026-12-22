#!/usr/bin/env python3
"""Verify or regenerate target JSONs for maximapple.opengate-zpd-fix (3/3 APS-C 26MP).

Patches 7 u32 words (28 B) across the 3 ZpdController L0 SensorIF records in cpapp-b.bin
so Still->Movie reuse stops reverting OpenGate live view to 16:9 height.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import struct
from pathlib import Path

CP_BASE = 0x00108000
HERE = Path(__file__).resolve().parent
TARGETS_DIR = HERE.parent / "targets"

# (model, fw, version_txt, fw_dir, rec0_va, rec1_va, rec2_va)
TARGETS = [
    ("ILCE-6700", "2.00", "32001_06.2025052401", "a6700_200",   0x00D4AB5C, 0x00D4ADCC, 0x00D4B03C),
    ("ILME-FX30", "6.01", "31182_15.2025122501", "fx30_601",    0x00C8B740, 0x00C8B9B0, 0x00C8BC20),
    ("ZV-E10M2",  "1.02", "33002_03.2025101101", "zve10m2_102", 0x00CDB7A0, 0x00CDBA50, 0x00CDB240),
]

# (rec_idx, offset_in_rec, old_u32, new_u32)
FIELDS = [
    (0, 0xA4, 0x00000056, 0x00000062),
    (0, 0xB4, 0x00000DAF, 0x00000FCB),
    (0, 0xC8, 0x00920012, 0x009E0012),
    (1, 0xB4, 0x00000DE1, 0x00000FF1),
    (2, 0xA4, 0x00000054, 0x00000060),
    (2, 0xB4, 0x00000CED, 0x00000F39),
    (2, 0xC8, 0x00900012, 0x009C0012),
]


def load_cp(fw_root: Path, fw_dir: str) -> bytes:
    for rel in (
        "0700_part_image/dev/nflasha8/cpapp-b.bin",
        "0700_part_image/dev/nflasha8_unpacked/cpapp-b.bin",
    ):
        p = fw_root / fw_dir / rel
        if p.exists():
            return p.read_bytes()
    raise FileNotFoundError(f"cpapp-b.bin missing for {fw_dir}")


def build_ops(cp: bytes, recs: tuple[int, int, int]) -> list[dict]:
    ops: list[dict] = []
    for rec_va in recs:
        off = rec_va + 0x88 - CP_BASE
        ops.append({
            "op": "guard",
            "space": "cp",
            "addr": hex(rec_va + 0x88),
            "bytes": cp[off : off + 68].hex(),
        })
    for rec_idx, field_off, old_u32, new_u32 in FIELDS:
        va = recs[rec_idx] + field_off
        old_b = struct.pack("<I", old_u32)
        new_b = struct.pack("<I", new_u32)
        cur = cp[va - CP_BASE : va - CP_BASE + 4]
        assert cur == old_b, f"{va:#x}: got {cur.hex()}, expected {old_b.hex()}"
        ops.append({
            "op": "write",
            "space": "cp",
            "addr": hex(va),
            "old": old_b.hex(),
            "new": new_b.hex(),
        })
    return ops


def check_putback(cp: bytes, ops: list[dict]) -> None:
    orig_sha = hashlib.sha256(cp).hexdigest()
    buf = bytearray(cp)
    for op in ops:
        if op["op"] == "guard":
            a = int(op["addr"], 16) - CP_BASE
            exp = bytes.fromhex(op["bytes"])
            assert bytes(buf[a : a + len(exp)]) == exp, f"guard mismatch at {op['addr']}"
        elif op["op"] == "write":
            a = int(op["addr"], 16) - CP_BASE
            ob = bytes.fromhex(op["old"])
            nb = bytes.fromhex(op["new"])
            assert bytes(buf[a : a + len(ob)]) == ob, f"old mismatch at {op['addr']}"
            buf[a : a + len(nb)] = nb
    for op in reversed(ops):
        if op["op"] == "write":
            a = int(op["addr"], 16) - CP_BASE
            ob = bytes.fromhex(op["old"])
            nb = bytes.fromhex(op["new"])
            assert bytes(buf[a : a + len(nb)]) == nb
            buf[a : a + len(ob)] = ob
    assert hashlib.sha256(buf).hexdigest() == orig_sha


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--fw-root", type=Path, required=True)
    ap.add_argument("--verify", action="store_true")
    args = ap.parse_args()
    if not args.verify:
        ap.error("pass --verify")

    for model, fw, ver, fw_dir, r0, r1, r2 in TARGETS:
        cp = load_cp(args.fw_root, fw_dir)
        expected_ops = build_ops(cp, (r0, r1, r2))
        target_path = TARGETS_DIR / f"{model}_{fw}.json"
        actual = json.loads(target_path.read_text(encoding="utf-8"))
        assert actual["model"] == model and actual["firmware"] == fw and actual["version_txt"] == ver
        assert actual["modules"][0]["ops"] == expected_ops, f"ops mismatch for {model}_{fw}"
        check_putback(cp, expected_ops)
        print(f"OK {model}_{fw} (7 words / 28 B, putback SHA-256 exact)")


if __name__ == "__main__":
    main()
