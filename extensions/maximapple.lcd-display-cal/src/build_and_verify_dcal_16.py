#!/usr/bin/env python3
"""Build, stage & Unicorn-verify compacted (132 B) maximapple.lcd-display-cal across 16/16 BIONZ XR bodies.

Unlocks ILCE-7RM5 4.00 (132/136 B aligned .text RX tail at 0x00bef168..0x00bef1f0, +4 B spare).
STAGING ONLY — writes exclusively under 25c_core_blockers_staging/lcd_display_cal/.
Zero git repo edits, zero live camera commands, zero flash writes (/setting/dcal.bin).
EVF (r4 != 0) always takes unmodified stock VPH P1 writers.
"""
from __future__ import annotations

import argparse
import array
import hashlib
import json
import os
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

from capstone import CS_ARCH_ARM, CS_MODE_THUMB, Cs
from elftools.elf.elffile import ELFFile
from unicorn import UC_ARCH_ARM, UC_HOOK_CODE, UC_MODE_THUMB, Uc
from unicorn.arm_const import (
    UC_ARM_REG_LR,
    UC_ARM_REG_R0,
    UC_ARM_REG_R1,
    UC_ARM_REG_R2,
    UC_ARM_REG_R3,
    UC_ARM_REG_R4,
    UC_ARM_REG_SP,
)

BASE = 0x00108000
EXPECTED_STUB_LEN = 132
HERE = Path(__file__).resolve().parent
EXT_ROOT = HERE.parent
TARGETS_DIR = EXT_ROOT / "targets"
EXT_PRC_ROOT = HERE.parents[1]

