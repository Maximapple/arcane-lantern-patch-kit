#!/usr/bin/env python3
"""Generate ibisroll_a7iv_v1 design JSON, WORDS_H C header, and libJit_level{16,17}_ibisroll_a7iv_v1.so for A7 IV 6.02.

4-Axis Anamorphic IBIS Roll Lock (disable Roll axis compensation in cpapp-b.bin
while preserving Pitch, Yaw, X, and Y stabilization). Volatile DMA RAM only.

Usage:
  python gen_ibisroll_a7iv.py [--cpapp PATH] [--sencore PATH] [--readcheck PATH] [--compile]
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
HERE = Path(__file__).resolve().parent
CT6 = ROOT / "windows/tools/camera_tests/CT6_memory_read_check"
DESIGN_OUT = ROOT / "windows/tools/modding/designs/ibisroll_a7iv_v1.json"
CONTRIB_DESIGN_OUT = HERE / "ibisroll_a7iv_v1.json"
HEADER_OUT = HERE / "expected_words_ibisroll_a7iv_v1.h"

BASE = 0x108000
EXPECTED_CPAPP_SHA256 = "7b9b137d696e5972d20db7f9119076172ed8e0730805d7f0b4c31b87689e2c2b"

# 5 4-byte aligned DMA sites, each (addr & 63) <= 60 (zero cache-line crossings)
SITES_SPEC = [
    (0x009B54B4, "00285ed0", "002800bf",
     "0x009b54b4: cmp r0,#0; beq #0x9b5576 (5ed0) -> nop (00bf); force Roll IBIS filter to run reset block"),
    (0x009B5FA4, "12880280", "00220280",
     "0x009b5fa4: ldrh r2,[r2] (1288) -> movs r2,#0 (0022) in get_roll_xy (0x014ae642)"),
    (0x009B5FB0, "00880880", "00200880",
     "0x009b5fb0: ldrh r0,[r0] (0088) -> movs r0,#0 (0020) in get_roll_xy (0x014ae644)"),
    (0x009B5FBC, "4a10b0f9", "4a104ff0",
     "0x009b5fbe: ldrsh.w r0,[r0] (b0f90000) -> mov.w r0,#0 (4ff00000) in get_roll_angle_1 (aligned word at 0x009b5fbc, cl_off=60)"),
    (0x009B5FCC, "b0f90000", "4ff00000",
     "0x009b5fcc: ldrsh.w r0,[r0] (b0f90000) -> mov.w r0,#0 (4ff00000) in get_roll_angle_2 (0x014ae646)"),
]

# Non-overlapping bracketing DMA guards, each (addr & 63) + len <= 64
GUARDS_SPEC = [
    (0x009B54A4, 16, "03af2de9000f89b00d46044606f077fb", "16B prologue guard before 0x009b54b4 (cl_off=36)"),
    (0x009B54B8, 8,  "4ef2426100204bf2",                 "8B reset-block guard after 0x009b54b4 (cl_off=56)"),
    (0x009B54C0, 16, "4812c0f24a11c0f2401208804ef24661", "16B reset-block guard at 0x009b54c0 (cl_off=0)"),
    (0x009B5F94, 16, "c0f24f11087070474ef24262c0f24a12", "16B guard before 0x009b5fa4 (cl_off=20)"),
    (0x009B5FA8, 8,  "4ef24460c0f24a10",                 "8B guard between 0x009b5fa4 and 0x009b5fb0 (cl_off=40)"),
    (0x009B5FB4, 8,  "70474ef24660c0f2",                 "8B guard between 0x009b5fb0 and 0x009b5fbc (cl_off=52)"),
    (0x009B5FC0, 12, "000070474ef24660c0f24a10",         "12B guard between 0x009b5fbc and 0x009b5fcc (cl_off=0)"),
    (0x009B5FD0, 16, "704744f25121c0f24f110870704700f0", "16B guard after 0x009b5fcc (cl_off=16)"),
]


def verify_layout_and_binary(cp_path: Path | None) -> None:
    covered = set()
    for addr, old_hex, new_hex, _ in SITES_SPEC:
        assert addr % 4 == 0, f"unaligned site {addr:#x}"
        assert (addr & 63) <= 60, f"site crosses cache line: {addr:#x}"
        assert len(old_hex) == 8 and len(new_hex) == 8 and old_hex != new_hex
        for b in range(addr, addr + 4):
            assert b not in covered
            covered.add(b)
    for addr, ln, exp_hex, note in GUARDS_SPEC:
        assert len(exp_hex) == ln * 2 and 1 <= ln <= 16
        assert (addr & 63) + ln <= 64, f"guard crosses cache line: {addr:#x} len={ln}"
        for b in range(addr, addr + ln):
            assert b not in covered, f"guard overlaps site at {b:#x}"

    if cp_path is None:
        return
    raw = cp_path.read_bytes()
    sha = hashlib.sha256(raw).hexdigest()
    if sha != EXPECTED_CPAPP_SHA256:
        raise SystemExit(f"cpapp-b.bin SHA-256 mismatch: got {sha}, expected {EXPECTED_CPAPP_SHA256}")
    for addr, old_hex, _, _ in SITES_SPEC:
        got = raw[addr - BASE:addr - BASE + 4].hex()
        if got != old_hex:
            raise SystemExit(f"Site mismatch at {addr:#x}: got {got}, expected {old_hex}")
    for addr, ln, exp_hex, note in GUARDS_SPEC:
        got = raw[addr - BASE:addr - BASE + ln].hex()
        if got != exp_hex:
            raise SystemExit(f"Guard mismatch at {addr:#x} ({note}): got {got}, expected {exp_hex}")


def hx4(b: bytes) -> str:
    return ", ".join(f"0x{x:02x}" for x in b)


def hx16(b: bytes) -> str:
    padded = list(b) + [0] * (16 - len(b))
    return ", ".join(f"0x{x:02x}" for x in padded)


def write_outputs() -> None:
    design = {
        "schema_version": 1,
        "design": "ibisroll_a7iv_v1",
        "build": "a7iv_602",
        "camera": "ILCE-7M4 (A7 IV), firmware 6.02",
        "title": "4-Axis Anamorphic IBIS Roll Lock (disable Roll stabilization, keep Pitch/Yaw/X/Y; volatile DMA RAM only)",
        "kind": "ram_words",
        "status": "offline-emulated only, not yet run on physical hardware",
        "artifact": "cpapp-b.bin, RAM only (load base 0x108000)",
        "cpapp_sha256": EXPECTED_CPAPP_SHA256,
        "persistent_writes": False,
        "sites": [
            {
                "ram_address": f"0x{addr:x}",
                "file_off": f"0x{addr - BASE:x}",
                "len": 4,
                "old": old_hex,
                "new": new_hex,
                "note": note,
            }
            for addr, old_hex, new_hex, note in SITES_SPEC
        ],
        "guards": [
            {
                "ram_address": f"0x{addr:x}",
                "file_off": f"0x{addr - BASE:x}",
                "len": ln,
                "bytes": exp_hex,
                "note": note,
            }
            for addr, ln, exp_hex, note in GUARDS_SPEC
        ],
        "summary": {
            "sites": len(SITES_SPEC),
            "bytes": len(SITES_SPEC) * 4,
            "roll_filter": "0x9b54a2 (b #0x9b54b4 forced to reset Roll accumulators 0x014ae642/0x014ae646/0x0140b138..0x0140b160)",
            "roll_getters": "0x9b5f9c (XY), 0x9b5fb6 (angle1), 0x9b5fc4 (angle2)",
        },
    }
    txt = json.dumps(design, indent=1) + "\n"
    DESIGN_OUT.write_text(txt, encoding="utf8")
    CONTRIB_DESIGN_OUT.write_text(txt, encoding="utf8")

    lines = [
        "/* Generated by contrib/a7iv/ibisroll/gen_ibisroll_a7iv.py. Do not edit. */",
        f"/* cpapp-b.bin {EXPECTED_CPAPP_SHA256[:16]}... (ILCE-7M4 / A7 IV, firmware 6.02, load base 0x108000). */",
        '#define WORDS_DESIGN "ibisroll_a7iv_v1"',
        "struct ram_word { u32 address; u8 stock[4]; u8 changed[4]; };",
        "static const struct ram_word ram_words[] = {",
    ]
    for addr, old_hex, new_hex, note in SITES_SPEC:
        lines.append(
            f"    {{ 0x{addr:x}, {{ {hx4(bytes.fromhex(old_hex))} }}, {{ {hx4(bytes.fromhex(new_hex))} }} }}, /* {note} */"
        )
    lines += [
        "};",
        "struct ram_guard { u32 address; u32 len; u8 bytes[16]; };",
        "static const struct ram_guard ram_guards[] = {",
    ]
    for addr, ln, exp_hex, note in GUARDS_SPEC:
        lines.append(
            f"    {{ 0x{addr:x}, {ln}, {{ {hx16(bytes.fromhex(exp_hex))} }} }}, /* {note} */"
        )
    lines.append("};")
    HEADER_OUT.write_text("\n".join(lines) + "\n", encoding="ascii")


def compile_libs(readcheck_c: Path, sen_so: Path) -> None:
    base_flags = [
        sys.executable, "-m", "ziglang", "cc", "-target", "aarch64-linux-gnu",
        "-std=gnu11", "-O1", "-Wall", "-Wextra", "-Werror", "-fPIC", "-shared",
        "-nostdlib", "-ffreestanding", "-fno-stack-protector", "-fno-builtin",
        "-fno-asynchronous-unwind-tables", "-Wl,-soname,libJit.so",
        "-Wl,--no-undefined", "-Wl,-z,now", "-g0", "-s", "-Wl,-z,max-page-size=4096",
    ]
    for lvl in (16, 17):
        out_so = CT6 / "helper" / f"libJit_level{lvl}_ibisroll_a7iv_v1.so"
        subprocess.run(
            base_flags + [
                f"-DLEVEL={lvl}",
                '-DWORDS_H="expected_words_ibisroll_a7iv_v1.h"',
                "-I", str(HERE),
                str(readcheck_c),
                str(sen_so),
                "-o", str(out_so),
            ],
            check=True,
        )
        sha = hashlib.sha256(out_so.read_bytes()).hexdigest()
        print(f"{sha} {out_so.stat().st_size} {out_so.name}")


def main() -> int:
    ap = argparse.ArgumentParser(description="Build ibisroll_a7iv_v1 design JSON, WORDS_H header, and .so helpers.")
    ap.add_argument("--cpapp", type=Path, default=None, help="Optional unpacked A7 IV 6.02 cpapp-b.bin path")
    ap.add_argument("--sencore", type=Path, default=None, help="Path to unpacked libsencore.so when compiling")
    ap.add_argument("--readcheck", type=Path, default=None, help="Path to readcheck.c when compiling")
    ap.add_argument("--compile", action="store_true", help="Compile libJit_level{16,17}_ibisroll_a7iv_v1.so")
    args = ap.parse_args()

    cp_path = args.cpapp or (Path(os.environ["A7IV_CPAPP_B"]) if os.environ.get("A7IV_CPAPP_B") else None)
    verify_layout_and_binary(cp_path)
    write_outputs()
    print(f"Wrote {DESIGN_OUT.relative_to(ROOT)} and {HEADER_OUT.relative_to(ROOT)}")
    if args.compile:
        rc = args.readcheck or (Path(os.environ["A7IV_READCHECK_C"]) if os.environ.get("A7IV_READCHECK_C") else CT6 / "helper/readcheck.c")
        sen = args.sencore or (Path(os.environ["A7IV_LIBSENCORE"]) if os.environ.get("A7IV_LIBSENCORE") else None)
        if not sen or not sen.is_file():
            raise SystemExit("Pass --sencore /path/to/libsencore.so (or set A7IV_LIBSENCORE) when compiling")
        compile_libs(rc, sen)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
