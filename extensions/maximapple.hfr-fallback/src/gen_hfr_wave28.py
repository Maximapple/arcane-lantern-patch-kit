#!/usr/bin/env python3
"""Reproducible generator and offline Unicorn verifier for maximapple.hfr-fallback
Wave 28 expansion targets (cpapp-b.bin + libmpr.so):
  - ZV-E10M2 1.02 (33002_03.2025101101) [note: only 1.02 exists; no 1.01 dump]
  - ILCE-7M4 6.02 (30181_18.2026041801)
  - ILCE-7CM2 2.01 (32014_05.2025101101)
  - ILME-FX2 1.01 (45002_02.2025101101)

Also records exact binary proof for excluding ILCE-7CR 2.01 (61MP og60-61mp).

Status: OFFLINE-EMULATED ONLY -- not yet tested on physical hardware.

Usage:
    python3 gen_hfr_wave28.py --fw-root <alpk_fw_root> --out <output_dir> [--pr-c <pr_c_dir>]
"""

from __future__ import annotations

import argparse
import hashlib
import json
import struct
import sys
from dataclasses import dataclass, field
from pathlib import Path

CP_VA_BASE = 0x00108000
CP_OG_PICK = 0x0824
CP_SZ_16X9 = 0x08700F00
CP_SZ_3X2 = 0x0A000F00
MPR_CAVE_MAX = 400
ARM_EQ, ARM_NE, ARM_HS, ARM_LO, ARM_HI, ARM_LS = 0, 1, 2, 3, 8, 9


@dataclass
class TargetSpec:
    model: str
    firmware: str
    version_txt: str
    short_tag: str
    repo_tag: str
    fw_cp_rel: str
    fw_mpr_rel: str
    fw_ver_rel: str
    # CP cave & hooks
    cp_mod_name: str
    cp_cave_va: int
    cp_cave_max: int
    cp_g0_hook: int
    cp_g0_cont: int
    cp_g0_base_reg: int          # r5 or r6
    cp_g0_fps_off: int           # [base_reg, #fps_off]
    cp_g1_hook: int
    cp_g1_table: int
    cp_imager_base: int
    cp_g2_hook: int
    cp_g2_cont_og: int
    cp_g2_cont_stock: int
    cp_g2_stock_kind: str        # "cmp_r8_2" | "mov_r1_880"
    cp_g2_og_regs: tuple[int, int]  # (r6/r5, r1)
    cp_g3_hook: int
    cp_g3_cont_og: int
    cp_g3_cont_stock: int
    cp_g3_stock_kind: str        # "cmp_r8_2" | "mov_r5_820"
    cp_g3_og_regs: tuple[int, int]
    # Active ogsq geometry cells (mode_a, va_a, mode_b, va_b, stock_val, active_vals)
    og_mode_a: int
    og_cell_a: int
    og_mode_b: int
    og_cell_b: int
    og_stock_val: int
    og_active_vals: list[int]
    # libmpr.so cave & hooks
    mpr_mod_name: str
    mpr_cave_va: int
    mpr_g0_hook: int
    mpr_g1_hook: int
    mpr_g1_reg: int              # x21 or x22
    mpr_g2_hook: int
    mpr_g3_hook: int
    mpr_g4_hook: int
    mpr_g4_kind: str             # "x26_d4" | "x0_d8"
    mpr_g5_hook: int
    mpr_g5_w_reg: int            # w7
    mpr_g5_h_reg: int            # w6
    mpr_g6_hook: int
    mpr_g6_cont: int
    mpr_fps_cap: int
    declared_conflicts: list[str]
    step_level_base: int         # HF16/HF17/HM16/HM17 levels
    notes: list[str] = field(default_factory=list)


TARGETS: list[TargetSpec] = [
    TargetSpec(
        model="ZV-E10M2",
        firmware="1.02",
        version_txt="33002_03.2025101101",
        short_tag="zve10m2",
        repo_tag="zve10ii",
        fw_cp_rel="zve10m2_102/0700_part_image/dev/nflasha8/cpapp-b.bin",
        fw_mpr_rel="zve10m2_102/0700_part_image/dev/nflasha15/lib/libmpr.so",
        fw_ver_rel="zve10m2_102/0700_part_image/dev/nflasha7/version.txt",
        cp_mod_name="hfr_cp_zve10m2",
        cp_cave_va=0x00BC35C0,
        cp_cave_max=256,
        cp_g0_hook=0x0049987A,
        cp_g0_cont=0x004998F6,
        cp_g0_base_reg=5,
        cp_g0_fps_off=0x90,
        cp_g1_hook=0x001E0428,
        cp_g1_table=0x001E044C,
        cp_imager_base=0x01459E94,
        cp_g2_hook=0x00482E2C,
        cp_g2_cont_og=0x00482E6C,
        cp_g2_cont_stock=0x00482E30,
        cp_g2_stock_kind="cmp_r8_2",
        cp_g2_og_regs=(6, 1),
        cp_g3_hook=0x00ABC392,
        cp_g3_cont_og=0x00ABC3BA,
        cp_g3_cont_stock=0x00ABC396,
        cp_g3_stock_kind="cmp_r8_2",
        cp_g3_og_regs=(6, 1),
        # Note: 0x820 (0xd0838a=0x01f6) is 5612-wide crop, NOT in ogsq_zve10m2_v1.
        # Active modes in L5 (ogsq_zve10m2_v1 -> 0x005e) and W5 (ogsqa_zve10m2_v1 -> 0x00d6)
        # include 0x830, 0x880, 0x890, 0x8c0, 0x8d0.
        og_mode_a=0x0880,
        og_cell_a=0x00D083A2,
        og_mode_b=0x08C0,
        og_cell_b=0x00D083BA,
        og_stock_val=0x0196,
        og_active_vals=[0x005E, 0x00D6],
        mpr_mod_name="hfr_mpr_zve10m2",
        mpr_cave_va=0x00066F00,
        mpr_g0_hook=0x001FD250,
        mpr_g1_hook=0x00105C0C,
        mpr_g1_reg=22,
        mpr_g2_hook=0x000C5A34,
        mpr_g3_hook=0x000C5CA4,
        mpr_g4_hook=0x000C62E0,
        mpr_g4_kind="x26_d4",
        mpr_g5_hook=0x001FD70C,
        mpr_g5_w_reg=7,
        mpr_g5_h_reg=6,
        mpr_g6_hook=0x0022D938,
        mpr_g6_cont=0x0022D950,
        mpr_fps_cap=25,
        declared_conflicts=["maximapple.xml3x2"],
        step_level_base=8716,
        notes=[
            "Firmware 1.02 only (no 1.01 dump exists in unpacked corpus).",
            "chk_og checks modes 0x880 (0xd083a2) & 0x8c0 (0xd083ba) for both 0x005e (L5 ogsq_zve10m2_v1) and 0x00d6 (W5 ogsqa_zve10m2_v1).",
            "0x820 (0xd0838a=0x01f6) is the 5612-wide crop mode and is untouched by ogsq_zve10m2_v1.",
            "0 B CP overlap with hdmi32, lcd-display-cal, desqueeze-af, ddxbase.",
            "Confirm *(uint16_t*)0x0145a3c4 (Imager+0x530) with a read-only live probe before HW use.",
        ],
    ),
    TargetSpec(
        model="ILCE-7M4",
        firmware="6.02",
        version_txt="30181_18.2026041801",
        short_tag="a7iv",
        repo_tag="a7iv",
        fw_cp_rel="a7iv_602/0700_part_image/dev/nflasha8/cpapp-b.bin",
        fw_mpr_rel="a7iv_602/0700_part_image/dev/nflasha15/lib/libmpr.so",
        fw_ver_rel="a7iv_602/0700_part_image/dev/nflasha7/version.txt",
        cp_mod_name="hfr_cp_a7iv",
        cp_cave_va=0x00B10E5C,
        cp_cave_max=212,  # 0x00b10e5c..0x00b10f30, 4B-aligned, strictly before ddxbase guard @ 0x00b10f30
        cp_g0_hook=0x004456BA,
        cp_g0_cont=0x00445728,
        cp_g0_base_reg=6,
        cp_g0_fps_off=0x68,
        cp_g1_hook=0x001E4BA4,
        cp_g1_table=0x001E4BC8,
        cp_imager_base=0x012BA16C,
        cp_g2_hook=0x00430CEC,
        cp_g2_cont_og=0x00430D2C,
        cp_g2_cont_stock=0x00430CF0,
        cp_g2_stock_kind="cmp_r8_2",
        cp_g2_og_regs=(6, 1),
        cp_g3_hook=0x00A1C8BE,
        cp_g3_cont_og=0x00A1C8E6,
        cp_g3_cont_stock=0x00A1C8C2,
        cp_g3_stock_kind="cmp_r8_2",
        cp_g3_og_regs=(6, 1),
        # 33MP open gate: ogsq880_v1 (0x880 PAL 25p) & ogsq_v3 (0x8c0 NTSC 24p): 0x016e -> 0x0000
        og_mode_a=0x0880,
        og_cell_a=0x00C3DC86,
        og_mode_b=0x08C0,
        og_cell_b=0x00C3DC92,
        og_stock_val=0x016E,
        og_active_vals=[0x0000],
        mpr_mod_name="hfr_mpr_a7iv",
        mpr_cave_va=0x0006E240,
        mpr_g0_hook=0x00222750,
        mpr_g1_hook=0x0011F474,
        mpr_g1_reg=21,
        mpr_g2_hook=0x000D2B7C,
        mpr_g3_hook=0x000D2E5C,
        mpr_g4_hook=0x000D6874,
        mpr_g4_kind="x0_d8",
        mpr_g5_hook=0x00222C0C,
        mpr_g5_w_reg=7,
        mpr_g5_h_reg=6,
        mpr_g6_hook=0x00252FDC,
        mpr_g6_cont=0x00252FF4,
        mpr_fps_cap=25,
        declared_conflicts=["maximapple.xml3x2", "maximapple.hdmi32", "maximapple.lcd-display-cal"],
        step_level_base=8716,
        notes=[
            "33MP open gate covers 24p (0x8c0) and 25p (0x880) only; 30p/50p/60p/120p fall back to 16:9 (FPS cap 25).",
            "Tightened 224/224 B Thumb-2 stub fits 0x00b10e60..0x00b10f40 with 0 B touching ddxbase (0x00b10f40).",
            "Symmetric conflicts declared with hdmi32_pro (0xb10e60..0xb10f20), lcd-display-cal (0xb10e60..0xb10ee4), xml3x2.",
            "g4 uses x0+6/x0+4 and [x22+0x1d8]; g5 uses w7=width, w6=height; g0 FPS enum at [r6+0x68].",
            "Confirm *(uint16_t*)0x012ba69c (Imager+0x530) with a read-only live probe before HW use.",
        ],
    ),
    TargetSpec(
        model="ILCE-7CM2",
        firmware="2.01",
        version_txt="32014_05.2025101101",
        short_tag="a7cii",
        repo_tag="a7cii",
        fw_cp_rel="a7c2_201/0700_part_image/dev/nflasha8/cpapp-b.bin",
        fw_mpr_rel="a7c2_201/0700_part_image/dev/nflasha15/lib/libmpr.so",
        fw_ver_rel="a7c2_201/0700_part_image/dev/nflasha7/version.txt",
        cp_mod_name="hfr_cp_a7cii",
        cp_cave_va=0x00C2F8C0,
        cp_cave_max=288,  # 0x00c2f8c0..0x00c2f9e0, 0 aligned refs, 0 pr_c overlaps
        cp_g0_hook=0x004D43B0,
        cp_g0_cont=0x004D442C,
        cp_g0_base_reg=6,
        cp_g0_fps_off=0x88,
        cp_g1_hook=0x001F8F24,
        cp_g1_table=0x001F8F48,
        cp_imager_base=0x018AEE1C,
        cp_g2_hook=0x004C02B8,
        cp_g2_cont_og=0x004C02F8,
        cp_g2_cont_stock=0x004C02BC,
        cp_g2_stock_kind="cmp_r8_2",
        cp_g2_og_regs=(6, 1),
        cp_g3_hook=0x00B29BC8,
        cp_g3_cont_og=0x00B29BF0,
        cp_g3_cont_stock=0x00B29BCC,
        cp_g3_stock_kind="cmp_r8_2",
        cp_g3_og_regs=(6, 1),
        og_mode_a=0x0880,
        og_cell_a=0x00D9958E,
        og_mode_b=0x08C0,
        og_cell_b=0x00D9959A,
        og_stock_val=0x016E,
        og_active_vals=[0x0000],
        mpr_mod_name="hfr_mpr_a7cii",
        mpr_cave_va=0x0006E2E0,
        mpr_g0_hook=0x0021EE44,
        mpr_g1_hook=0x0011E3B4,
        mpr_g1_reg=21,
        mpr_g2_hook=0x000D2CC4,
        mpr_g3_hook=0x000D2FA4,
        mpr_g4_hook=0x000D69BC,
        mpr_g4_kind="x0_d8",
        mpr_g5_hook=0x0021F300,
        mpr_g5_w_reg=7,
        mpr_g5_h_reg=6,
        mpr_g6_hook=0x0024F64C,
        mpr_g6_cont=0x0024F664,
        mpr_fps_cap=25,
        declared_conflicts=["maximapple.xml3x2"],
        step_level_base=8716,
        notes=[
            "33MP open gate covers 24p (0x8c0) and 25p (0x880) only; 30p/50p/60p/120p fall back to 16:9 (FPS cap 25).",
            "0 B CP overlap with hdmi32, desqueeze-af, waveform-v2, lcd-display-cal, ddxbase.",
            "g4 uses x0+6/x0+4 and [x22+0x1d8]; g5 uses w7=width, w6=height; g0 FPS enum at [r6+0x88].",
            "Confirm *(uint16_t*)0x018af34c (Imager+0x530) with a read-only live probe before HW use.",
        ],
    ),
    TargetSpec(
        model="ILME-FX2",
        firmware="1.01",
        version_txt="45002_02.2025101101",
        short_tag="fx2",
        repo_tag="fx2",
        fw_cp_rel="fx2_101/0700_part_image/dev/nflasha8/cpapp-b.bin",
        fw_mpr_rel="fx2_101/0700_part_image/dev/nflasha15/lib/libmpr.so",
        fw_ver_rel="fx2_101/0700_part_image/dev/nflasha7/version.txt",
        cp_mod_name="hfr_cp_fx2",
        cp_cave_va=0x00CCC700,
        cp_cave_max=256,
        cp_g0_hook=0x0051FCEE,
        cp_g0_cont=0x0051FD6A,
        cp_g0_base_reg=5,
        cp_g0_fps_off=0x90,
        cp_g1_hook=0x001F9EC4,
        cp_g1_table=0x001F9EE8,
        cp_imager_base=0x01750AF4,
        cp_g2_hook=0x005090AC,
        cp_g2_cont_og=0x005090C8,
        cp_g2_cont_stock=0x005090B0,
        cp_g2_stock_kind="mov_r1_880",
        cp_g2_og_regs=(6, 1),
        cp_g3_hook=0x00BC2EC2,
        cp_g3_cont_og=0x00BC2ECA,
        cp_g3_cont_stock=0x00BC2EC6,
        cp_g3_stock_kind="mov_r5_820",
        cp_g3_og_regs=(5, 1),
        og_mode_a=0x0880,
        og_cell_a=0x00E40746,
        og_mode_b=0x08C0,
        og_cell_b=0x00E40752,
        og_stock_val=0x016E,
        og_active_vals=[0x0000],
        mpr_mod_name="hfr_mpr_fx2",
        mpr_cave_va=0x0006E740,
        mpr_g0_hook=0x0021EF9C,
        mpr_g1_hook=0x0011E3A0,
        mpr_g1_reg=21,
        mpr_g2_hook=0x000D2CC4,
        mpr_g3_hook=0x000D2FA4,
        mpr_g4_hook=0x000D69BC,
        mpr_g4_kind="x0_d8",
        mpr_g5_hook=0x0021F458,
        mpr_g5_w_reg=7,
        mpr_g5_h_reg=6,
        mpr_g6_hook=0x0024F7A4,
        mpr_g6_cont=0x0024F7BC,
        mpr_fps_cap=25,
        declared_conflicts=["maximapple.xml3x2"],
        step_level_base=8716,
        notes=[
            "33MP open gate covers 24p (0x8c0) and 25p (0x880) only; 30p/50p/60p/120p fall back to 16:9 (FPS cap 25).",
            "FX2 newer CP codegen: g0 uses r5+0x90/r4; g2 hooks mov.w r1,#0x880 @ 0x5090ac; g3 hooks mov.w r5,#0x820 @ 0xbc2ec2 (r5/r1 instead of r6/r1).",
            "0 B CP overlap with hdmi32, desqueeze-af, lcd-display-cal, ddxbase.",
            "Confirm *(uint16_t*)0x01751024 (Imager+0x530) with a read-only live probe before HW use.",
        ],
    ),
]