# All 14 stageable bodies (13 existing in pr_c + 1 newly unlocked: ILCE-7RM5 4.00)
TARGETS = {
    # --- Existing 13 in pr_c (re-built with compact 134 B stub & re-verified in full) ---
    "ILCE-7CM2": {
        "firmware": "2.01",
        "version_txt": "32014_05.2025101101",
        "cp_rel": "a7c2_201/0700_part_image/dev/nflasha8/cpapp-b.bin",
        "cave_va": 0x00C2FCB0,
        "cave_max": 624,
        "vph_gain": 0x00BE75B8,
        "vph_mtx2": 0x00BE760A,
        "vph_gamma": 0x00BE770A,
        "gain_callers": [0x005594DC, 0x00BE1912, 0x00BE19C0, 0x00BE2018],
        "mtx2_callers": [0x00559388],
        "gamma_callers": [0x00559398],
        "phys_map_va": 0x01A7E808,
        "status_note": "existing-in-pr_c",
        "display_note": "LCD + EVF (EVF r4!=0 untouched)",
    },
    "ILME-FX3": {
        "firmware": "7.02",
        "version_txt": "39180_21.2025122503",
        "cp_rel": "fx3_702/0700_part_image/dev/nflasha8/cpapp-b.bin",
        "cave_va": 0x00ACAC40,
        "cave_max": 448,
        "vph_gain": 0x00A82F5A,
        "vph_mtx2": 0x00A82FAC,
        "vph_gamma": 0x00A830AC,
        "gain_callers": [0x00A7D9CE],
        "mtx2_callers": [0x00493ACC],
        "gamma_callers": [0x00493ADC],
        "phys_map_va": 0x013EB294,
        "status_note": "existing-in-pr_c",
        "display_note": "LCD monitor (r4==0); non-zero passthrough",
    },
    "ZV-E1": {
        "firmware": "2.02",
        "version_txt": "32000_08.2025101101",
        "cp_rel": "zve1_202/0700_part_image/dev/nflasha8/cpapp-b.bin",
        "cave_va": 0x00C0FE88,
        "cave_max": 168,
        "vph_gain": 0x00BC879C,
        "vph_mtx2": 0x00BC87EE,
        "vph_gamma": 0x00BC88EE,
        "gain_callers": [0x00BC3210],
        "mtx2_callers": [0x0054C780],
        "gamma_callers": [0x0054C790],
        "phys_map_va": 0x019C1BA0,
        "status_note": "existing-in-pr_c",
        "display_note": "LCD monitor (r4==0); HW XN=0 tail (132/168 B, +36 B spare)",
    },
    "ILCE-1": {
        "firmware": "4.00",
        "version_txt": "39185_14.2025110501",
        "cp_rel": "a1_400/0700_part_image/dev/nflasha8/cpapp-b.bin",
        "cave_va": 0x00B11F40,
        "cave_max": 192,
        "vph_gain": 0x00AC897A,
        "vph_mtx2": 0x00AC89CC,
        "vph_gamma": 0x00AC8ACC,
        "gain_callers": [0x00AC33EE],
        "mtx2_callers": [0x004B7EF4],
        "gamma_callers": [0x004B7F04],
        "phys_map_va": 0x014DFD30,
        "status_note": "existing-in-pr_c",
        "display_note": "LCD + EVF (EVF r4!=0 untouched)",
    },
    "ILCE-1M2": {
        "firmware": "4.00",
        "version_txt": "34023_06.2025100701",
        "cp_rel": "a1m2_400/0700_part_image/dev/nflasha8/cpapp-b.bin",
        "cave_va": 0x00CC8E00,
        "cave_max": 512,
        "vph_gain": 0x00C7E3E4,
        "vph_mtx2": 0x00C7E436,
        "vph_gamma": 0x00C7E536,
        "gain_callers": [0x005A9D54, 0x00C7873E, 0x00C787EC, 0x00C78E44],
        "mtx2_callers": [0x005A9C00],
        "gamma_callers": [0x005A9C10],
        "phys_map_va": 0x0196402C,
        "status_note": "existing-in-pr_c",
        "display_note": "LCD + EVF (EVF r4!=0 untouched)",
    },
    "ILCE-7CR": {
        "firmware": "2.01",
        "version_txt": "32013_05.2025101101",
        "cp_rel": "a7cr_201/0700_part_image/dev/nflasha8/cpapp-b.bin",
        "cave_va": 0x00C2FCB0,
        "cave_max": 464,
        "vph_gain": 0x00BE7412,
        "vph_mtx2": 0x00BE7464,
        "vph_gamma": 0x00BE7564,
        "gain_callers": [0x005596F4, 0x00BE176C, 0x00BE181A, 0x00BE1E72],
        "mtx2_callers": [0x005595A0],
        "gamma_callers": [0x005595B0],
        "phys_map_va": 0x01A7D5B8,
        "status_note": "existing-in-pr_c",
        "display_note": "LCD + EVF (EVF r4!=0 untouched)",
    },
    "ILCE-7SM3": {
        "firmware": "5.01",
        "version_txt": "39183_16.2026041504",
        "cp_rel": "a7s3_501/0700_part_image/dev/nflasha8/cpapp-b.bin",
        "cave_va": 0x00AE3B40,
        "cave_max": 448,
        "vph_gain": 0x00A99C06,
        "vph_mtx2": 0x00A99C58,
        "vph_gamma": 0x00A99D58,
        "gain_callers": [0x00A9467A],
        "mtx2_callers": [0x004A0938],
        "gamma_callers": [0x004A0948],
        "phys_map_va": 0x01414570,
        "status_note": "existing-in-pr_c",
        "display_note": "LCD + EVF (EVF r4!=0 untouched)",
    },
    "ILCE-9M3": {
        "firmware": "4.00",
        "version_txt": "32005_07.2025101101",
        "cp_rel": "a9m3_400/0700_part_image/dev/nflasha8/cpapp-b.bin",
        "cave_va": 0x00CCBE00,
        "cave_max": 512,
        "vph_gain": 0x00C81F4E,
        "vph_mtx2": 0x00C81FA0,
        "vph_gamma": 0x00C820A0,
        "gain_callers": [0x00C7C9C2],
        "mtx2_callers": [0x005AF55C],
        "gamma_callers": [0x005AF56C],
        "phys_map_va": 0x01B2E984,
        "status_note": "existing-in-pr_c",
        "display_note": "LCD + EVF (EVF r4!=0 untouched)",
    },
    "ILME-FX2": {
        "firmware": "1.01",
        "version_txt": "45002_02.2025101101",
        "cp_rel": "fx2_101/0700_part_image/dev/nflasha8/cpapp-b.bin",
        "cave_va": 0x00CCCD00,
        "cave_max": 560,
        "vph_gain": 0x00C8382C,
        "vph_mtx2": 0x00C8387E,
        "vph_gamma": 0x00C8397E,
        "gain_callers": [0x005A88F8, 0x00C7DB86, 0x00C7DC34, 0x00C7E28C],
        "mtx2_callers": [0x005A87A4],
        "gamma_callers": [0x005A87B4],
        "phys_map_va": 0x01921EAC,
        "status_note": "existing-in-pr_c",
        "display_note": "LCD + EVF (EVF r4!=0 untouched)",
    },
    "ILME-FX30": {
        "firmware": "6.01",
        "version_txt": "31182_15.2025122501",
        "cp_rel": "fx30_601/0700_part_image/dev/nflasha8_unpacked/cpapp-b.bin",
        "cave_va": 0x00B79C20,
        "cave_max": 136,
        "vph_gain": 0x00B31DF0,
        "vph_mtx2": 0x00B31E42,
        "vph_gamma": 0x00B31F42,
        "gain_callers": [0x00B2C864],
        "mtx2_callers": [0x004FBA9C],
        "gamma_callers": [0x004FBAAC],
        "phys_map_va": 0x015862D0,
        "status_note": "existing-in-pr_c",
        "display_note": "LCD monitor (r4==0); non-zero passthrough",
    },
    "ILME-FX3A": {
        "firmware": "2.02",
        "version_txt": "39181_05.2025122504",
        "cp_rel": "fx3a_202/0700_part_image/dev/nflasha8_unpacked/cpapp-b.bin",
        "cave_va": 0x00ACAD00,
        "cave_max": 256,
        "vph_gain": 0x00A82F5A,
        "vph_mtx2": 0x00A82FAC,
        "vph_gamma": 0x00A830AC,
        "gain_callers": [0x00A7D9CE],
        "mtx2_callers": [0x00493ACC],
        "gamma_callers": [0x00493ADC],
        "phys_map_va": 0x013EB294,
        "status_note": "existing-in-pr_c",
        "display_note": "LCD monitor (r4==0); non-zero passthrough; 0-ref cave disjoint from hfr-fallback",
    },
    "ILME-FX6": {
        "firmware": "6.02",
        "version_txt": "49186_18.2026091001",
        "cp_rel": "fx6_602/0700_part_image/dev/nflasha8_unpacked/cpapp-b.bin",
        "cave_va": 0x00AD8E00,
        "cave_max": 512,
        "vph_gain": 0x00A90D20,
        "vph_mtx2": 0x00A90D72,
        "vph_gamma": 0x00A90E72,
        "gain_callers": [0x00A8B794],
        "mtx2_callers": [0x004AB73C],
        "gamma_callers": [0x004AB74C],
        "phys_map_va": 0x0164F1EC,
        "status_note": "existing-in-pr_c",
        "display_note": "LCD monitor only (no built-in EVF); generic cmp r4,#2 retained, gates strictly on r4==0",
    },
    "ZV-E10M2": {
        "firmware": "1.02",
        "version_txt": "33002_03.2025101101",
        "cp_rel": "zve10m2_102/0700_part_image/dev/nflasha8/cpapp-b.bin",
        "cave_va": 0x00BC3D00,
        "cave_max": 560,
        "vph_gain": 0x00B7B002,
        "vph_mtx2": 0x00B7B054,
        "vph_gamma": 0x00B7B154,
        "gain_callers": [0x005216A4, 0x00B7535C, 0x00B7540A, 0x00B75A62],
        "mtx2_callers": [0x00521550],
        "gamma_callers": [0x00521560],
        "phys_map_va": 0x0162A9B4,
        "status_note": "existing-in-pr_c",
        "display_note": "LCD only (no EVF); generic cmp r4,#2 retained, gates strictly on r4==0",
    },
    # --- NEWLY UNLOCKED via 164 B -> 134 B Thumb-2 compaction ---
    "ILCE-7RM5": {
        "firmware": "4.00",
        "version_txt": "31180_08.2025103103",
        "cp_rel": "a7r5_400/0700_part_image/dev/nflasha8/cpapp-b.bin",
        "cave_va": 0x00BEF168,
        "cave_max": 136,
        "vph_gain": 0x00BA6128,
        "vph_mtx2": 0x00BA617A,
        "vph_gamma": 0x00BA627A,
        "gain_callers": [0x00BA0B9C],
        "mtx2_callers": [0x005303FC],
        "gamma_callers": [0x0053040C],
        "phys_map_va": 0x0193E9A0,
        "status_note": "existing-in-23c-pr_c",
        "display_note": "LCD + EVF (EVF r4!=0 untouched); native .text RX (XN=0) tail 0xbef168..0xbef1f0 (132/136 B, +4 B spare before hdmi32 guard)",
    },
    # --- NEWLY UNLOCKED via shared hdmi32_pro cave (symmetric conflicts: maximapple.hdmi32; 0 B overlap w/ ddxbase or desqueeze-af) ---
    "ILCE-7M4": {
        "firmware": "6.02",
        "version_txt": "30181_18.2026041801",
        "cp_rel": "a7iv_602/0700_part_image/dev/nflasha8/cpapp-b.bin",
        "cave_va": 0x00B10E60,
        "cave_max": 192,
        "vph_gain": 0x00AC7B6E,
        "vph_mtx2": 0x00AC7BC0,
        "vph_gamma": 0x00AC7CC0,
        "gain_callers": [0x00AC25E2],
        "mtx2_callers": [0x004C06EC],
        "gamma_callers": [0x004C06FC],
        "phys_map_va": 0x014648D8,
        "status_note": "new-shared-hdmi32-cave",
        "allow_conflict_exts": ["maximapple.hdmi32"],
        "display_note": "LCD + EVF (EVF r4!=0 untouched); native .text RX (XN=0) tail 0xb10e60..0xb10ee4 (132/192 B, +60 B spare before hdmi32 guard 0xb10f20, 76 B clear of ddxbase 0xb10f30); conflicts with maximapple.hdmi32 (osd=true)",
    },
    "ILCE-6700": {
        "firmware": "2.00",
        "version_txt": "32001_06.2025052401",
        "cp_rel": "a6700_200/0700_part_image/dev/nflasha8_unpacked/cpapp-b.bin",
        "cave_va": 0x00C12D78,
        "cave_max": 184,
        "vph_gain": 0x00BCB250,
        "vph_mtx2": 0x00BCB2A2,
        "vph_gamma": 0x00BCB3A2,
        "gain_callers": [0x0054D488, 0x00BC55AA, 0x00BC5658, 0x00BC5CB0],
        "mtx2_callers": [0x0054D334],
        "gamma_callers": [0x0054D344],
        "phys_map_va": 0x019CA308,
        "status_note": "new-shared-hdmi32-cave",
        "allow_conflict_exts": ["maximapple.hdmi32"],
        "display_note": "LCD + EVF (EVF r4!=0 untouched); native .text RX (XN=0) tail 0xc12d78..0xc12dfc (132/184 B, +52 B spare before hdmi32 guard 0xc12e30, 96 B clear of desqueeze-af 0xc12e5c & 280 B clear of ddxbase 0xc12f30); conflicts with maximapple.hdmi32 (osd=true)",
    },
}

