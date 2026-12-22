#!/usr/bin/env python3
"""Reproducible encoder & verifier for maximapple.xml3x2 (16/16 BIONZ XR libmpr.so).

Encodes the exact 84-byte AArch64 scoped NRT XML sidecar trampoline (21 instructions,
matching src/xml3x2_cave.S), the Long-GOP AVC level hook (b.eq -> b.hs), and the
NrtMetaWrapper::Init branch hook (`ldrh w0, [x20, #0x5e]` -> `b cave_va`).
Verifies byte-for-byte equality with every target JSON, and when --fw-root is given,
verifies every guard, old byte span, and apply -> putback SHA-256 identity against
unpacked libmpr.so binaries.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import struct
from pathlib import Path

HERE = Path(__file__).resolve().parent
TARGETS_DIR = HERE.parent / "targets"

# (model_firmware, fw_subdir, cave_va, lvl_va, hook_va, rodata_slot_va)
SPECS = [
    ("ILCE-1_4.00",    "a1_400",      0x06E030, 0x21E814, 0x24F028, 0x2CD5B4),
    ("ILCE-1M2_4.00",  "a1m2_400",    0x06F430, 0x223D14, 0x254560, 0x2D2CAC),
    ("ILCE-6700_2.00", "a6700_200",   0x0645B8, 0x1EBDB0, 0x21B5AC, 0x27E594),
    ("ILCE-7CM2_2.01", "a7c2_201",    0x06E260, 0x21EE44, 0x24F64C, 0x2CDB0C),
    ("ILCE-7CR_2.01",  "a7cr_201",    0x06E6C0, 0x21EE44, 0x24F64C, 0x2CDB0C),
    ("ILCE-7M4_6.02",  "a7iv_602",    0x06E1C0, 0x222750, 0x252FDC, 0x2D32BC),
    ("ILCE-7RM5_4.00", "a7r5_400",    0x069FB8, 0x2225F4, 0x252E40, 0x2D165C),
    ("ILCE-7SM3_5.01", "a7s3_501",    0x06E440, 0x223884, 0x254110, 0x2D440C),
    ("ILCE-9M3_4.00",  "a9m3_400",    0x06E060, 0x21F918, 0x24FA78, 0x2CE3DC),
    ("ILME-FX2_1.01",  "fx2_101",     0x06E6C0, 0x21EF9C, 0x24F7A4, 0x2CDC5C),
    ("ILME-FX30_6.01", "fx30_601",    0x06F180, 0x21FB38, 0x2502A8, 0x2CB13C),
    ("ILME-FX3A_2.02", "fx3a_202",    0x06F180, 0x21FB0C, 0x25027C, 0x2CB10C),
    ("ILME-FX3_7.02",  "fx3_702",     0x06ECC0, 0x21FB0C, 0x25027C, 0x2CB10C),
    ("ILME-FX6_6.02",  "fx6_602",     0x0DD470, 0x29A268, 0xC5EC74, 0xCCA01C),
    ("ZV-E10M2_1.02",  "zve10m2_102", 0x066EA0, 0x1FD250, 0x22D938, 0x2A7F84),
    ("ZV-E1_2.02",     "zve1_202",    0x067208, 0x20794C, 0x238108, 0x2B2CFC),
]


def enc_b(from_va: int, to_va: int) -> int:
    delta = to_va - from_va
    assert delta % 4 == 0
    imm26 = delta >> 2
    assert -(1 << 25) <= imm26 < (1 << 25)
    return 0x14000000 | (imm26 & 0x03FFFFFF)


def enc_adrp(pc: int, rd: int, target_page: int) -> int:
    delta_pages = ((target_page & ~0xFFF) - (pc & ~0xFFF)) >> 12
    assert -(1 << 20) <= delta_pages < (1 << 20)
    immlo = delta_pages & 0x3
    immhi = (delta_pages >> 2) & 0x7FFFF
    return 0x90000000 | (immlo << 29) | (immhi << 5) | (rd & 0x1F)


def enc_ldr_w_uoff(rt: int, rn: int, byte_off: int) -> int:
    assert byte_off % 4 == 0 and 0 <= byte_off < 0x4000
    imm12 = byte_off >> 2
    return 0xB9400000 | (imm12 << 10) | ((rn & 0x1F) << 5) | (rt & 0x1F)


def assemble_cave(cave_va: int, hook_va: int, rodata_slot_va: int) -> bytes:
    """Assemble the 84-byte AArch64 scoped 3:2 XML sidecar trampoline."""
    return_va = hook_va + 0x18
    ro_page = rodata_slot_va & ~0xFFF
    ro_off = rodata_slot_va & 0xFFF
    insns = [
        0x7940BE80,  # ldrh w0, [x20, #0x5e]
        0x52800029,  # mov  w9, #1
        0x7121C01F,  # cmp  w0, #0x870
        0x540001A1,  # b.ne .L_tail (+0x34)
        0x7940BA88,  # ldrh w8, [x20, #0x5c]
        0x713C011F,  # cmp  w8, #0xf00
        0x54000141,  # b.ne .L_tail (+0x28)
        enc_adrp(cave_va + 0x1C, 10, ro_page),       # adrp x10, #ro_page
        enc_ldr_w_uoff(8, 10, ro_off),               # ldr  w8, [x10, #ro_off]
        0x53107D0A,  # lsr  w10, w8, #16
        0x7121C15F,  # cmp  w10, #0x870
        0x540000A9,  # b.ls .L_tail (+0x14)
        0x53003D08,  # uxth w8, w8
        0xB90073A8,  # str  w8, [x29, #0x70]
        0x2A0A03E0,  # mov  w0, w10
        0x52800009,  # mov  w9, #0
        0x390203BF,  # strb wzr, [x29, #0x80]
        0xB90077A0,  # str  w0, [x29, #0x74]
        0x3902A3BF,  # strb wzr, [x29, #0xa8]
        0x3901E3A9,  # strb w9, [x29, #0x78]
        enc_b(cave_va + 0x50, return_va),            # b    return_va
    ]
    raw = struct.pack(f"<{len(insns)}I", *insns)
    assert len(raw) == 84
    return raw


def find_libmpr(fw_root: Path, fw_dir: str) -> Path:
    for rel in (
        "0700_part_image/dev/nflasha15/lib/libmpr.so",
        "0700_part_image/dev/nflasha15_unpacked/lib/libmpr.so",
    ):
        p = fw_root / fw_dir / rel
        if p.exists():
            return p
    raise FileNotFoundError(f"libmpr.so not found for {fw_dir}")


def verify_target(
    tgt: str,
    fw_dir: str,
    cave_va: int,
    lvl_va: int,
    hook_va: int,
    rodata_slot_va: int,
    fw_root: Path | None,
) -> None:
    tjson = json.loads((TARGETS_DIR / f"{tgt}.json").read_text(encoding="utf-8"))
    ops = tjson["modules"][0]["ops"]
    writes = [o for o in ops if o["op"] == "write"]
    guards = [o for o in ops if o["op"] == "guard"]
    assert len(writes) == 8, f"{tgt}: expected 8 writes, got {len(writes)}"

    expected_cave = assemble_cave(cave_va, hook_va, rodata_slot_va)
    actual_cave = b"".join(bytes.fromhex(w["new"]) for w in writes[:6])
    assert [int(w["addr"], 16) for w in writes[:6]] == [cave_va + i * 16 for i in range(6)]
    assert actual_cave == expected_cave, f"{tgt}: cave bytes mismatch vs xml3x2_cave.S"

    lvl_w = writes[6]
    assert int(lvl_w["addr"], 16) == lvl_va
    lvl_old = struct.unpack("<I", bytes.fromhex(lvl_w["old"]))[0]
    lvl_new = struct.unpack("<I", bytes.fromhex(lvl_w["new"]))[0]
    assert (lvl_old & 0xF) == 0x0 and (lvl_new & 0xF) == 0x2 and (lvl_old ^ lvl_new) == 0x2

    hook_w = writes[7]
    assert int(hook_w["addr"], 16) == hook_va
    assert hook_w["old"] == "80be4079"
    assert bytes.fromhex(hook_w["new"]) == struct.pack("<I", enc_b(hook_va, cave_va))

    if fw_root is None:
        print(f"OK {tgt:15s} (asm match: 84 B cave + lvl b.eq->b.hs + b {cave_va:#x})")
        return

    data = find_libmpr(fw_root, fw_dir).read_bytes()
    orig_sha = hashlib.sha256(data).hexdigest()
    buf = bytearray(data)
    for g in guards:
        addr = int(g["addr"], 16)
        exp = bytes.fromhex(g["bytes"])
        assert bytes(buf[addr : addr + len(exp)]) == exp, f"{tgt}: guard fail @ {addr:#x}"
    for w in writes:
        addr = int(w["addr"], 16)
        old_b = bytes.fromhex(w["old"])
        new_b = bytes.fromhex(w["new"])
        assert bytes(buf[addr : addr + len(old_b)]) == old_b, f"{tgt}: old fail @ {addr:#x}"
        buf[addr : addr + len(new_b)] = new_b
    for w in reversed(writes):
        addr = int(w["addr"], 16)
        old_b = bytes.fromhex(w["old"])
        buf[addr : addr + len(old_b)] = old_b
    assert hashlib.sha256(buf).hexdigest() == orig_sha, f"{tgt}: putback SHA-256 mismatch"
    print(f"OK {tgt:15s} (asm + fw check: 84 B cave, 2 hooks, putback SHA-256 exact)")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--fw-root", type=Path, default=None, help="Path to unpacked firmware root (optional for encoding-only check)")
    ap.add_argument("--verify", action="store_true")
    args = ap.parse_args()
    if not args.verify:
        ap.error("pass --verify")

    for spec in SPECS:
        verify_target(*spec, fw_root=args.fw_root)
    print(f"PASS {len(SPECS)}/{len(SPECS)} targets (84 B cave + 2x4 B hooks).")


if __name__ == "__main__":
    main()