# ---------------------------------------------------------------------------
# Minimal exact Thumb-2 encoder (verified via Capstone round-trip)
# ---------------------------------------------------------------------------
class T2Asm:
    def __init__(self, base: int):
        self.base = base
        self.items: list[tuple] = []

    def label(self, name: str) -> None:
        self.items.append(("label", name))

    def _hw(self, v: int) -> None:
        self.items.append(("raw", struct.pack("<H", v & 0xFFFF)))

    def _w32(self, hw1: int, hw2: int) -> None:
        self.items.append(("raw", struct.pack("<HH", hw1 & 0xFFFF, hw2 & 0xFFFF)))

    def raw_bytes(self, b: bytes) -> None:
        self.items.append(("raw", b))

    def cmp_imm8(self, rn: int, imm: int) -> None:
        assert 0 <= rn <= 7 and 0 <= imm <= 255
        self._hw(0x2800 | (rn << 8) | imm)

    def movs_imm8(self, rd: int, imm: int) -> None:
        assert 0 <= rd <= 7 and 0 <= imm <= 255
        self._hw(0x2000 | (rd << 8) | imm)

    def mov_reg(self, rd: int, rm: int) -> None:
        # 16-bit Thumb MOV (register) T1 encoding: 0x4600 | (D<<7) | (rm<<3) | rd
        self._hw(0x4600 | (((rd >> 3) & 1) << 7) | ((rm & 0xF) << 3) | (rd & 0x7))

    def ldr_imm5(self, rt: int, rn: int, imm_bytes: int) -> None:
        assert 0 <= rt <= 7 and 0 <= rn <= 7 and imm_bytes % 4 == 0 and (imm_bytes // 4) <= 31
        self._hw(0x6800 | ((imm_bytes // 4) << 6) | (rn << 3) | rt)

    def ldrh_imm5(self, rt: int, rn: int, imm_bytes: int) -> None:
        assert 0 <= rt <= 7 and 0 <= rn <= 7 and imm_bytes % 2 == 0 and (imm_bytes // 2) <= 31
        self._hw(0x8800 | ((imm_bytes // 2) << 6) | (rn << 3) | rt)

    def bx(self, rm: int) -> None:
        self._hw(0x4700 | (rm << 3))

    def push(self, regmask: int) -> None:
        m = (regmask >> 14) & 1
        self._hw(0xB400 | (m << 8) | (regmask & 0xFF))

    def pop_lr(self) -> None:
        self._w32(0xF85D, 0xEB04)

    def it(self, firstcond: int, mask: int = 0x8) -> None:
        self._hw(0xBF00 | (firstcond << 4) | mask)

    def b_cond(self, cond: int, target: str) -> None:
        self.items.append(("fix", "b_cond", target, cond))

    def b_uncond(self, target: str) -> None:
        self.items.append(("fix", "b_t2", target))

    def cbz(self, rn: int, target: str, nz: bool = False) -> None:
        assert 0 <= rn <= 7
        self.items.append(("fix", "cbz", target, rn, nz))

    def movw(self, rd: int, imm16: int) -> None:
        assert 0 <= rd <= 14 and 0 <= imm16 <= 0xFFFF
        i = (imm16 >> 11) & 1
        imm4 = (imm16 >> 12) & 0xF
        imm3 = (imm16 >> 8) & 0x7
        imm8 = imm16 & 0xFF
        self._w32(0xF240 | (i << 10) | imm4, (imm3 << 12) | (rd << 8) | imm8)

    def movt(self, rd: int, imm16: int) -> None:
        assert 0 <= rd <= 14 and 0 <= imm16 <= 0xFFFF
        i = (imm16 >> 11) & 1
        imm4 = (imm16 >> 12) & 0xF
        imm3 = (imm16 >> 8) & 0x7
        imm8 = imm16 & 0xFF
        self._w32(0xF2C0 | (i << 10) | imm4, (imm3 << 12) | (rd << 8) | imm8)

    def ldr_w_imm12(self, rt: int, rn: int, imm12: int) -> None:
        assert 0 <= rt <= 14 and 0 <= rn <= 15 and 0 <= imm12 <= 0xFFF
        self._w32(0xF8D0 | rn, (rt << 12) | imm12)

    def ldr_w_reg_lsl(self, rt: int, rn: int, rm: int, shift: int = 0) -> None:
        assert 0 <= shift <= 3
        self._w32(0xF850 | rn, (rt << 12) | (shift << 4) | rm)

    def ubfx(self, rd: int, rn: int, lsb: int, width: int) -> None:
        widthm1 = width - 1
        imm3 = (lsb >> 2) & 0x7
        imm2 = lsb & 0x3
        self._w32(0xF3C0 | rn, (imm3 << 12) | (rd << 8) | (imm2 << 6) | widthm1)

    @staticmethod
    def _encode_t2_mod_imm(imm: int) -> tuple[int, int, int]:
        if 0 <= imm <= 0xFF:
            return 0, 0, imm
        for rot in range(8, 32):
            v = ((imm << rot) | (imm >> (32 - rot))) & 0xFFFFFFFF
            if 0x80 <= v <= 0xFF:
                for enc in range(8, 32):
                    test = ((v >> enc) | (v << (32 - enc))) & 0xFFFFFFFF
                    if test == imm:
                        return (enc >> 4) & 1, (enc >> 1) & 7, ((enc & 1) << 7) | (v & 0x7F)
        raise ValueError(f"Cannot encode T2 mod imm 0x{imm:x}")

    def cmp_w_imm(self, rn: int, imm: int) -> None:
        i, imm3, imm8 = self._encode_t2_mod_imm(imm)
        self._w32(0xF1B0 | (i << 10) | rn, (imm3 << 12) | 0x0F00 | imm8)

    def mov_w_imm(self, rd: int, imm: int) -> None:
        i, imm3, imm8 = self._encode_t2_mod_imm(imm)
        self._w32(0xF04F | (i << 10), (imm3 << 12) | (rd << 8) | imm8)

    def b_w(self, target_va: int | str) -> None:
        self.items.append(("fix", "b_w", target_va))

    def bl(self, target_va: int | str) -> None:
        self.items.append(("fix", "bl", target_va))

    @staticmethod
    def encode_bw_or_bl(pc_addr: int, target_va: int, is_bl: bool) -> bytes:
        diff = target_va - (pc_addr + 4)
        assert diff % 2 == 0 and -(1 << 24) <= diff < (1 << 24), f"branch out of range: {diff}"
        s = (diff >> 24) & 1
        i1 = (diff >> 23) & 1
        i2 = (diff >> 22) & 1
        j1 = (~i1 ^ s) & 1
        j2 = (~i2 ^ s) & 1
        imm10 = (diff >> 12) & 0x3FF
        imm11 = (diff >> 1) & 0x7FF
        hw1 = 0xF000 | (s << 10) | imm10
        hw2 = (0xD000 if is_bl else 0x9000) | (j1 << 13) | (j2 << 11) | imm11
        return struct.pack("<HH", hw1, hw2)

    def build(self) -> tuple[bytes, dict[str, int]]:
        off = 0
        labels: dict[str, int] = {}
        for it in self.items:
            k = it[0]
            if k == "label":
                labels[it[1]] = self.base + off
            elif k == "raw":
                off += len(it[1])
            elif k == "fix":
                off += 4 if it[1] in ("b_w", "bl") else 2
        out = bytearray()
        for it in self.items:
            k = it[0]
            if k == "label":
                continue
            if k == "raw":
                out.extend(it[1])
            elif k == "fix":
                fk = it[1]
                pc = self.base + len(out)
                tgt = labels[it[2]] if isinstance(it[2], str) else it[2]
                if fk == "b_cond":
                    diff = tgt - (pc + 4)
                    assert diff % 2 == 0 and -256 <= diff <= 254, f"b_cond out of range: {diff}"
                    out.extend(struct.pack("<H", 0xD000 | (it[3] << 8) | ((diff >> 1) & 0xFF)))
                elif fk == "b_t2":
                    diff = tgt - (pc + 4)
                    assert diff % 2 == 0 and -2048 <= diff <= 2046, f"b_t2 out of range: {diff}"
                    out.extend(struct.pack("<H", 0xE000 | ((diff >> 1) & 0x7FF)))
                elif fk == "cbz":
                    diff = tgt - (pc + 4)
                    assert diff % 2 == 0 and 0 <= diff <= 126, f"cbz out of range: {diff} at {it[2]}"
                    i = (diff >> 6) & 1
                    imm5 = (diff >> 1) & 0x1F
                    out.extend(struct.pack("<H", 0xB100 | ((1 if it[4] else 0) << 11) | (i << 9) | (imm5 << 3) | it[3]))
                elif fk == "b_w":
                    out.extend(self.encode_bw_or_bl(pc, tgt, False))
                elif fk == "bl":
                    out.extend(self.encode_bw_or_bl(pc, tgt, True))
        return bytes(out), labels


# ---------------------------------------------------------------------------
# Minimal exact AArch64 encoder (verified via Capstone round-trip)
# ---------------------------------------------------------------------------
class A64Asm:
    def __init__(self, base: int):
        self.base = base
        self.items: list[tuple] = []

    def label(self, name: str) -> None:
        self.items.append(("label", name))

    def _i(self, w: int) -> None:
        self.items.append(("raw", w & 0xFFFFFFFF))

    def ldrh(self, rt: int, rn: int, off: int) -> None:
        assert off % 2 == 0 and 0 <= off // 2 <= 0xFFF
        self._i(0x79400000 | ((off // 2) << 10) | (rn << 5) | rt)

    def strh(self, rt: int, rn: int, off: int) -> None:
        assert off % 2 == 0 and 0 <= off // 2 <= 0xFFF
        self._i(0x79000000 | ((off // 2) << 10) | (rn << 5) | rt)

    def ldr_w(self, rt: int, rn: int, off: int) -> None:
        assert off % 4 == 0 and 0 <= off // 4 <= 0xFFF
        self._i(0xB9400000 | ((off // 4) << 10) | (rn << 5) | rt)

    def str_w(self, rt: int, rn: int, off: int) -> None:
        assert off % 4 == 0 and 0 <= off // 4 <= 0xFFF
        self._i(0xB9000000 | ((off // 4) << 10) | (rn << 5) | rt)

    def strb(self, rt: int, rn: int, off: int) -> None:
        assert 0 <= off <= 0xFFF
        self._i(0x39000000 | (off << 10) | (rn << 5) | rt)

    def cmp_w_imm(self, rn: int, imm12: int) -> None:
        assert 0 <= imm12 <= 0xFFF
        self._i(0x7100001F | (imm12 << 10) | (rn << 5))

    def cmp_x_reg(self, rn: int, rm: int) -> None:
        self._i(0xEB00001F | (rm << 16) | (rn << 5))

    def mov_w_imm(self, rd: int, imm16: int) -> None:
        assert 0 <= imm16 <= 0xFFFF
        self._i(0x52800000 | (imm16 << 5) | rd)

    def csel_w(self, rd: int, rn: int, rm: int, cond: int) -> None:
        self._i(0x1A800000 | (rm << 16) | (cond << 12) | (rn << 5) | rd)

    def umull(self, rd: int, rn: int, rm: int) -> None:
        self._i(0x9BA07C00 | (rm << 16) | (rn << 5) | rd)

    def b(self, target: int | str) -> None:
        self.items.append(("fix", "b", target))

    def b_cond(self, cond: int, target: str) -> None:
        self.items.append(("fix", "b_cond", target, cond))

    def cbz_w(self, rt: int, target: str) -> None:
        self.items.append(("fix", "cbz_w", target, rt))

    @staticmethod
    def encode_b(pc: int, tgt: int) -> bytes:
        diff = tgt - pc
        assert diff % 4 == 0 and -(1 << 27) <= diff < (1 << 27)
        return struct.pack("<I", 0x14000000 | ((diff >> 2) & 0x03FFFFFF))

    def build(self) -> tuple[bytes, dict[str, int]]:
        off = 0
        labels: dict[str, int] = {}
        for it in self.items:
            if it[0] == "label":
                labels[it[1]] = self.base + off
            else:
                off += 4
        out = bytearray()
        for it in self.items:
            if it[0] == "label":
                continue
            pc = self.base + len(out)
            if it[0] == "raw":
                out.extend(struct.pack("<I", it[1]))
            else:
                fk = it[1]
                tgt = labels[it[2]] if isinstance(it[2], str) else it[2]
                diff = tgt - pc
                assert diff % 4 == 0
                if fk == "b":
                    out.extend(self.encode_b(pc, tgt))
                elif fk == "b_cond":
                    assert -(1 << 20) <= diff < (1 << 20)
                    out.extend(struct.pack("<I", 0x54000000 | (((diff >> 2) & 0x7FFFF) << 5) | it[3]))
                elif fk == "cbz_w":
                    assert -(1 << 20) <= diff < (1 << 20)
                    out.extend(struct.pack("<I", 0x34000000 | (((diff >> 2) & 0x7FFFF) << 5) | it[3]))
        return bytes(out), labels


def emit_active_cmp(a: T2Asm, reg: int, active_vals: list[int], eq_label: str) -> None:
    """Branch to eq_label iff reg equals any value in active_vals."""
    for v in active_vals:
        a.cmp_imm8(reg, v)
        a.b_cond(ARM_EQ, eq_label)


def build_cp_stub(spec: TargetSpec) -> tuple[bytes, dict[str, int]]:
    assert (spec.og_cell_a >> 16) == (spec.og_cell_b >> 16), "cell hi halfword must match"
    assert 0 <= spec.og_cell_b - spec.og_cell_a <= 62 and (spec.og_cell_b - spec.og_cell_a) % 2 == 0
    cell_hi = spec.og_cell_a >> 16
    cell_delta = spec.og_cell_b - spec.og_cell_a
    imager_mode_va = spec.cp_imager_base + 0x530

    a = T2Asm(spec.cp_cave_va)

    # Shared helper: chk_og(r0=raw_mode) -> r0=1 iff mode in {og_mode_a, og_mode_b} and cell in og_active_vals
    a.label("chk_og")
    a.ubfx(0, 0, 0, 13)
    a.cmp_w_imm(0, spec.og_mode_a)
    a.b_cond(ARM_EQ, "chk_a")
    a.cmp_w_imm(0, spec.og_mode_b)
    a.b_cond(ARM_NE, "chk_no")
    a.movw(0, spec.og_cell_b & 0xFFFF)
    a.b_uncond("chk_ld")
    a.label("chk_a")
    a.movw(0, spec.og_cell_a & 0xFFFF)
    a.label("chk_ld")
    a.movt(0, cell_hi)
    a.ldrh_imm5(0, 0, 0)
    if len(spec.og_active_vals) == 1:
        a.cmp_imm8(0, spec.og_active_vals[0])
        a.it(ARM_EQ, 0xC)  # ite eq
        a.movs_imm8(0, 1)
        a.movs_imm8(0, 0)
        a.bx(14)
    else:
        assert len(spec.og_active_vals) == 2
        a.cmp_imm8(0, spec.og_active_vals[0])
        a.it(ARM_NE, 0x8)  # it ne
        a.cmp_imm8(0, spec.og_active_vals[1])
        a.it(ARM_EQ, 0xC)  # ite eq
        a.movs_imm8(0, 1)
        a.movs_imm8(0, 0)
        a.bx(14)
    a.label("chk_no")
    a.movs_imm8(0, 0)
    a.bx(14)

    # g0: size3
    a.label("g0")
    a.ldr_w_imm12(0, spec.cp_g0_base_reg, spec.cp_g0_fps_off)
    a.cmp_imm8(0, 1)
    a.b_cond(ARM_LS, "g0_169")
    a.cmp_imm8(0, 5)
    a.b_cond(ARM_HS, "g0_169")
    a.ldr_imm5(0, spec.cp_g0_base_reg, 0)
    a.push(1 << 14)
    a.bl("chk_og")
    a.pop_lr()
    a.b_uncond("g0_set")
    a.label("g0_169")
    a.movs_imm8(0, 0)
    a.label("g0_set")
    a.cmp_imm8(0, 0)
    a.movw(0, CP_SZ_16X9 & 0xFFFF)
    a.it(ARM_NE, 0x4)  # ite ne (bit0 of NE is 1, so mask=0x4 encodes T,E!)
    a.movt(0, CP_SZ_3X2 >> 16)
    a.movt(0, CP_SZ_16X9 >> 16)
    a.b_w(spec.cp_g0_cont)

    # g1: lcdfill
    a.label("g1")
    a.cmp_imm8(2, 1)
    a.b_cond(ARM_NE, "g1_tbl")
    a.movw(0, imager_mode_va & 0xFFFF)
    a.movt(0, imager_mode_va >> 16)
    a.ldrh_imm5(0, 0, 0)
    a.push(1 << 14)
    a.bl("chk_og")
    a.pop_lr()
    a.cbz(0, "g1_ret3")
    a.movs_imm8(0, 0)
    a.bx(14)
    a.label("g1_ret3")
    a.movs_imm8(0, 3)
    a.bx(14)
    a.label("g1_tbl")
    a.movw(0, spec.cp_g1_table & 0xFFFF)
    a.movt(0, spec.cp_g1_table >> 16)
    a.ldr_w_reg_lsl(0, 0, 2, 2)
    a.bx(14)

    # g2: 25p30p
    r_hi, r_lo = spec.cp_g2_og_regs
    a.label("g2")
    a.movw(r_hi, spec.og_cell_a & 0xFFFF)
    a.movt(r_hi, cell_hi)
    a.ldrh_imm5(r_lo, r_hi, 0)
    if spec.og_active_vals == [0]:
        a.cbz(r_lo, "g2_og")
        a.ldrh_imm5(r_lo, r_hi, cell_delta)
        a.cbz(r_lo, "g2_stk", nz=True)
    else:
        emit_active_cmp(a, r_lo, spec.og_active_vals, "g2_og")
        a.ldrh_imm5(r_lo, r_hi, cell_delta)
        a.cmp_imm8(r_lo, spec.og_active_vals[0])
        a.it(ARM_NE, 0x8)
        a.cmp_imm8(r_lo, spec.og_active_vals[1])
        a.b_cond(ARM_NE, "g2_stk")
    a.label("g2_og")
    a.movw(r_hi, CP_OG_PICK)
    a.mov_reg(r_lo, r_hi)
    a.b_w(spec.cp_g2_cont_og)
    a.label("g2_stk")
    if spec.cp_g2_stock_kind == "cmp_r8_2":
        a.cmp_w_imm(8, 2)
    elif spec.cp_g2_stock_kind == "mov_r1_880":
        a.mov_w_imm(1, 0x880)
    else:
        raise ValueError(spec.cp_g2_stock_kind)
    a.b_w(spec.cp_g2_cont_stock)

    # g3: 50p60p
    r_hi, r_lo = spec.cp_g3_og_regs
    a.label("g3")
    a.movw(r_hi, spec.og_cell_a & 0xFFFF)
    a.movt(r_hi, cell_hi)
    a.ldrh_imm5(r_lo, r_hi, 0)
    if spec.og_active_vals == [0]:
        a.cbz(r_lo, "g3_og")
        a.ldrh_imm5(r_lo, r_hi, cell_delta)
        a.cbz(r_lo, "g3_stk", nz=True)
    else:
        emit_active_cmp(a, r_lo, spec.og_active_vals, "g3_og")
        a.ldrh_imm5(r_lo, r_hi, cell_delta)
        a.cmp_imm8(r_lo, spec.og_active_vals[0])
        a.it(ARM_NE, 0x8)
        a.cmp_imm8(r_lo, spec.og_active_vals[1])
        a.b_cond(ARM_NE, "g3_stk")
    a.label("g3_og")
    a.movw(r_hi, CP_OG_PICK)
    a.mov_reg(r_lo, r_hi)
    a.b_w(spec.cp_g3_cont_og)
    a.label("g3_stk")
    if spec.cp_g3_stock_kind == "cmp_r8_2":
        a.cmp_w_imm(8, 2)
    elif spec.cp_g3_stock_kind == "mov_r5_820":
        a.mov_w_imm(5, 0x820)
    else:
        raise ValueError(spec.cp_g3_stock_kind)
    a.b_w(spec.cp_g3_cont_stock)

    blob, labels = a.build()
    assert len(blob) <= spec.cp_cave_max, f"{spec.model} CP stub {len(blob)} B > {spec.cp_cave_max} B"
    return blob, labels


def build_mpr_stub(spec: TargetSpec) -> tuple[bytes, dict[str, int]]:
    a = A64Asm(spec.mpr_cave_va)
    cap = spec.mpr_fps_cap

    # g2: comb1
    a.label("g2")
    a.ldrh(9, 27, 4)
    a.ldrh(0, 27, 6)
    a.cmp_w_imm(9, 0xF00)
    a.b_cond(ARM_NE, "g2_out")
    a.cmp_w_imm(0, 0x870)
    a.b_cond(ARM_EQ, "g2_chk")
    a.cmp_w_imm(0, 0xA00)
    a.b_cond(ARM_NE, "g2_out")
    a.label("g2_chk")
    a.ldr_w(9, 20, 0x770)
    a.cmp_w_imm(9, 2)
    a.b_cond(ARM_HI, "g2_169")
    a.ldrh(9, 19, 0x86)
    a.cmp_w_imm(9, cap)
    a.b_cond(ARM_HI, "g2_169")
    a.mov_w_imm(0, 0xA00)
    a.b("g2_out")
    a.label("g2_169")
    a.mov_w_imm(0, 0x870)
    a.label("g2_out")
    a.b(spec.mpr_g2_hook + 4)

    # g3: comb2
    a.label("g3")
    a.ldrh(9, 27, 4)
    a.ldrh(0, 27, 6)
    a.cmp_w_imm(9, 0xF00)
    a.b_cond(ARM_NE, "g3_out")
    a.cmp_w_imm(0, 0x870)
    a.b_cond(ARM_EQ, "g3_chk")
    a.cmp_w_imm(0, 0xA00)
    a.b_cond(ARM_NE, "g3_out")
    a.label("g3_chk")
    a.ldr_w(9, 20, 0x78C)
    a.cmp_w_imm(9, 2)
    a.b_cond(ARM_HI, "g3_169")
    a.ldrh(9, 19, 0x86)
    a.cmp_w_imm(9, cap)
    a.b_cond(ARM_HI, "g3_169")
    a.mov_w_imm(0, 0xA00)
    a.b("g3_out")
    a.label("g3_169")
    a.mov_w_imm(0, 0x870)
    a.label("g3_out")
    a.b(spec.mpr_g3_hook + 4)

    # g4: clipinfo
    a.label("g4")
    if spec.mpr_g4_kind == "x26_d4":
        a.ldrh(0, 26, 6)
        a.cmp_w_imm(1, 0xF00)
        a.b_cond(ARM_NE, "g4_out")
        a.cmp_w_imm(0, 0x870)
        a.b_cond(ARM_EQ, "g4_chk")
        a.cmp_w_imm(0, 0xA00)
        a.b_cond(ARM_NE, "g4_out")
        a.label("g4_chk")
        a.ldr_w(9, 22, 0x1D4)
        a.cmp_w_imm(9, 2)
        a.b_cond(ARM_HI, "g4_169")
        a.mov_w_imm(0, 0xA00)
        a.b("g4_out")
        a.label("g4_169")
        a.mov_w_imm(0, 0x870)
        a.label("g4_out")
        a.b(spec.mpr_g4_hook + 4)
    elif spec.mpr_g4_kind == "x0_d8":
        a.ldrh(1, 0, 6)
        a.ldrh(0, 0, 4)
        a.cmp_w_imm(0, 0xF00)
        a.b_cond(ARM_NE, "g4_out")
        a.cmp_w_imm(1, 0x870)
        a.b_cond(ARM_EQ, "g4_chk")
        a.cmp_w_imm(1, 0xA00)
        a.b_cond(ARM_NE, "g4_out")
        a.label("g4_chk")
        a.ldr_w(9, 22, 0x1D8)
        a.cmp_w_imm(9, 2)
        a.b_cond(ARM_HI, "g4_169")
        a.mov_w_imm(1, 0xA00)
        a.b("g4_out")
        a.label("g4_169")
        a.mov_w_imm(1, 0x870)
        a.label("g4_out")
        a.b(spec.mpr_g4_hook + 8)
    else:
        raise ValueError(spec.mpr_g4_kind)

    # g1: sqnorm
    a.label("g1")
    a.ldr_w(9, spec.mpr_g1_reg, 0x134)
    a.ldrh(2, spec.mpr_g1_reg, 0x138)
    a.cmp_w_imm(9, 1)
    a.csel_w(2, 2, 31, ARM_EQ)
    a.b(spec.mpr_g1_hook + 4)

    # g5: l2mp4
    wr, hr = spec.mpr_g5_w_reg, spec.mpr_g5_h_reg
    a.label("g5")
    a.cmp_w_imm(wr, 0xF00)
    a.b_cond(ARM_NE, "g5_out")
    a.cmp_w_imm(hr, 0x870)
    a.b_cond(ARM_EQ, "g5_chk")
    a.cmp_w_imm(hr, 0xA00)
    a.b_cond(ARM_NE, "g5_out")
    a.label("g5_chk")
    a.ldr_w(9, 1, 0x18)
    a.cmp_w_imm(9, 2)
    a.b_cond(ARM_HI, "g5_169")
    a.ldr_w(9, 1, 0x28)
    a.cmp_w_imm(9, cap)
    a.b_cond(ARM_HI, "g5_169")
    a.mov_w_imm(hr, 0xA00)
    a.b("g5_out")
    a.label("g5_169")
    a.mov_w_imm(hr, 0x870)
    a.label("g5_out")
    a.strh(hr, 0, 0x40)
    a.b(spec.mpr_g5_hook + 4)

    # g6: nrtxml
    a.label("g6")
    a.ldrh(0, 20, 0x5E)
    a.mov_w_imm(9, 1)
    a.cmp_w_imm(0, 0x870)
    a.b_cond(ARM_NE, "g6_out")
    a.ldrh(8, 20, 0x5C)
    a.cmp_w_imm(8, 0xF00)
    a.b_cond(ARM_NE, "g6_out")
    a.ldr_w(10, 20, 0x58)
    a.cbz_w(10, "g6_out")
    a.mov_w_imm(11, cap)
    a.ldr_w(8, 20, 0x54)
    a.umull(10, 10, 11)
    a.cmp_x_reg(8, 10)
    a.b_cond(ARM_HI, "g6_out")
    a.ldr_w(10, 20, 0x50)
    a.cbz_w(10, "g6_32")
    a.ldr_w(8, 20, 0x4C)
    a.umull(10, 10, 11)
    a.cmp_x_reg(8, 10)
    a.b_cond(ARM_HI, "g6_out")
    a.label("g6_32")
    a.mov_w_imm(0, 0xA00)
    a.mov_w_imm(9, 0)
    a.label("g6_out")
    a.strb(31, 29, 0x80)
    a.str_w(0, 29, 0x74)
    a.strb(31, 29, 0xA8)
    a.strb(9, 29, 0x78)
    a.b(spec.mpr_g6_cont)

    blob, labels = a.build()
    assert len(blob) <= MPR_CAVE_MAX, f"{spec.model} MPR stub {len(blob)} B > {MPR_CAVE_MAX} B"
    return blob, labels


def check_rela_dyn_overlaps(mpr: bytes, lo: int, hi: int) -> list[dict]:
    e_shoff = struct.unpack_from("<Q", mpr, 0x28)[0]
    e_shentsize, e_shnum, e_shstrndx = struct.unpack_from("<HHH", mpr, 0x3A)
    shs = [struct.unpack_from("<IIQQQQIIQQ", mpr, e_shoff + i * e_shentsize) for i in range(e_shnum)]
    str_off = shs[e_shstrndx][4]
    overlaps = []
    for sh in shs:
        end = mpr.find(b"\x00", str_off + sh[0])
        nm = mpr[str_off + sh[0]:end].decode()
        if nm == ".rela.dyn":
            ro, rsz = sh[4], sh[5]
            for off in range(ro, ro + rsz, 24):
                r_off, r_info, r_add = struct.unpack_from("<QQq", mpr, off)
                if lo <= r_off < hi:
                    overlaps.append({"r_offset": hex(r_off), "r_info": hex(r_info), "r_addend": hex(r_add)})
    return overlaps


def verify_capstone(spec: TargetSpec, cp_stub: bytes, mpr_stub: bytes) -> tuple[int, int]:
    from capstone import Cs, CS_ARCH_ARM, CS_MODE_THUMB, CS_ARCH_ARM64, CS_MODE_ARM

    md_t = Cs(CS_ARCH_ARM, CS_MODE_THUMB)
    t_ins = list(md_t.disasm(cp_stub, spec.cp_cave_va))
    t_len = sum(len(x.bytes) for x in t_ins)
    assert t_len == len(cp_stub), f"{spec.model} Thumb-2 decode mismatch: {t_len}/{len(cp_stub)}"

    md_64 = Cs(CS_ARCH_ARM64, CS_MODE_ARM)
    a_ins = list(md_64.disasm(mpr_stub, spec.mpr_cave_va))
    a_len = sum(len(x.bytes) for x in a_ins)
    assert a_len == len(mpr_stub), f"{spec.model} AArch64 decode mismatch: {a_len}/{len(mpr_stub)}"
    return len(t_ins), len(a_ins)


def run_unicorn_cp(spec: TargetSpec, cp_patched: bytes) -> list[dict]:
    from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB
    from unicorn.arm_const import (
        UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R5, UC_ARM_REG_R6,
        UC_ARM_REG_R8, UC_ARM_REG_LR, UC_ARM_REG_SP, UC_ARM_REG_PC,
    )

    REG_MAP = {1: UC_ARM_REG_R1, 5: UC_ARM_REG_R5, 6: UC_ARM_REG_R6}
    STOP = 0x02000000
    STACK_TOP = 0x01F80000
    BASE_REG_ADDR = 0x01F70000
    imager_mode_va = spec.cp_imager_base + 0x530
    cell_page = spec.og_cell_a & ~0xFFF
    imager_page = imager_mode_va & ~0xFFF

    def setup():
        uc = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
        pages = set()
        for addr in (
            spec.cp_g0_hook, spec.cp_g0_cont,
            spec.cp_g1_hook, spec.cp_g1_table,
            spec.cp_g2_hook, spec.cp_g2_cont_og, spec.cp_g2_cont_stock,
            spec.cp_g3_hook, spec.cp_g3_cont_og, spec.cp_g3_cont_stock,
            spec.cp_cave_va, spec.cp_cave_va + spec.cp_cave_max,
        ):
            pages.add(addr & ~0xFFF)
        for p in sorted(pages):
            uc.mem_map(p, 0x1000)
            lo = max(p, CP_VA_BASE)
            hi = min(p + 0x1000, CP_VA_BASE + len(cp_patched))
            if lo < hi:
                uc.mem_write(lo, cp_patched[lo - CP_VA_BASE:hi - CP_VA_BASE])
        for p in sorted({cell_page, (spec.og_cell_b & ~0xFFF), imager_page}):
            if p not in pages:
                uc.mem_map(p, 0x1000)
                pages.add(p)
        uc.mem_map(0x01F60000, 0x40000)
        uc.mem_map(STOP, 0x1000)
        uc.mem_write(STOP, b"\x00\xbf\x00\xbf")
        uc.mem_write(spec.og_cell_a, struct.pack("<H", spec.og_stock_val))
        uc.mem_write(spec.og_cell_b, struct.pack("<H", spec.og_stock_val))
        uc.reg_write(UC_ARM_REG_SP, STACK_TOP)
        uc.reg_write(UC_ARM_REG_LR, STOP | 1)
        return uc

    results = []

    def check(name, cond, detail=""):
        assert cond, f"{spec.model} CP test FAIL: {name} ({detail})"
        results.append({"name": name, "pass": True, "detail": detail})

    act0 = spec.og_active_vals[0]
    act_last = spec.og_active_vals[-1]
    stk = spec.og_stock_val
    other_mode = 0x820 if 0x820 not in (spec.og_mode_a, spec.og_mode_b) else 0x890

    # g0 tests (7 cases + extra active variant when 2 active vals exist)
    g0_cases = [
        ("g0_24p_oga_stock169",    0, spec.og_mode_a, act0, stk, CP_SZ_16X9),
        ("g0_25p_oga_stock169",    1, spec.og_mode_a, act0, stk, CP_SZ_16X9),
        ("g0_30p_oga_3x2",         2, spec.og_mode_a, act0, stk, CP_SZ_3X2),
        ("g0_60p_ogb_3x2",         4, spec.og_mode_b, stk, act0, CP_SZ_3X2),
        ("g0_50p_stock_169",       3, spec.og_mode_a, stk, stk, CP_SZ_16X9),
        ("g0_60p_other_mode_169",  4, other_mode, act0, act0, CP_SZ_16X9),
        ("g0_100p_oga_169",        5, spec.og_mode_a, act0, act0, CP_SZ_16X9),
    ]
    if len(spec.og_active_vals) > 1:
        g0_cases.append(("g0_30p_oga_alt_3x2", 2, spec.og_mode_a, act_last, stk, CP_SZ_3X2))

    for name, fps, mode, ca, cb, want in g0_cases:
        uc = setup()
        uc.mem_write(BASE_REG_ADDR, struct.pack("<I", mode))
        uc.mem_write(BASE_REG_ADDR + spec.cp_g0_fps_off, struct.pack("<I", fps))
        uc.mem_write(spec.og_cell_a, struct.pack("<H", ca))
        uc.mem_write(spec.og_cell_b, struct.pack("<H", cb))
        uc.reg_write(REG_MAP[spec.cp_g0_base_reg], BASE_REG_ADDR)
        uc.reg_write(UC_ARM_REG_LR, 0xDEADBEED)
        uc.emu_start(spec.cp_g0_hook | 1, spec.cp_g0_cont, timeout=2_000_000, count=200)
        got = uc.reg_read(UC_ARM_REG_R0)
        got_lr = uc.reg_read(UC_ARM_REG_LR)
        got_sp = uc.reg_read(UC_ARM_REG_SP)
        check(name, got == want and got_lr == 0xDEADBEED and got_sp == STACK_TOP,
              f"r0=0x{got:08x} lr=0x{got_lr:08x} sp=0x{got_sp:08x}")

    # g1 tests (5 cases + alt active variant if any)
    tbl0 = struct.unpack_from("<I", cp_patched, spec.cp_g1_table - CP_VA_BASE)[0]
    g1_cases = [
        ("g1_r2eq1_oga_ret0",   1, spec.og_mode_a, act0, stk, 0),
        ("g1_r2eq1_ogb_ret0",   1, spec.og_mode_b, stk, act0, 0),
        ("g1_r2eq1_stock_ret3", 1, spec.og_mode_a, stk, stk, 3),
        ("g1_r2eq1_other_ret3", 1, other_mode, act0, act0, 3),
        ("g1_r2eq0_table",      0, spec.og_mode_a, act0, act0, tbl0),
    ]
    if len(spec.og_active_vals) > 1:
        g1_cases.append(("g1_r2eq1_ogb_alt_ret0", 1, spec.og_mode_b, stk, act_last, 0))

    for name, r2, im_mode, ca, cb, want in g1_cases:
        uc = setup()
        uc.mem_write(imager_mode_va, struct.pack("<H", im_mode))
        uc.mem_write(spec.og_cell_a, struct.pack("<H", ca))
        uc.mem_write(spec.og_cell_b, struct.pack("<H", cb))
        uc.reg_write(UC_ARM_REG_R2, r2)
        uc.emu_start(spec.cp_g1_hook | 1, STOP, timeout=2_000_000, count=200)
        got = uc.reg_read(UC_ARM_REG_R0)
        got_sp = uc.reg_read(UC_ARM_REG_SP)
        check(name, got == want and got_sp == STACK_TOP, f"r0={got} sp=0x{got_sp:08x}")

    # g2 tests (3 cases)
    r_hi, r_lo = spec.cp_g2_og_regs
    for name, ca, cb, r8, want_pc, og_path in (
        ("g2_oga_pick824", act0, stk, 1, spec.cp_g2_cont_og, True),
        ("g2_ogb_pick824", stk, act_last, 2, spec.cp_g2_cont_og, True),
        ("g2_stock_cont",  stk, stk, 2, spec.cp_g2_cont_stock, False),
    ):
        uc = setup()
        uc.mem_write(spec.og_cell_a, struct.pack("<H", ca))
        uc.mem_write(spec.og_cell_b, struct.pack("<H", cb))
        uc.reg_write(UC_ARM_REG_R8, r8)
        uc.emu_start(spec.cp_g2_hook | 1, want_pc, timeout=2_000_000, count=200)
        pc = uc.reg_read(UC_ARM_REG_PC) & ~1
        if og_path:
            ok = pc == want_pc and uc.reg_read(REG_MAP[r_hi]) == CP_OG_PICK and uc.reg_read(REG_MAP[r_lo]) == CP_OG_PICK
        else:
            if spec.cp_g2_stock_kind == "cmp_r8_2":
                ok = pc == want_pc and uc.reg_read(UC_ARM_REG_R8) == r8
            else:
                ok = pc == want_pc and uc.reg_read(UC_ARM_REG_R1) == 0x880
        check(name, ok, f"pc=0x{pc:06x}")

    # g3 tests (3 cases)
    r_hi, r_lo = spec.cp_g3_og_regs
    for name, ca, cb, r8, want_pc, og_path in (
        ("g3_oga_pick824", act0, stk, 1, spec.cp_g3_cont_og, True),
        ("g3_ogb_pick824", stk, act_last, 2, spec.cp_g3_cont_og, True),
        ("g3_stock_cont",  stk, stk, 2, spec.cp_g3_cont_stock, False),
    ):
        uc = setup()
        uc.mem_write(spec.og_cell_a, struct.pack("<H", ca))
        uc.mem_write(spec.og_cell_b, struct.pack("<H", cb))
        uc.reg_write(UC_ARM_REG_R8, r8)
        uc.emu_start(spec.cp_g3_hook | 1, want_pc, timeout=2_000_000, count=200)
        pc = uc.reg_read(UC_ARM_REG_PC) & ~1
        if og_path:
            ok = pc == want_pc and uc.reg_read(REG_MAP[r_hi]) == CP_OG_PICK and uc.reg_read(REG_MAP[r_lo]) == CP_OG_PICK
        else:
            if spec.cp_g3_stock_kind == "cmp_r8_2":
                ok = pc == want_pc and uc.reg_read(UC_ARM_REG_R8) == r8
            else:
                ok = pc == want_pc and uc.reg_read(UC_ARM_REG_R5) == 0x820
        check(name, ok, f"pc=0x{pc:06x}")

    return results


def run_unicorn_mpr(spec: TargetSpec, mpr_patched: bytes) -> list[dict]:
    from unicorn import Uc, UC_ARCH_ARM64, UC_MODE_ARM
    from unicorn.arm64_const import (
        UC_ARM64_REG_X0, UC_ARM64_REG_X1, UC_ARM64_REG_X2, UC_ARM64_REG_X6,
        UC_ARM64_REG_X7, UC_ARM64_REG_X19, UC_ARM64_REG_X20, UC_ARM64_REG_X21,
        UC_ARM64_REG_X22, UC_ARM64_REG_X26, UC_ARM64_REG_X27, UC_ARM64_REG_X29,
        UC_ARM64_REG_SP,
    )

    R_MAP = {6: UC_ARM64_REG_X6, 7: UC_ARM64_REG_X7, 21: UC_ARM64_REG_X21, 22: UC_ARM64_REG_X22}
    SCRATCH = 0x00800000
    map_sz = (len(mpr_patched) + 0xFFF) & ~0xFFF

    def setup():
        uc = Uc(UC_ARCH_ARM64, UC_MODE_ARM)
        uc.mem_map(0x0, map_sz)
        uc.mem_write(0x0, mpr_patched)
        uc.mem_map(SCRATCH, 0x10000)
        uc.reg_write(UC_ARM64_REG_SP, SCRATCH + 0x8000)
        uc.reg_write(UC_ARM64_REG_X29, SCRATCH + 0x4000)
        return uc

    results = []

    def check(name, cond, detail=""):
        assert cond, f"{spec.model} MPR test FAIL: {name} ({detail})"
        results.append({"name": name, "pass": True, "detail": detail})

    # g0: bhs_patch encoding
    b0 = struct.unpack_from("<I", mpr_patched, spec.mpr_g0_hook)[0]
    check("g0_bhs_encoding", b0 == 0x54000422, f"insn=0x{b0:08x}")

    # g1: sqnorm
    for name, sq, cap, want in (("g1_sq1_keep", 1, 60, 60), ("g1_sq0_zero", 0, 60, 0)):
        uc = setup()
        base = SCRATCH + 0x1000
        uc.mem_write(base + 0x134, struct.pack("<I", sq))
        uc.mem_write(base + 0x138, struct.pack("<H", cap))
        uc.reg_write(R_MAP[spec.mpr_g1_reg], base)
        uc.emu_start(spec.mpr_g1_hook, spec.mpr_g1_hook + 4, count=50)
        got = uc.reg_read(UC_ARM64_REG_X2) & 0xFFFFFFFF
        check(name, got == want, f"w2={got}")

    # g2: comb1
    for name, w, h, fenum, cap, want in (
        ("g2_24p_keep_3x2",  0xF00, 0x870, 0, 24, 0xA00),
        ("g2_25p_keep_3x2",  0xF00, 0x870, 2, 25, 0xA00),
        ("g2_30p_fb_16x9",   0xF00, 0xA00, 3, 25, 0x870),
        ("g2_sq60_fb_16x9",  0xF00, 0xA00, 1, 60, 0x870),
        ("g2_1080p_untouch", 0x780, 0x438, 0, 24, 0x438),
    ):
        uc = setup()
        x27, x20, x19 = SCRATCH + 0x1000, SCRATCH + 0x2000, SCRATCH + 0x3000
        uc.mem_write(x27 + 4, struct.pack("<HH", w, h))
        uc.mem_write(x20 + 0x770, struct.pack("<I", fenum))
        uc.mem_write(x19 + 0x86, struct.pack("<H", cap))
        uc.reg_write(UC_ARM64_REG_X27, x27)
        uc.reg_write(UC_ARM64_REG_X20, x20)
        uc.reg_write(UC_ARM64_REG_X19, x19)
        uc.emu_start(spec.mpr_g2_hook, spec.mpr_g2_hook + 4, count=50)
        got = uc.reg_read(UC_ARM64_REG_X0) & 0xFFFF
        check(name, got == want, f"w0=0x{got:x}")

    # g3: comb2
    for name, fenum, cap, want in (("g3_25p_3x2", 2, 25, 0xA00), ("g3_60p_16x9", 6, 60, 0x870)):
        uc = setup()
        x27, x20, x19 = SCRATCH + 0x1000, SCRATCH + 0x2000, SCRATCH + 0x3000
        uc.mem_write(x27 + 4, struct.pack("<HH", 0xF00, 0x870))
        uc.mem_write(x20 + 0x78C, struct.pack("<I", fenum))
        uc.mem_write(x19 + 0x86, struct.pack("<H", cap))
        uc.reg_write(UC_ARM64_REG_X27, x27)
        uc.reg_write(UC_ARM64_REG_X20, x20)
        uc.reg_write(UC_ARM64_REG_X19, x19)
        uc.emu_start(spec.mpr_g3_hook, spec.mpr_g3_hook + 4, count=50)
        got = uc.reg_read(UC_ARM64_REG_X0) & 0xFFFF
        check(name, got == want, f"w0=0x{got:x}")

    # g4: clipinfo
    for name, fenum, want in (("g4_24p_3x2", 1, 0xA00), ("g4_50p_16x9", 4, 0x870)):
        uc = setup()
        if spec.mpr_g4_kind == "x26_d4":
            x26, x22 = SCRATCH + 0x1000, SCRATCH + 0x2000
            uc.mem_write(x26 + 6, struct.pack("<H", 0x870))
            uc.mem_write(x22 + 0x1D4, struct.pack("<I", fenum))
            uc.reg_write(UC_ARM64_REG_X26, x26)
            uc.reg_write(UC_ARM64_REG_X22, x22)
            uc.reg_write(UC_ARM64_REG_X1, 0xF00)
            uc.emu_start(spec.mpr_g4_hook, spec.mpr_g4_hook + 4, count=50)
            got = uc.reg_read(UC_ARM64_REG_X0) & 0xFFFF
        else:
            x0, x22 = SCRATCH + 0x1000, SCRATCH + 0x2000
            uc.mem_write(x0 + 4, struct.pack("<HH", 0xF00, 0x870))
            uc.mem_write(x22 + 0x1D8, struct.pack("<I", fenum))
            uc.reg_write(UC_ARM64_REG_X0, x0)
            uc.reg_write(UC_ARM64_REG_X22, x22)
            uc.emu_start(spec.mpr_g4_hook, spec.mpr_g4_hook + 8, count=50)
            got = uc.reg_read(UC_ARM64_REG_X1) & 0xFFFF
        check(name, got == want, f"h=0x{got:x}")

    # g5: l2mp4
    for name, fenum, cap, want in (("g5_25p_3x2", 2, 25, 0xA00), ("g5_30p_16x9", 3, 25, 0x870)):
        uc = setup()
        x0, x1 = SCRATCH + 0x1000, SCRATCH + 0x2000
        uc.mem_write(x1 + 0x18, struct.pack("<I", fenum))
        uc.mem_write(x1 + 0x28, struct.pack("<I", cap))
        uc.reg_write(UC_ARM64_REG_X0, x0)
        uc.reg_write(UC_ARM64_REG_X1, x1)
        uc.reg_write(R_MAP[spec.mpr_g5_w_reg], 0xF00)
        uc.reg_write(R_MAP[spec.mpr_g5_h_reg], 0x870)
        uc.emu_start(spec.mpr_g5_hook, spec.mpr_g5_hook + 4, count=50)
        got = struct.unpack("<H", uc.mem_read(x0 + 0x40, 2))[0]
        check(name, got == want, f"[x0+0x40]=0x{got:x}")

    # g6: nrtxml
    for name, rnum, rden, cnum, cden, want_h, want_flag in (
        ("g6_24p_3x2_flag0",   24000, 1001, 24000, 1001, 0xA00, 0),
        ("g6_30p_16x9_flag1",  30000, 1001, 0, 0,        0x870, 1),
        ("g6_sq60_16x9_flag1", 24000, 1001, 60000, 1001, 0x870, 1),
    ):
        uc = setup()
        x20 = SCRATCH + 0x1000
        x29 = SCRATCH + 0x4000
        uc.mem_write(x20 + 0x5C, struct.pack("<HH", 0xF00, 0x870))
        uc.mem_write(x20 + 0x54, struct.pack("<II", rnum, rden))
        uc.mem_write(x20 + 0x4C, struct.pack("<II", cnum, cden))
        uc.reg_write(UC_ARM64_REG_X20, x20)
        uc.reg_write(UC_ARM64_REG_X29, x29)
        uc.emu_start(spec.mpr_g6_hook, spec.mpr_g6_cont, count=60)
        got_h = struct.unpack("<I", uc.mem_read(x29 + 0x74, 4))[0]
        got_f = uc.mem_read(x29 + 0x78, 1)[0]
        check(name, got_h == want_h and got_f == want_flag, f"h=0x{got_h:x} flag={got_f}")

    return results


def apply_ops(buf: bytes, ops: list[dict], base_va: int) -> bytes:
    ba = bytearray(buf)
    for op in ops:
        off = int(op["addr"], 16) - base_va
        if op["op"] == "guard":
            want = bytes.fromhex(op["bytes"])
            assert ba[off:off + len(want)] == want, f"guard mismatch @ {op['addr']}"
        elif op["op"] == "write":
            old = bytes.fromhex(op["old"])
            new = bytes.fromhex(op["new"])
            assert len(old) == len(new)
            assert ba[off:off + len(old)] == old, f"old mismatch @ {op['addr']}"
            ba[off:off + len(new)] = new
    return bytes(ba)


def putback_ops(buf: bytes, ops: list[dict], base_va: int) -> bytes:
    ba = bytearray(buf)
    for op in reversed(ops):
        if op["op"] != "write":
            continue
        off = int(op["addr"], 16) - base_va
        old = bytes.fromhex(op["old"])
        new = bytes.fromhex(op["new"])
        assert ba[off:off + len(new)] == new, f"putback mismatch @ {op['addr']}"
        ba[off:off + len(old)] = old
    return bytes(ba)


def check_prc_overlaps(pr_c_dir: Path, spec: TargetSpec, target_obj: dict) -> tuple[list[dict], list[dict]]:
    our_ranges = []
    for mod in target_obj["modules"]:
        for op in mod["ops"]:
            if op["op"] == "write":
                lo = int(op["addr"], 16)
                hi = lo + len(op["new"]) // 2
                our_ranges.append((op["space"], op.get("file", ""), lo, hi, mod["name"]))
    declared_ov = []
    undeclared_ov = []
    fname = f"{spec.model}_{spec.firmware}.json"
    for p in sorted(pr_c_dir.glob(f"extensions/*/targets/{fname}")):
        ext = p.parents[1].name
        if ext == "maximapple.hfr-fallback":
            continue
        d = json.loads(p.read_text())
        for mod in d.get("modules", []):
            for op in mod.get("ops", []):
                if op["op"] not in ("write", "guard"):
                    continue
                sp = op["space"]
                fl = op.get("file", "")
                lo = int(op["addr"], 16)
                hi = lo + len(op["new"] if op["op"] == "write" else op["bytes"]) // 2
                for osp, ofl, olo, ohi, _ in our_ranges:
                    if sp == osp and fl == ofl and lo < ohi and olo < hi:
                        rec = {
                            "ext": ext, "module": mod["name"], "kind": op["op"],
                            "space": sp, "file": fl,
                            "range": f"0x{max(lo, olo):x}..0x{min(hi, ohi):x}",
                            "bytes": min(hi, ohi) - max(lo, olo),
                        }
                        if ext in spec.declared_conflicts:
                            declared_ov.append(rec)
                        else:
                            undeclared_ov.append(rec)
    return declared_ov, undeclared_ov


def align64_win(lo: int, hi: int) -> dict:
    wlo = lo & ~0x3F
    whi = (hi + 0x3F) & ~0x3F
    return {"lo": hex(wlo), "hi": hex(whi), "size": whi - wlo}


def build_target(spec: TargetSpec, fw_root: Path, out_dir: Path, pr_c_dir: Path | None) -> dict:
    ver = (fw_root / spec.fw_ver_rel).read_text().strip()
    assert ver == spec.version_txt, f"{spec.model} version.txt mismatch: {ver} != {spec.version_txt}"
    cp = (fw_root / spec.fw_cp_rel).read_bytes()
    mpr = (fw_root / spec.fw_mpr_rel).read_bytes()
    cp_sha = hashlib.sha256(cp).hexdigest()
    mpr_sha = hashlib.sha256(mpr).hexdigest()

    # Check stock ogsq cells match expectations
    got_a = struct.unpack_from("<H", cp, spec.og_cell_a - CP_VA_BASE)[0]
    got_b = struct.unpack_from("<H", cp, spec.og_cell_b - CP_VA_BASE)[0]
    assert got_a == spec.og_stock_val and got_b == spec.og_stock_val, (
        f"{spec.model} ogsq stock mismatch: 0x{got_a:x}/0x{got_b:x} != 0x{spec.og_stock_val:x}"
    )

    cp_stub, cp_labels = build_cp_stub(spec)
    mpr_stub, mpr_labels = build_mpr_stub(spec)
    t_cnt, a_cnt = verify_capstone(spec, cp_stub, mpr_stub)

    # Check CP cave is pure zero & 0 aligned word refs
    cp_off = spec.cp_cave_va - CP_VA_BASE
    assert cp[cp_off:cp_off + len(cp_stub)] == b"\x00" * len(cp_stub), f"{spec.model} CP cave not zero"
    refs = []
    for off in range(0, len(cp) - 4, 4):
        w = struct.unpack_from("<I", cp, off)[0]
        if spec.cp_cave_va <= w < spec.cp_cave_va + len(cp_stub):
            refs.append(hex(CP_VA_BASE + off))
    assert not refs, f"{spec.model} CP cave aligned refs: {refs[:5]}"

    # Check MPR .rela.dyn overlaps
    rela_ov = check_rela_dyn_overlaps(mpr, spec.mpr_cave_va, spec.mpr_cave_va + len(mpr_stub))
    assert not rela_ov, f"{spec.model} .rela.dyn overlaps: {rela_ov}"

    # Build CP ops
    cp_hooks = [
        ("g0", spec.cp_g0_hook, T2Asm.encode_bw_or_bl(spec.cp_g0_hook, cp_labels["g0"], False)),
        ("g1", spec.cp_g1_hook, T2Asm.encode_bw_or_bl(spec.cp_g1_hook, cp_labels["g1"], False)),
        ("g2", spec.cp_g2_hook, T2Asm.encode_bw_or_bl(spec.cp_g2_hook, cp_labels["g2"], False)),
        ("g3", spec.cp_g3_hook, T2Asm.encode_bw_or_bl(spec.cp_g3_hook, cp_labels["g3"], False)),
    ]
    cp_ops = [
        {"op": "guard", "space": "cp", "addr": hex(va),
         "bytes": cp[va - CP_VA_BASE:va - CP_VA_BASE + 16].hex()}
        for _, va, _ in cp_hooks
    ]
    cp_ops.append({"op": "write", "space": "cp", "addr": hex(spec.cp_cave_va),
                   "old": "00" * len(cp_stub), "new": cp_stub.hex()})
    for _, va, enc in cp_hooks:
        cp_ops.append({"op": "write", "space": "cp", "addr": hex(va),
                       "old": cp[va - CP_VA_BASE:va - CP_VA_BASE + 4].hex(), "new": enc.hex()})

    # Build MPR ops
    mpr_hooks = [
        ("g0", spec.mpr_g0_hook, struct.pack("<I", 0x54000422)),
        ("g1", spec.mpr_g1_hook, A64Asm.encode_b(spec.mpr_g1_hook, mpr_labels["g1"])),
        ("g2", spec.mpr_g2_hook, A64Asm.encode_b(spec.mpr_g2_hook, mpr_labels["g2"])),
        ("g3", spec.mpr_g3_hook, A64Asm.encode_b(spec.mpr_g3_hook, mpr_labels["g3"])),
        ("g4", spec.mpr_g4_hook, A64Asm.encode_b(spec.mpr_g4_hook, mpr_labels["g4"])),
        ("g5", spec.mpr_g5_hook, A64Asm.encode_b(spec.mpr_g5_hook, mpr_labels["g5"])),
        ("g6", spec.mpr_g6_hook, A64Asm.encode_b(spec.mpr_g6_hook, mpr_labels["g6"])),
    ]
    mpr_ops = [
        {"op": "guard", "space": "app", "file": "libmpr.so", "addr": hex(va),
         "bytes": mpr[va:va + 16].hex()}
        for _, va, _ in mpr_hooks
    ]
    mpr_ops.append({"op": "write", "space": "app", "file": "libmpr.so", "addr": hex(spec.mpr_cave_va),
                    "old": mpr[spec.mpr_cave_va:spec.mpr_cave_va + len(mpr_stub)].hex(), "new": mpr_stub.hex()})
    for _, va, enc in mpr_hooks:
        mpr_ops.append({"op": "write", "space": "app", "file": "libmpr.so", "addr": hex(va),
                        "old": mpr[va:va + 4].hex(), "new": enc.hex()})

    target_obj = {
        "$schema": "../../../schemas/alext-target.schema.json",
        "model": spec.model,
        "firmware": spec.firmware,
        "version_txt": spec.version_txt,
        "core_api_min": 4,
        "modules": [
            {"name": spec.cp_mod_name, "kind": "patchset", "ops": cp_ops},
            {"name": spec.mpr_mod_name, "kind": "patchset", "ops": mpr_ops},
        ],
    }

    # Apply -> Unicorn -> Putback round-trip
    cp_patched = apply_ops(cp, cp_ops, CP_VA_BASE)
    cp_restored = putback_ops(cp_patched, cp_ops, CP_VA_BASE)
    cp_pb_sha = hashlib.sha256(cp_restored).hexdigest()
    assert cp_pb_sha == cp_sha, f"{spec.model} CP putback SHA mismatch"

    mpr_patched = apply_ops(mpr, mpr_ops, 0)
    mpr_restored = putback_ops(mpr_patched, mpr_ops, 0)
    mpr_pb_sha = hashlib.sha256(mpr_restored).hexdigest()
    assert mpr_pb_sha == mpr_sha, f"{spec.model} MPR putback SHA mismatch"

    cp_tests = run_unicorn_cp(spec, cp_patched)
    mpr_tests = run_unicorn_mpr(spec, mpr_patched)

    declared_ov, undeclared_ov = ([], [])
    if pr_c_dir is not None:
        declared_ov, undeclared_ov = check_prc_overlaps(pr_c_dir, spec, target_obj)
        assert not undeclared_ov, f"{spec.model} undeclared overlaps: {undeclared_ov}"

    target_path = out_dir / "targets" / f"{spec.model}_{spec.firmware}.json"
    target_path.write_text(json.dumps(target_obj, indent=2) + "\n")

    bundle_spec = {
        "schema": "bundle-spec/1",
        "status": "OFFLINE-EMULATED ONLY",
        "model": spec.model,
        "firmware": spec.firmware,
        "version_txt": spec.version_txt,
        "repo": spec.repo_tag,
        "extension_id": "maximapple.hfr-fallback",
        "conflicts": spec.declared_conflicts,
        "steps": {
            "hfr-fallback": ["HF16", "HM16"],
            "hfr-fallback-putback": ["HM17", "HF17"],
        },
        "step_defs": {
            "HF16": {
                "lib": f"libJit_{spec.short_tag}_hfr_cp_apply.so",
                "level": spec.step_level_base,
                "space": "cp",
                "dt_needed_expected": 1,
                "direction": "apply",
                "design": f"{spec.cp_mod_name}_v1",
                "cave": {
                    "va": hex(spec.cp_cave_va),
                    "end": hex(spec.cp_cave_va + len(cp_stub)),
                    "size": len(cp_stub),
                    "max": spec.cp_cave_max,
                    "spare": spec.cp_cave_max - len(cp_stub),
                },
                "ops": cp_ops,
            },
            "HF17": {
                "lib": f"libJit_{spec.short_tag}_hfr_cp_putback.so",
                "level": spec.step_level_base + 1,
                "space": "cp",
                "dt_needed_expected": 1,
                "direction": "putback",
                "design": f"{spec.cp_mod_name}_v1",
                "ops": [
                    {"op": "write", "space": "cp", "addr": o["addr"], "old": o["new"], "new": o["old"]}
                    for o in reversed(cp_ops) if o["op"] == "write"
                ],
            },
            "HM16": {
                "lib": f"libJit_{spec.short_tag}_hfr_mpr_apply.so",
                "level": spec.step_level_base + 10,
                "space": "app",
                "file": "libmpr.so",
                "dt_needed_expected": 0,
                "direction": "apply",
                "design": f"{spec.mpr_mod_name}_v1",
                "cave": {
                    "va": hex(spec.mpr_cave_va),
                    "end": hex(spec.mpr_cave_va + len(mpr_stub)),
                    "size": len(mpr_stub),
                    "max": MPR_CAVE_MAX,
                    "spare": MPR_CAVE_MAX - len(mpr_stub),
                    "rela_dyn_overlaps": 0,
                },
                "ops": mpr_ops,
            },
            "HM17": {
                "lib": f"libJit_{spec.short_tag}_hfr_mpr_putback.so",
                "level": spec.step_level_base + 11,
                "space": "app",
                "file": "libmpr.so",
                "dt_needed_expected": 0,
                "direction": "putback",
                "design": f"{spec.mpr_mod_name}_v1",
                "ops": [
                    {"op": "write", "space": "app", "file": "libmpr.so", "addr": o["addr"],
                     "old": o["new"], "new": o["old"]}
                    for o in reversed(mpr_ops) if o["op"] == "write"
                ],
            },
        },
        "cp_windows_64b": sorted(
            [
                align64_win(spec.cp_g1_hook, spec.cp_g1_hook + 4),
                align64_win(spec.cp_g2_hook, spec.cp_g2_hook + 4),
                align64_win(spec.cp_g0_hook, spec.cp_g0_hook + 4),
                align64_win(spec.cp_g3_hook, spec.cp_g3_hook + 4),
                align64_win(spec.cp_cave_va, spec.cp_cave_va + len(cp_stub)),
            ],
            key=lambda w: int(w["lo"], 16),
        ),
        "reference_symbols": {
            "imager_base": hex(spec.cp_imager_base),
            "imager_drive_mode_va": hex(spec.cp_imager_base + 0x530),
            f"ogsq_cell_{hex(spec.og_mode_a)}": hex(spec.og_cell_a),
            f"ogsq_cell_{hex(spec.og_mode_b)}": hex(spec.og_cell_b),
            "ogsq_stock_value": hex(spec.og_stock_val),
            "ogsq_active_values": [hex(v) for v in spec.og_active_vals],
            "fps_cap_max": spec.mpr_fps_cap,
        },
    }
    (out_dir / f"{spec.short_tag}_bundle_spec.json").write_text(json.dumps(bundle_spec, indent=2) + "\n")

    return {
        "model": spec.model,
        "firmware": spec.firmware,
        "version_txt": spec.version_txt,
        "status": "STAGED (OFFLINE-EMULATED ONLY)",
        "target_file": f"targets/{spec.model}_{spec.firmware}.json",
        "bundle_spec_file": f"{spec.short_tag}_bundle_spec.json",
        "cp_cave": {
            "start": hex(spec.cp_cave_va),
            "end": hex(spec.cp_cave_va + len(cp_stub)),
            "bytes": len(cp_stub),
            "limit": spec.cp_cave_max,
            "spare": spec.cp_cave_max - len(cp_stub),
            "capstone_insns": t_cnt,
            "aligned_word_refs": 0,
            "labels": {k: hex(v) for k, v in cp_labels.items()},
        },
        "mpr_cave": {
            "start": hex(spec.mpr_cave_va),
            "end": hex(spec.mpr_cave_va + len(mpr_stub)),
            "bytes": len(mpr_stub),
            "limit": MPR_CAVE_MAX,
            "spare": MPR_CAVE_MAX - len(mpr_stub),
            "capstone_insns": a_cnt,
            "rela_dyn_overlaps": len(rela_ov),
            "labels": {k: hex(v) for k, v in mpr_labels.items()},
        },
        "hooks": {
            "cp": {
                "g0_size3": hex(spec.cp_g0_hook),
                "g0_cont": hex(spec.cp_g0_cont),
                "g0_base_reg": f"r{spec.cp_g0_base_reg}",
                "g0_fps_off": hex(spec.cp_g0_fps_off),
                "g1_lcdfill": hex(spec.cp_g1_hook),
                "g1_table": hex(spec.cp_g1_table),
                "g2_25p30p": hex(spec.cp_g2_hook),
                "g2_cont_og": hex(spec.cp_g2_cont_og),
                "g3_50p60p": hex(spec.cp_g3_hook),
                "g3_cont_og": hex(spec.cp_g3_cont_og),
            },
            "mpr": {
                "g0_bhs": hex(spec.mpr_g0_hook),
                "g1_sqnorm": hex(spec.mpr_g1_hook),
                "g1_reg": f"x{spec.mpr_g1_reg}",
                "g2_comb1": hex(spec.mpr_g2_hook),
                "g3_comb2": hex(spec.mpr_g3_hook),
                "g4_clipinfo": hex(spec.mpr_g4_hook),
                "g4_kind": spec.mpr_g4_kind,
                "g5_l2mp4": hex(spec.mpr_g5_hook),
                "g5_w_h": f"w{spec.mpr_g5_w_reg}/w{spec.mpr_g5_h_reg}",
                "g6_nrtxml": hex(spec.mpr_g6_hook),
                "g6_cont": hex(spec.mpr_g6_cont),
                "fps_cap": spec.mpr_fps_cap,
            },
        },
        "sha256": {
            "cpapp-b.bin_stock": cp_sha,
            "cpapp-b.bin_patched": hashlib.sha256(cp_patched).hexdigest(),
            "cpapp-b.bin_putback": cp_pb_sha,
            "cpapp-b.bin_putback_exact": cp_pb_sha == cp_sha,
            "libmpr.so_stock": mpr_sha,
            "libmpr.so_patched": hashlib.sha256(mpr_patched).hexdigest(),
            "libmpr.so_putback": mpr_pb_sha,
            "libmpr.so_putback_exact": mpr_pb_sha == mpr_sha,
            "target_json": hashlib.sha256(target_path.read_bytes()).hexdigest(),
        },
        "conflicts": spec.declared_conflicts,
        "pr_c_overlaps": {
            "declared_count": len(declared_ov),
            "declared": declared_ov,
            "undeclared_count": len(undeclared_ov),
            "undeclared": undeclared_ov,
        },
        "verification": {
            "unicorn_cp": f"{len(cp_tests)}/{len(cp_tests)} PASS",
            "unicorn_mpr": f"{len(mpr_tests)}/{len(mpr_tests)} PASS",
            "cp_test_count": len(cp_tests),
            "mpr_test_count": len(mpr_tests),
            "cp_tests": cp_tests,
            "mpr_tests": mpr_tests,
        },
        "notes": spec.notes,
    }


def build_a7cr_exclusion(fw_root: Path) -> dict:
    ver = (fw_root / "a7cr_201/0700_part_image/dev/nflasha7/version.txt").read_text().strip()
    cp = (fw_root / "a7cr_201/0700_part_image/dev/nflasha8/cpapp-b.bin").read_bytes()
    mpr = (fw_root / "a7cr_201/0700_part_image/dev/nflasha15/lib/libmpr.so").read_bytes()
    row_820 = cp[0x00D9BB34 - CP_VA_BASE:0x00D9BB34 - CP_VA_BASE + 12].hex()
    row_880 = cp[0x00D9BB4C - CP_VA_BASE:0x00D9BB4C - CP_VA_BASE + 12].hex()
    row_8c0 = cp[0x00D9BB58 - CP_VA_BASE:0x00D9BB58 - CP_VA_BASE + 12].hex()
    return {
        "model": "ILCE-7CR",
        "firmware": "2.01",
        "version_txt": ver,
        "status": "EXCLUDED",
        "reason": (
            "61MP IMX455 body uses maximapple.og60-61mp (4K 59.94p/50p open gate 3840x2560 directly on mode 0x820, "
            "plus 26 59.94p/50p file descriptors and encmem_hs422 0x474->0x486). Forcing 50p/60p back to 16:9 "
            "directly contradicts og60-61mp. No 24p/25p-only ogsq design exists for ILCE-7CR."
        ),
        "binary_proof": {
            "cpapp-b.bin_sha256": hashlib.sha256(cp).hexdigest(),
            "libmpr.so_sha256": hashlib.sha256(mpr).hexdigest(),
            "mode_0x820_row_0xd9bb34_stock": row_820,
            "mode_0x820_og60_patched": "200800000202020000000000",
            "mode_0x880_row_0xd9bb4c_stock": row_880,
            "mode_0x8c0_row_0xd9bb58_stock": row_8c0,
            "note": "libmpr.so hook offsets match ILCE-7CM2 2.01 (0x21ee44, 0x11e3b4, 0xd2cc4, 0xd2fa4, 0xd69bc, 0x21f300, 0x24f64c) and CP hooks exist (0x4d45cc, 0x1f8f44, 0x4c04d4, 0xb29a26), but there is no ogsq 24p/25p target to fall back from.",
        },
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--fw-root", required=True, help="Root containing unpacked firmware trees")
    ap.add_argument("--out", required=True, help="Output staging directory")
    ap.add_argument("--pr-c", default=None, help="Optional pr_c directory for cross-extension overlap check")
    args = ap.parse_args()

    fw_root = Path(args.fw_root)
    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "targets").mkdir(parents=True, exist_ok=True)
    pr_c_dir = Path(args.pr_c) if args.pr_c else None

    staged = []
    for spec in TARGETS:
        res = build_target(spec, fw_root, out_dir, pr_c_dir)
        staged.append(res)
        print(
            f"OK {spec.model} {spec.firmware}: "
            f"CP {res['cp_cave']['bytes']}/{res['cp_cave']['limit']}B ({res['cp_cave']['spare']}B spare, {res['cp_cave']['capstone_insns']} insns) @ {res['cp_cave']['start']} | "
            f"MPR {res['mpr_cave']['bytes']}/{res['mpr_cave']['limit']}B ({res['mpr_cave']['spare']}B spare, {res['mpr_cave']['capstone_insns']} insns) @ {res['mpr_cave']['start']} | "
            f"UC CP {res['verification']['unicorn_cp']} MPR {res['verification']['unicorn_mpr']} | "
            f"overlaps decl={res['pr_c_overlaps']['declared_count']} undecl={res['pr_c_overlaps']['undeclared_count']}"
        )

    excluded = [build_a7cr_exclusion(fw_root)]
    print(f"EXCLUDED ILCE-7CR 2.01 (61MP og60-61mp; exact binary proof recorded)")

    manifest = {
        "extension_id": "maximapple.hfr-fallback",
        "wave": "28C",
        "status": "OFFLINE-EMULATED ONLY",
        "existing_targets_in_pr_c": [
            "ZV-E1_2.02", "ILCE-7SM3_5.01", "ILME-FX3_7.02", "ILME-FX3A_2.02", "ILME-FX30_6.01",
        ],
        "prior_wave_staged": ["ILCE-6700_2.00 (Worker 27A)"],
        "newly_staged_count": len(staged),
        "projected_total_coverage": f"{5 + 1 + len(staged)}/16",
        "staged": staged,
        "excluded": excluded,
    }
    (out_dir / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