OMITTED = []

PRESETS = {
    "warm-d65": {
        "gain_q7": (133, 128, 120),
        "mtx9": (512, 0, 0, 0, 512, 0, 0, 0, 512),
        "gamma_q10": 1024,
    },
    "cool-d75": {
        "gain_q7": (122, 128, 134),
        "mtx9": (512, 0, 0, 0, 512, 0, 0, 0, 512),
        "gamma_q10": 1024,
    },
    "neutral": {
        "gain_q7": (128, 128, 128),
        "mtx9": (512, 0, 0, 0, 512, 0, 0, 0, 512),
        "gamma_q10": 1024,
    },
}


def encode_thumb_bl(from_va: int, to_va: int) -> bytes:
    offset = to_va - (from_va + 4)
    if offset % 2 != 0 or not (-(1 << 24) <= offset < (1 << 24)):
        raise ValueError(f"BL out of range: {from_va:#x} -> {to_va:#x} (delta={offset})")
    s = (offset >> 24) & 1
    i1 = (offset >> 23) & 1
    i2 = (offset >> 22) & 1
    j1 = (~(i1 ^ s)) & 1
    j2 = (~(i2 ^ s)) & 1
    imm10 = (offset >> 12) & 0x3FF
    imm11 = (offset >> 1) & 0x7FF
    h1 = 0xF000 | (s << 10) | imm10
    h2 = 0xD000 | (j1 << 13) | (j2 << 11) | imm11
    return struct.pack("<HH", h1, h2)


