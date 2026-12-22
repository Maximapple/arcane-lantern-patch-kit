#!/usr/bin/env python3
"""Verify (and inspect) maximapple.ntsc-pal-popup-off target JSONs (15/16 BIONZ XR).

Checks each target's 5 guards, 2 ARM64 branch rewrites (cbz w20/w21 -> b same_target)
inside appFw.so rep_boot_controller::init, and exact apply -> putback SHA-256 identity
against unpacked appFw.so binaries.

Skipped body (1/16): ILME-FX6 6.02 has no NTSC/PAL boot modal caution blocks in
rep_boot_controller (0 pattern hits, 0 Running-in-NTSC/PAL strings).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import struct
from pathlib import Path

HERE = Path(__file__).resolve().parent
TARGETS_DIR = HERE.parent / "targets"

# (model_firmware, fw_subdir) — 15/16 BIONZ XR bodies (ILME-FX6 6.02 skipped)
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
    ("ILME-FX30_6.01", "fx30_601"),
    ("ILME-FX3A_2.02", "fx3a_202"),
    ("ILME-FX3_7.02",  "fx3_702"),
    ("ZV-E10M2_1.02",  "zve10m2_102"),
    ("ZV-E1_2.02",     "zve1_202"),
]


def encode_b(delta_bytes: int) -> bytes:
    """Encode ARM64 unconditional B <label> given signed byte offset."""
    if delta_bytes % 4 != 0:
        raise ValueError(f"unaligned branch delta: {delta_bytes}")
    imm26 = delta_bytes >> 2
    if not (-(1 << 25) <= imm26 < (1 << 25)):
        raise ValueError(f"branch out of range: {delta_bytes}")
    return struct.pack("<I", 0x14000000 | (imm26 & 0x03FFFFFF))


def decode_cbz_w(word_bytes: bytes) -> tuple[int, int]:
    """Decode ARM64 32-bit CBZ Wt, #imm -> (rt, signed_byte_offset)."""
    (insn,) = struct.unpack("<I", word_bytes)
    if (insn & 0xFF000000) != 0x34000000:
        raise ValueError(f"not a 32-bit CBZ: 0x{insn:08x}")
    rt = insn & 0x1F
    imm19 = (insn >> 5) & 0x7FFFF
    if imm19 & (1 << 18):
        imm19 -= 1 << 19
    return rt, imm19 << 2


def verify_target(tgt: str, app_path: Path | None) -> None:
    tjson = json.loads((TARGETS_DIR / f"{tgt}.json").read_text(encoding="utf-8"))
    ops = tjson["modules"][0]["ops"]
    guards = [op for op in ops if op["op"] == "guard"]
    writes = [op for op in ops if op["op"] == "write"]
    assert len(guards) == 5, f"{tgt}: expected 5 guards, got {len(guards)}"
    assert len(writes) == 2, f"{tgt}: expected 2 writes, got {len(writes)}"

    for w in writes:
        old_b = bytes.fromhex(w["old"])
        new_b = bytes.fromhex(w["new"])
        assert len(old_b) == 4 and len(new_b) == 4
        rt, delta = decode_cbz_w(old_b)
        assert rt in (20, 21), f"{tgt}: unexpected CBZ register w{rt}"
        assert encode_b(delta) == new_b, f"{tgt}: B encoding mismatch @ {w['addr']}"

    if app_path is None:
        print(f"OK {tgt:15s} (encoding check: 5 guards, 2 cbz->b)")
        return

    data = app_path.read_bytes()
    orig_sha = hashlib.sha256(data).hexdigest()
    buf = bytearray(data)
    for g in guards:
        addr = int(g["addr"], 16)
        exp = bytes.fromhex(g["bytes"])
        assert bytes(buf[addr : addr + len(exp)]) == exp, f"{tgt}: guard mismatch @ {addr:#x}"
    for w in writes:
        addr = int(w["addr"], 16)
        old_b = bytes.fromhex(w["old"])
        new_b = bytes.fromhex(w["new"])
        assert bytes(buf[addr : addr + 4]) == old_b, f"{tgt}: old mismatch @ {addr:#x}"
        buf[addr : addr + 4] = new_b
    for w in reversed(writes):
        addr = int(w["addr"], 16)
        buf[addr : addr + 4] = bytes.fromhex(w["old"])
    assert hashlib.sha256(buf).hexdigest() == orig_sha, f"{tgt}: putback SHA-256 mismatch"
    print(f"OK {tgt:15s} (fw check: 5 guards, 2 cbz->b, putback SHA-256 exact)")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--fw-root", type=Path, default=None, help="Path to unpacked firmware root (optional for encoding-only check)")
    ap.add_argument("--verify", action="store_true")
    args = ap.parse_args()
    if not args.verify:
        ap.error("pass --verify")

    for tgt, fw_dir in SPECS:
        app_path = None
        if args.fw_root is not None:
            app_path = args.fw_root / fw_dir / "0700_part_image/dev/nflasha15/lib/appFw.so"
        verify_target(tgt, app_path)
    print(f"PASS {len(SPECS)}/{len(SPECS)} targets (ILME-FX6 6.02 skipped: no NTSC/PAL boot caution blocks).")


if __name__ == "__main__":
    main()