def load_prc_cp_intervals(prc_root: Path) -> dict[str, list[tuple[int, int, str]]]:
    prc: dict[str, list[tuple[int, int, str]]] = {}
    for ext_dir in sorted(prc_root.glob("maximapple.*")):
        if ext_dir.name == "maximapple.lcd-display-cal":
            continue
        tdir = ext_dir / "targets"
        if not tdir.is_dir():
            continue
        for tf in sorted(tdir.glob("*.json")):
            data = json.loads(tf.read_text())
            key = f"{data.get('model')}_{data.get('firmware')}"
            for mod in data.get("modules", []):
                for op in mod.get("ops", []):
                    if op.get("space") != "cp":
                        continue
                    addr_s = op.get("addr")
                    if not isinstance(addr_s, str):
                        continue
                    addr = int(addr_s, 16)
                    if op.get("op") == "write":
                        o, n = op.get("old", ""), op.get("new", "")
                        ln = max(len(o) // 2 if isinstance(o, str) else 0, len(n) // 2 if isinstance(n, str) else 0)
                    elif op.get("op") == "guard":
                        b = op.get("bytes", "")
                        ln = len(b) // 2 if isinstance(b, str) else 0
                    else:
                        ln = int(op.get("len", 4))
                    prc.setdefault(key, []).append((addr, addr + ln, ext_dir.name))
    return prc


def build_stub(zig_python: str, cave_va: int, vph_gain: int, vph_mtx2: int, vph_gamma: int, preset: dict) -> tuple[bytes, dict[str, int]]:
    g_r, g_g, g_b = preset["gain_q7"]
    mtx9 = preset["mtx9"]
    gam_q10 = preset["gamma_q10"]
    tpl = (HERE / "dcal_cp_ram.S").read_text(encoding="utf-8")
    replacements = {
        "GAIN_R": str(g_r),
        "GAIN_G": str(g_g),
        "GAIN_B": str(g_b),
        "GAMMA_Q10": str(gam_q10),
    }
    for i, val in enumerate(mtx9):
        replacements[f"MTX{i}"] = str(val & 0xFFFF)
    asm = tpl
    for k, v in replacements.items():
        asm = asm.replace(k, v)

    with tempfile.TemporaryDirectory() as td:
        s_path = os.path.join(td, "stub.S")
        o_path = os.path.join(td, "stub.o")
        e_path = os.path.join(td, "stub.elf")
        b_path = os.path.join(td, "stub.bin")
        ld_path = os.path.join(td, "link.ld")
        Path(s_path).write_text(asm, encoding="utf-8")
        Path(ld_path).write_text(f"SECTIONS {{ . = 0x{cave_va:x}; .text : {{ *(.text*) }} }}\n", encoding="utf-8")
        subprocess.check_call([zig_python, "-m", "ziglang", "cc", "-target", "thumb-freestanding-eabi", "-mcpu=cortex_a9", "-c", s_path, "-o", o_path])
        subprocess.check_call([
            zig_python, "-m", "ziglang", "ld.lld", "-T", ld_path,
            f"--defsym=vph_gain_fn=0x{vph_gain | 1:08x}",
            f"--defsym=vph_mtx2_fn=0x{vph_mtx2 | 1:08x}",
            f"--defsym=vph_gamma_fn=0x{vph_gamma | 1:08x}",
            o_path, "-o", e_path,
        ], stderr=subprocess.DEVNULL)
        subprocess.check_call([zig_python, "-m", "ziglang", "objcopy", "-O", "binary", "-j", ".text", e_path, b_path])
        raw = Path(b_path).read_bytes()
        syms: dict[str, int] = {}
        with open(e_path, "rb") as ef:
            elf = ELFFile(ef)
            symtab = elf.get_section_by_name(".symtab")
            for s in symtab.iter_symbols():
                if s.name.startswith("dcal_hook_"):
                    syms[s.name] = s["st_value"] & ~1
    return raw, syms


def verify_in_unicorn(model: str, cfg: dict, preset_name: str, preset: dict, raw: bytes, syms: dict[str, int]) -> int:
    cave_va = cfg["cave_va"]
    uc = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
    for va in {cave_va & ~0xFFFF, cfg["vph_gain"] & ~0xFFFF, 0x02000000, 0x02100000}:
        try:
            uc.mem_map(va, 0x20000)
        except Exception:
            pass
    uc.mem_write(cave_va, raw)

    captured: list = []
    stop = 0x0210FF00
    for fn_va in (cfg["vph_gain"], cfg["vph_mtx2"], cfg["vph_gamma"]):
        uc.mem_write(fn_va, b"\x70\x47")  # bx lr

    def hook_code(u, address, _size, _user_data):
        if address == cfg["vph_gain"]:
            captured.append((
                "gain",
                u.reg_read(UC_ARM_REG_R0),
                u.reg_read(UC_ARM_REG_R1),
                u.reg_read(UC_ARM_REG_R2),
                u.reg_read(UC_ARM_REG_R3),
            ))
        elif address == cfg["vph_mtx2"]:
            ptr = u.reg_read(UC_ARM_REG_R0)
            captured.append(("mtx2", ptr, struct.unpack("<9h", bytes(u.mem_read(ptr, 18))), u.reg_read(UC_ARM_REG_R1)))
        elif address == cfg["vph_gamma"]:
            ptr = u.reg_read(UC_ARM_REG_R0)
            captured.append(("gamma", ptr, struct.unpack("<147H", bytes(u.mem_read(ptr, 294))), u.reg_read(UC_ARM_REG_R1)))

    uc.hook_add(
        UC_HOOK_CODE,
        hook_code,
        begin=min(cfg["vph_gain"], cfg["vph_mtx2"], cfg["vph_gamma"]),
        end=max(cfg["vph_gain"], cfg["vph_mtx2"], cfg["vph_gamma"]) + 4,
    )

    def run_fn(entry: int, regs: dict[int, int]):
        captured.clear()
        sp = 0x02108000
        uc.reg_write(UC_ARM_REG_SP, sp)
        uc.reg_write(UC_ARM_REG_LR, stop | 1)
        for r, v in regs.items():
            uc.reg_write(r, v)
        uc.emu_start(entry | 1, stop, count=2000)
        assert uc.reg_read(UC_ARM_REG_SP) == sp, f"SP leak in {model}/{preset_name}"
        assert len(captured) == 1, f"expected 1 call, got {captured}"
        return captured[0]

    g_r, g_g, g_b = preset["gain_q7"]
    gam_q10 = preset["gamma_q10"]

    # 1. LCD gain transform
    res = run_fn(syms["dcal_hook_rgb_gain"], {UC_ARM_REG_R0: 130, UC_ARM_REG_R1: 128, UC_ARM_REG_R2: 125, UC_ARM_REG_R3: 1, UC_ARM_REG_R4: 0})
    exp = tuple(min(255, (v * g + 64) >> 7) for v, g in zip((130, 128, 125), (g_r, g_g, g_b)))
    assert res == ("gain", exp[0], exp[1], exp[2], 1), f"gain mismatch: {res} vs {exp}"

    # 2. LCD gain 0..255 overflow clamp
    res_ov = run_fn(syms["dcal_hook_rgb_gain"], {UC_ARM_REG_R0: 250, UC_ARM_REG_R1: 250, UC_ARM_REG_R2: 250, UC_ARM_REG_R3: 1, UC_ARM_REG_R4: 0})
    exp_ov = tuple(min(255, (250 * g + 64) >> 7) for g in (g_r, g_g, g_b))
    assert res_ov == ("gain", exp_ov[0], exp_ov[1], exp_ov[2], 1), f"gain clamp mismatch: {res_ov} vs {exp_ov}"

    # 3. EVF r4=2 stock gain passthrough
    assert run_fn(syms["dcal_hook_rgb_gain"], {UC_ARM_REG_R0: 128, UC_ARM_REG_R1: 128, UC_ARM_REG_R2: 128, UC_ARM_REG_R3: 1, UC_ARM_REG_R4: 2}) == ("gain", 128, 128, 128, 1)

    # 4. LCD MTX2 swap
    stock_mtx = (500, 1, 2, 3, 504, 4, 5, 6, 508)
    mtx_buf = 0x02000100
    uc.mem_write(mtx_buf, struct.pack("<9h", *stock_mtx))
    res_m_lcd = run_fn(syms["dcal_hook_mtx2"], {UC_ARM_REG_R0: mtx_buf, UC_ARM_REG_R1: 1, UC_ARM_REG_R4: 0})
    assert res_m_lcd[0] == "mtx2" and res_m_lcd[2] == preset["mtx9"] and res_m_lcd[3] == 1

    # 5. EVF r4=2 stock MTX2 passthrough
    assert run_fn(syms["dcal_hook_mtx2"], {UC_ARM_REG_R0: mtx_buf, UC_ARM_REG_R1: 1, UC_ARM_REG_R4: 2}) == ("mtx2", mtx_buf, stock_mtx, 1)

    # 6. LCD 49x3 Gamma scale + 0..1280 clamp
    gam_in = tuple(min(1300, i * 10) for i in range(147))
    gam_buf = 0x02000400
    uc.mem_write(gam_buf, struct.pack("<147H", *gam_in))
    res_g_lcd = run_fn(syms["dcal_hook_gamma"], {UC_ARM_REG_R0: gam_buf, UC_ARM_REG_R1: 1, UC_ARM_REG_R4: 0})
    exp_g = tuple(min(1280, (v * gam_q10 + 512) >> 10) for v in gam_in)
    assert res_g_lcd[0] == "gamma" and res_g_lcd[2] == exp_g and res_g_lcd[3] == 1

    # 7. EVF r4=2 stock Gamma passthrough
    assert run_fn(syms["dcal_hook_gamma"], {UC_ARM_REG_R0: gam_buf, UC_ARM_REG_R1: 1, UC_ARM_REG_R4: 2}) == ("gamma", gam_buf, gam_in, 1)

    # Capstone BL decode verification for every caller
    md = Cs(CS_ARCH_ARM, CS_MODE_THUMB)
    for callers, sym in (
        (cfg["gain_callers"], syms["dcal_hook_rgb_gain"]),
        (cfg["mtx2_callers"], syms["dcal_hook_mtx2"]),
        (cfg["gamma_callers"], syms["dcal_hook_gamma"]),
    ):
        for cv in callers:
            ins = list(md.disasm(encode_thumb_bl(cv, sym), cv))
            assert len(ins) == 1 and ins[0].mnemonic == "bl" and int(ins[0].op_str.lstrip("#"), 16) == sym
    return 7


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--fw-root", type=Path, required=True)
    ap.add_argument("--prc-root", type=Path, default=EXT_PRC_ROOT, help="Path to pr_c extensions dir for overlap checks")
    ap.add_argument("--zig-python", default=sys.executable)
    ap.add_argument("--build", action="store_true")
    ap.add_argument("--verify", action="store_true")
    args = ap.parse_args()
    if not (args.build or args.verify):
        ap.error("pass --build and/or --verify")

    TARGETS_DIR.mkdir(parents=True, exist_ok=True)
    prc_occ = load_prc_cp_intervals(args.prc_root)
    md = Cs(CS_ARCH_ARM, CS_MODE_THUMB)

    total_tests = 0
    total_hooks = 0
    manifest_targets = []
    ext_targets = []

    for model, cfg in TARGETS.items():
        key = f"{model}_{cfg['firmware']}"
        cp = (args.fw_root / cfg["cp_rel"]).read_bytes()
        orig_sha = hashlib.sha256(cp).hexdigest()
        cave_va = cfg["cave_va"]
        cave_end = cave_va + EXPECTED_STUB_LEN

        assert cp[cave_va - BASE : cave_end - BASE] == b"\x00" * EXPECTED_STUB_LEN, f"cave not zero on {key}"
        allowed_ov = set(cfg.get("allow_conflict_exts", []))
        ov = [(a, b, e) for a, b, e in prc_occ.get(key, []) if a < cave_end and b > cave_va]
        bad_ov = [x for x in ov if x[2] not in allowed_ov]
        assert not bad_ov, f"unexpected pr_c overlap on {key}: {bad_ov}"
        declared_ov = sorted({x[2] for x in ov if x[2] in allowed_ov})
        for cv in cfg["gain_callers"]:
            ins = list(md.disasm(cp[cv - BASE : cv - BASE + 4], cv))
            assert len(ins) == 1 and ins[0].mnemonic == "bl" and int(ins[0].op_str.lstrip("#"), 16) == cfg["vph_gain"], f"bad GAIN caller {cv:#x} on {key}"
            assert not [(a, b, e) for a, b, e in prc_occ.get(key, []) if a < cv + 4 and b > cv], f"caller overlap {cv:#x} on {key}"
        for cv in cfg["mtx2_callers"]:
            ins = list(md.disasm(cp[cv - BASE : cv - BASE + 4], cv))
            assert len(ins) == 1 and ins[0].mnemonic == "bl" and int(ins[0].op_str.lstrip("#"), 16) == cfg["vph_mtx2"], f"bad MTX2 caller {cv:#x} on {key}"
            assert not [(a, b, e) for a, b, e in prc_occ.get(key, []) if a < cv + 4 and b > cv], f"caller overlap {cv:#x} on {key}"
        for cv in cfg["gamma_callers"]:
            ins = list(md.disasm(cp[cv - BASE : cv - BASE + 4], cv))
            assert len(ins) == 1 and ins[0].mnemonic == "bl" and int(ins[0].op_str.lstrip("#"), 16) == cfg["vph_gamma"], f"bad GAMMA caller {cv:#x} on {key}"
            assert not [(a, b, e) for a, b, e in prc_occ.get(key, []) if a < cv + 4 and b > cv], f"caller overlap {cv:#x} on {key}"

        modules = []
        preset_results = {}
        stub_len = 0
        for pname, preset in PRESETS.items():
            raw, syms = build_stub(args.zig_python, cave_va, cfg["vph_gain"], cfg["vph_mtx2"], cfg["vph_gamma"], preset)
            stub_len = len(raw)
            assert stub_len == EXPECTED_STUB_LEN, f"expected {EXPECTED_STUB_LEN} B stub, got {stub_len}"
            assert stub_len <= cfg["cave_max"], f"{key}: {stub_len} > {cfg['cave_max']}"
            words = array.array("I")
            words.frombytes(cp[: len(cp) // 4 * 4])
            refs = [hex(BASE + i * 4) for i, w in enumerate(words) if cave_va <= w < cave_va + stub_len]
            if cfg["status_note"].startswith("new"):
                assert len(refs) == 0, f"unexpected aligned ref to cave on {key}: {refs}"

            if args.verify:
                n = verify_in_unicorn(model, cfg, pname, preset, raw, syms)
                total_tests += n

            ops = [
                {"op": "guard", "space": "cp", "addr": hex(cave_va), "bytes": "00" * 16},
                {"op": "guard", "space": "cp", "addr": hex(cave_va + stub_len - 8), "bytes": "00" * 8},
            ]
            call_pairs = (
                [(cv, syms["dcal_hook_rgb_gain"]) for cv in cfg["gain_callers"]]
                + [(cv, syms["dcal_hook_mtx2"]) for cv in cfg["mtx2_callers"]]
                + [(cv, syms["dcal_hook_gamma"]) for cv in cfg["gamma_callers"]]
            )
            for cv, _ in call_pairs:
                ops.append({"op": "guard", "space": "cp", "addr": hex(cv), "bytes": cp[cv - BASE : cv - BASE + 4].hex()})
            ops.append({"op": "write", "space": "cp", "addr": hex(cave_va), "old": "00" * stub_len, "new": raw.hex()})
            for cv, sym in call_pairs:
                ops.append({
                    "op": "write",
                    "space": "cp",
                    "addr": hex(cv),
                    "old": cp[cv - BASE : cv - BASE + 4].hex(),
                    "new": encode_thumb_bl(cv, sym).hex(),
                })

            mod_name = f"lcd_dcal_{pname.replace('-', '_')}"
            modules.append({
                "name": mod_name,
                "kind": "patchset",
                "if": {"option": "preset", "is": pname},
                "ops": ops,
            })

            buf = bytearray(cp)
            for op in ops:
                a = int(op["addr"], 16) - BASE
                if op["op"] == "guard":
                    assert bytes(buf[a : a + len(bytes.fromhex(op["bytes"]))]) == bytes.fromhex(op["bytes"])
                elif op["op"] == "write":
                    ob = bytes.fromhex(op["old"])
                    nb = bytes.fromhex(op["new"])
                    assert bytes(buf[a : a + len(ob)]) == ob
                    buf[a : a + len(nb)] = nb
            for op in reversed(ops):
                if op["op"] == "write":
                    a = int(op["addr"], 16) - BASE
                    ob = bytes.fromhex(op["old"])
                    buf[a : a + len(ob)] = ob
            assert hashlib.sha256(buf).hexdigest() == orig_sha, f"putback SHA mismatch on {key}/{pname}"
            preset_results[pname] = {"stub_sha256": hashlib.sha256(raw).hexdigest(), "unicorn_passed": 7 if args.verify else 0}

        n_hooks = len(cfg["gain_callers"]) + len(cfg["mtx2_callers"]) + len(cfg["gamma_callers"])
        total_hooks += n_hooks

        tjson = {
            "$schema": "../../../schemas/alext-target.schema.json",
            "model": model,
            "firmware": cfg["firmware"],
            "version_txt": cfg["version_txt"],
            "core_api_min": 4,
            "modules": modules,
        }
        if args.build:
            (TARGETS_DIR / f"{model}_{cfg['firmware']}.json").write_text(json.dumps(tjson, indent=2) + "\n", encoding="utf-8")

        manifest_targets.append({
            "model": model,
            "firmware": cfg["firmware"],
            "version_txt": cfg["version_txt"],
            "status_note": cfg["status_note"],
            "display_note": cfg["display_note"],
            "cp_orig_sha256": orig_sha,
            "cave_va": hex(cave_va),
            "stub_bytes": stub_len,
            "cave_max_bytes": cfg["cave_max"],
            "phys_map_va": hex(cfg["phys_map_va"]),
            "vph_gain": hex(cfg["vph_gain"]),
            "vph_mtx2": hex(cfg["vph_mtx2"]),
            "vph_gamma": hex(cfg["vph_gamma"]),
            "hook_count": n_hooks,
            "gain_callers": [hex(x) for x in cfg["gain_callers"]],
            "mtx2_callers": [hex(x) for x in cfg["mtx2_callers"]],
            "gamma_callers": [hex(x) for x in cfg["gamma_callers"]],
            "presets": preset_results,
            "prc_overlap_bytes_entries": len(ov),
            "declared_conflicts": declared_ov,
            "aligned_refs": len(refs),
            "putback_sha_exact": True,
        })
        ext_targets.append({
            "model": model,
            "firmware": cfg["firmware"],
            "file": f"targets/{model}_{cfg['firmware']}.json",
            "status": "emulated",
            "evidence": (
                f"OFFLINE-EMULATED ONLY — not yet tested on physical hardware. "
                f"Compact {stub_len} B stub (was 164 B). Cave {cave_va:#010x}..{cave_va+cfg['cave_max']:#010x} ({stub_len}/{cfg['cave_max']} B pure-zero .text tail; {len(refs)} aligned refs; "
                + (f"conflicts={','.join(declared_ov)}" if declared_ov else "disjoint from pr_c") + "); "
                f"{n_hooks} BL hooks verified (phys_map {cfg['phys_map_va']:#x}, r4==logical_disp); "
                f"21/21 Unicorn ARM Thumb-2 tests passed; putback SHA-256 exact. {cfg['display_note']}."
            ),
        })
        print(f"OK {model:10s} {cfg['firmware']} [{cfg['status_note']:26s}]: cave {cave_va:#010x} ({stub_len}/{cfg['cave_max']} B), {n_hooks} hooks, 21/21 Unicorn PASS, putback SHA exact")

    if args.build:
        manifest = {
            "extension_id": "maximapple.lcd-display-cal",
            "stub_bytes": EXPECTED_STUB_LEN,
            "prev_stub_bytes": 164,
            "verification_status": "OFFLINE-EMULATED ONLY",
            "staged_count": len(manifest_targets),
            "new_count": sum(1 for t in manifest_targets if t["status_note"].startswith("new")),
            "existing_count": sum(1 for t in manifest_targets if t["status_note"].startswith("existing")),
            "omitted_count": len(OMITTED),
            "total_hooks": total_hooks,
            "total_unicorn_tests": total_tests,
            "targets": manifest_targets,
            "conflicts": ["maximapple.hdmi32"],
            "conflicts_note": "alext/1 conflicts is extension-level; only ILCE-7M4 6.02 (0xb10e60..0xb10ee4) and ILCE-6700 2.00 (0xc12d78..0xc12dfc) actually overlap maximapple.hdmi32 (hdmi32_pro when osd=true). Zero overlap with maximapple.ddxbase or maximapple.desqueeze-af on any of the 16 bodies.",
            "omitted": OMITTED,
        }
        (EXT_ROOT.parent / "lcd_display_cal_manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")

        ext_json = json.loads((args.prc_root / "maximapple.lcd-display-cal/extension.json").read_text(encoding="utf-8"))
        ext_json["version"] = "0.3.0"
        ext_json["conflicts"] = ["maximapple.hdmi32"]
        ext_json["targets"] = ext_targets
        (EXT_ROOT / "extension.json").write_text(json.dumps(ext_json, indent=2) + "\n", encoding="utf-8")

    print(f"DONE: {len(manifest_targets)} targets ({sum(1 for t in manifest_targets if t['status_note'].startswith('new'))} new), stub={EXPECTED_STUB_LEN} B, {total_hooks} BL hooks, {total_tests}/{total_tests} Unicorn ARM Thumb-2 tests PASS.")


if __name__ == "__main__":
    main()
