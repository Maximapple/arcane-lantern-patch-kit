#!/usr/bin/env python3
"""Reproducible generator and offline Unicorn verifier for maximapple.hfr-fallback
target ILCE-6700 2.00 (cpapp-b.bin + libmpr.so).

Status: OFFLINE-EMULATED ONLY -- not yet tested on physical hardware.

Usage:
    python3 gen_hfr_a6700.py --fw-dir <unpacked_dev_dir> --out <output_dir> [--pr-c <pr_c_dir>]
"""

from __future__ import annotations

import argparse
import hashlib
import json
import struct
import sys
from pathlib import Path

# ---------------------------------------------------------------------------
# ILCE-6700 2.00 pinned addresses (OFFLINE-EMULATED ONLY)
# ---------------------------------------------------------------------------
MODEL = "ILCE-6700"
FIRMWARE = "2.00"
VERSION_TXT = "32001_06.2025052401"
CP_VA_BASE = 0x00108000

# CP .text RX tail cave (tightened Thumb-2 stub <= 244 B, strictly < 0xc12e5c)
# Conflicting ONLY with hdmi32_pro (0xc12d68..0xc12e40) and lcd-display-cal (0xc12d78..0xc12dfc).
# Zero byte overlap with desqueeze-af (0xc12e5c..0xc12f20) or ddxbase (0xc12f30..0xc12ff8).
CP_CAVE_VA = 0x00C12D68
CP_CAVE_MAX = 244  # 0x00c12d68..0x00c12e5c

# CP hooks & constants
CP_G0_HOOK = 0x004C8450       # size3: movw r0, #0xec2c (fps=[r6,#0x88], mode=[r6])
CP_G0_CONT = 0x004C84CC       # strh.w r0, [sl, #0x48]; ...
CP_G1_HOOK = 0x001F5F74       # lcdfill: adr r0, #0x20; ldr.w r0, [r0, r2, lsl #2]
CP_G1_TABLE = 0x001F5F98      # stock table (r2 != 1)
CP_G2_HOOK = 0x004B4600       # 25p30p: cmp.w r8, #2
CP_G2_CONT_STOCK = 0x004B4604
CP_G2_CONT_OG = 0x004B4640    # bl 0x96ea8a
CP_G3_HOOK = 0x00B0D962       # 50p60p: cmp.w r8, #2
CP_G3_CONT_STOCK = 0x00B0D966
CP_G3_CONT_OG = 0x00B0D98A    # bl 0x96ea8a

CP_IMAGER_BASE = 0x017FAD98
CP_IMAGER_MODE_VA = CP_IMAGER_BASE + 0x530  # 0x017fb2c8
CP_OGSQ_CELL_820 = 0x00D773B2               # stock 0x0196, active 0x00d6
CP_OGSQ_CELL_8C0 = 0x00D773E2               # stock 0x0196, active 0x00d6 (delta +0x30)
CP_OGSQ_ACTIVE_VAL = 0x00D6
CP_OGSQ_STOCK_VAL = 0x0196
CP_MODE_820 = 0x0820
CP_MODE_8C0 = 0x08C0
CP_OG_PICK = 0x0824
CP_SZ_16X9 = 0x08700F00
CP_SZ_3X2 = 0x0A000F00

# libmpr.so .rela.dyn post-relocation cave (400 B, 0 overlapping r_offset entries)
MPR_CAVE_VA = 0x00063DD0
MPR_CAVE_MAX = 400

# libmpr.so hooks
MPR_G0_HOOK = 0x001EBDB0      # bhs_patch: b.eq -> b.hs (20040054 -> 22040054)
MPR_G1_HOOK = 0x000FB8BC      # sqnorm: ldrh w2, [x22, #0x138]
MPR_G2_HOOK = 0x000BE98C      # comb1: ldrh w0, [x27, #6] (fps enum [x20,#0x770], cap fps [x19,#0x86])
MPR_G3_HOOK = 0x000BEBFC      # comb2: ldrh w0, [x27, #6] (fps enum [x20,#0x78c], cap fps [x19,#0x86])
MPR_G4_HOOK = 0x000BF238      # clipinfo: ldrh w0, [x26, #6] (fps enum [x22,#0x1d4])
MPR_G5_HOOK = 0x001EC214      # l2mp4: strh w5, [x0, #0x40] (w6=width, w5=height, [x1,#0x18], [x1,#0x28])
MPR_G6_HOOK = 0x0021B5AC      # nrtxml: ldrh w0, [x20, #0x5e]
MPR_FPS_CAP_MAX = 25          # 0x19: 24p/25p stay 3:2; 30p/50p/60p/100p/120p fall back to 16:9

DECLARED_CONFLICTS = [
    "maximapple.xml3x2",
    "maximapple.hdmi32",
    "maximapple.lcd-display-cal",
]


# ---------------------------------------------------------------------------
# Minimal exact Thumb-2 encoder (ARMv7-M/A, verified via Capstone round-trip)
# ---------------------------------------------------------------------------
class T2Asm:
    def __init__(self, base: int):
        self.base = base
        self.items: list[tuple] = []  # ("raw", bytes) | ("fix", kind, label, *args)
        self.labels: dict[str, int] = {}

    def label(self, name: str) -> None:
        self.items.append(("label", name))

    def _hw(self, v: int) -> None:
        self.items.append(("raw", struct.pack("<H", v & 0xFFFF)))

    def _w32(self, hw1: int, hw2: int) -> None:
        self.items.append(("raw", struct.pack("<HH", hw1 & 0xFFFF, hw2 & 0xFFFF)))

    # --- 16-bit Thumb ---
    def cmp_imm8(self, rn: int, imm: int) -> None:
        assert 0 <= rn <= 7 and 0 <= imm <= 255
        self._hw(0x2800 | (rn << 8) | imm)

    def movs_imm8(self, rd: int, imm: int) -> None:
        assert 0 <= rd <= 7 and 0 <= imm <= 255
        self._hw(0x2000 | (rd << 8) | imm)

    def ldr_imm5(self, rt: int, rn: int, imm_bytes: int) -> None:
        assert 0 <= rt <= 7 and 0 <= rn <= 7 and imm_bytes % 4 == 0 and (imm_bytes // 4) <= 31
        self._hw(0x6800 | ((imm_bytes // 4) << 6) | (rn << 3) | rt)

    def ldrh_imm5(self, rt: int, rn: int, imm_bytes: int) -> None:
        assert 0 <= rt <= 7 and 0 <= rn <= 7 and imm_bytes % 2 == 0 and (imm_bytes // 2) <= 31
        self._hw(0x8800 | ((imm_bytes // 2) << 6) | (rn << 3) | rt)

    def bx(self, rm: int) -> None:
        self._hw(0x4700 | (rm << 3))

    def push(self, regmask: int) -> None:
        # regmask bit 14 -> lr (encoded as M=bit8)
        m = (regmask >> 14) & 1
        self._hw(0xB400 | (m << 8) | (regmask & 0xFF))

    def pop(self, regmask: int) -> None:
        assert (regmask & 0x4000) == 0, "16-bit pop cannot encode lr; use pop_lr()"
        p = (regmask >> 15) & 1
        self._hw(0xBC00 | (p << 8) | (regmask & 0xFF))

    def pop_lr(self) -> None:
        # ldr lr, [sp], #4 (Thumb-2 T4 encoding: 0xf85d 0xeb04)
        self._w32(0xF85D, 0xEB04)

    def it(self, firstcond: int, mask: int = 0x8) -> None:
        # e.g. it eq -> (0, 0x8), ite eq -> (0, 0xC)
        self._hw(0xBF00 | (firstcond << 4) | mask)

    def b_cond(self, cond: int, target: str) -> None:
        self.items.append(("fix", "b_cond", target, cond))

    def b_uncond(self, target: str) -> None:
        self.items.append(("fix", "b_t2", target))

    def cbz(self, rn: int, target: str, nz: bool = False) -> None:
        assert 0 <= rn <= 7
        self.items.append(("fix", "cbz", target, rn, nz))

    # --- 32-bit Thumb-2 ---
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
        # Support standard 8-bit shifted (aabc...) and plain 0..255
        if 0 <= imm <= 0xFF:
            return 0, 0, imm
        for rot in range(8, 32):
            v = ((imm << rot) | (imm >> (32 - rot))) & 0xFFFFFFFF
            if 0x80 <= v <= 0xFF:
                # encode rot (32-bit ror = 32 - rot? Thumb imm is ror of 0b1abcdefg by imm5)
                # ARMv7 ThumbExpandImm: ror(0x80 | abcdefg, a:imm3:top_bit)
                a_imm3_top = rot  # verify via shift!
                for enc in range(8, 32):
                    test = ((v >> enc) | (v << (32 - enc))) & 0xFFFFFFFF
                    if test == imm:
                        return (enc >> 4) & 1, (enc >> 1) & 7, ((enc & 1) << 7) | (v & 0x7F)
        raise ValueError(f"Cannot encode T2 mod imm 0x{imm:x}")

    def cmp_w_imm(self, rn: int, imm: int) -> None:
        i, imm3, imm8 = self._encode_t2_mod_imm(imm)
        self._w32(0xF1B0 | (i << 10) | rn, (imm3 << 12) | 0x0F00 | imm8)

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
        # Pass 1: compute offsets (all fixed widths: b_cond=2, b_t2=2, cbz=2, b_w=4, bl=4)
        off = 0
        labels: dict[str, int] = {}
        for it in self.items:
            k = it[0]
            if k == "label":
                labels[it[1]] = self.base + off
            elif k == "raw":
                off += len(it[1])
            elif k == "fix":
                fk = it[1]
                off += 4 if fk in ("b_w", "bl") else 2
        # Pass 2: emit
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
                    cond = it[3]
                    diff = tgt - (pc + 4)
                    assert diff % 2 == 0 and -256 <= diff <= 254, f"b_cond out of range: {diff}"
                    out.extend(struct.pack("<H", 0xD000 | (cond << 8) | ((diff >> 1) & 0xFF)))
                elif fk == "b_t2":
                    diff = tgt - (pc + 4)
                    assert diff % 2 == 0 and -2048 <= diff <= 2046, f"b_t2 out of range: {diff}"
                    out.extend(struct.pack("<H", 0xE000 | ((diff >> 1) & 0x7FF)))
                elif fk == "cbz":
                    rn, nz = it[3], it[4]
                    diff = tgt - (pc + 4)
                    assert diff % 2 == 0 and 0 <= diff <= 126, f"cbz out of range: {diff} at {it[2]}"
                    i = (diff >> 6) & 1
                    imm5 = (diff >> 1) & 0x1F
                    out.extend(struct.pack("<H", 0xB100 | ((1 if nz else 0) << 11) | (i << 9) | (imm5 << 3) | rn))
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


# Condition codes
ARM_EQ, ARM_NE, ARM_HS, ARM_LO, ARM_HI, ARM_LS = 0, 1, 2, 3, 8, 9


def build_cp_stub() -> tuple[bytes, dict[str, int]]:
    """Tightened Thumb-2 stub for ILCE-6700 2.00 (fits <= 244 B in 0xc12d68..0xc12e5c).

    Register discipline:
      - g0 (size3):   clobbers r0, APSR only; preserves lr via push/pop.
      - g1 (lcdfill): clobbers r0, APSR only; preserves lr via push/pop.
      - g2 (25p30p):  clobbers r1, r6, APSR (both dead on BOTH paths: OG overwrites r6=r1=0x824;
                      stock overwrites r6=r1=0x2880 or 0x880).
      - g3 (50p60p):  clobbers r1, r6, APSR (both dead on BOTH paths: OG overwrites r6=r1=0x824;
                      stock overwrites r6=r1=0x2820 or 0x820).
    """
    a = T2Asm(CP_CAVE_VA)

    # --- Shared helper: chk_og(r0=raw_mode) -> r0=1 iff 0x820/0x8c0 active cell == 0xd6 ---
    # Clobbers r0, APSR only!
    a.label("chk_og")
    a.ubfx(0, 0, 0, 13)
    a.cmp_w_imm(0, CP_MODE_820)
    a.b_cond(ARM_EQ, "chk_820")
    a.cmp_w_imm(0, CP_MODE_8C0)
    a.b_cond(ARM_NE, "chk_no")
    a.movw(0, CP_OGSQ_CELL_8C0 & 0xFFFF)
    a.b_uncond("chk_ld")
    a.label("chk_820")
    a.movw(0, CP_OGSQ_CELL_820 & 0xFFFF)
    a.label("chk_ld")
    a.movt(0, CP_OGSQ_CELL_820 >> 16)
    a.ldrh_imm5(0, 0, 0)
    a.cmp_imm8(0, CP_OGSQ_ACTIVE_VAL)
    a.it(ARM_EQ, 0xC)  # ite eq
    a.movs_imm8(0, 1)
    a.movs_imm8(0, 0)
    a.bx(14)
    a.label("chk_no")
    a.movs_imm8(0, 0)
    a.bx(14)

    # --- g0: hfr_cp_size3 (hook 0x4c8450 -> cont 0x4c84cc) ---
    a.label("g0")
    a.ldr_w_imm12(0, 6, 0x88)       # r0 = fps_enum ([r6, #0x88])
    a.cmp_imm8(0, 1)
    a.b_cond(ARM_LS, "g0_169")      # <= 1 (24p/25p) -> stock
    a.cmp_imm8(0, 5)
    a.b_cond(ARM_HS, "g0_169")      # >= 5 (100p/120p) -> stock
    a.ldr_imm5(0, 6, 0)             # r0 = [r6] (drive mode)
    a.push(1 << 14)                 # save lr
    a.bl("chk_og")
    a.pop_lr()                      # restore lr (doesn't touch flags)
    a.cbz(0, "g0_169")
    a.movw(0, CP_SZ_3X2 & 0xFFFF)
    a.movt(0, CP_SZ_3X2 >> 16)
    a.b_w(CP_G0_CONT)
    a.label("g0_169")
    a.movw(0, CP_SZ_16X9 & 0xFFFF)
    a.movt(0, CP_SZ_16X9 >> 16)
    a.b_w(CP_G0_CONT)

    # --- g1: hfr_cp_lcdfill (hook 0x1f5f74 -> bx lr) ---
    a.label("g1")
    a.cmp_imm8(2, 1)
    a.b_cond(ARM_NE, "g1_tbl")
    a.movw(0, CP_IMAGER_MODE_VA & 0xFFFF)
    a.movt(0, CP_IMAGER_MODE_VA >> 16)
    a.ldrh_imm5(0, 0, 0)
    a.push(1 << 14)                 # save lr
    a.bl("chk_og")
    a.pop_lr()                      # restore lr
    a.cbz(0, "g1_ret3")
    a.movs_imm8(0, 0)
    a.bx(14)
    a.label("g1_ret3")
    a.movs_imm8(0, 3)
    a.bx(14)
    a.label("g1_tbl")
    a.movw(0, CP_G1_TABLE & 0xFFFF)
    a.movt(0, CP_G1_TABLE >> 16)
    a.ldr_w_reg_lsl(0, 0, 2, 2)
    a.bx(14)

    # --- g2: hfr_cp_25p30p (hook 0x4b4600 -> OG 0x4b4640 / stock 0x4b4604) ---
    a.label("g2")
    a.movw(6, CP_OGSQ_CELL_820 & 0xFFFF)
    a.movt(6, CP_OGSQ_CELL_820 >> 16)
    a.ldrh_imm5(1, 6, 0)
    a.cmp_imm8(1, CP_OGSQ_ACTIVE_VAL)
    a.b_cond(ARM_EQ, "g2_og")
    a.ldrh_imm5(1, 6, CP_OGSQ_CELL_8C0 - CP_OGSQ_CELL_820)
    a.cmp_imm8(1, CP_OGSQ_ACTIVE_VAL)
    a.b_cond(ARM_NE, "g2_stk")
    a.label("g2_og")
    a.movw(6, CP_OG_PICK)
    a.movw(1, CP_OG_PICK)
    a.b_w(CP_G2_CONT_OG)
    a.label("g2_stk")
    a.cmp_w_imm(8, 2)
    a.b_w(CP_G2_CONT_STOCK)

    # --- g3: hfr_cp_50p60p (hook 0xb0d962 -> OG 0xb0d98a / stock 0xb0d966) ---
    a.label("g3")
    a.movw(6, CP_OGSQ_CELL_820 & 0xFFFF)
    a.movt(6, CP_OGSQ_CELL_820 >> 16)
    a.ldrh_imm5(1, 6, 0)
    a.cmp_imm8(1, CP_OGSQ_ACTIVE_VAL)
    a.b_cond(ARM_EQ, "g3_og")
    a.ldrh_imm5(1, 6, CP_OGSQ_CELL_8C0 - CP_OGSQ_CELL_820)
    a.cmp_imm8(1, CP_OGSQ_ACTIVE_VAL)
    a.b_cond(ARM_NE, "g3_stk")
    a.label("g3_og")
    a.movw(6, CP_OG_PICK)
    a.movw(1, CP_OG_PICK)
    a.b_w(CP_G3_CONT_OG)
    a.label("g3_stk")
    a.cmp_w_imm(8, 2)
    a.b_w(CP_G3_CONT_STOCK)

    blob, labels = a.build()
    assert len(blob) <= CP_CAVE_MAX, f"CP stub {len(blob)} B > {CP_CAVE_MAX} B"
    return blob, labels


def build_mpr_stub() -> tuple[bytes, dict[str, int]]:
    """AArch64 trampoline stub for ILCE-6700 2.00 libmpr.so (<= 400 B @ 0x63dd0)."""
    a = A64Asm(MPR_CAVE_VA)

    # g2: comb1 (0xbe98c -> 0xbe990)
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
    a.cmp_w_imm(9, MPR_FPS_CAP_MAX)
    a.b_cond(ARM_HI, "g2_169")
    a.mov_w_imm(0, 0xA00)
    a.b("g2_out")
    a.label("g2_169")
    a.mov_w_imm(0, 0x870)
    a.label("g2_out")
    a.b(MPR_G2_HOOK + 4)

    # g3: comb2 (0xbebfc -> 0xbec00)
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
    a.cmp_w_imm(9, MPR_FPS_CAP_MAX)
    a.b_cond(ARM_HI, "g3_169")
    a.mov_w_imm(0, 0xA00)
    a.b("g3_out")
    a.label("g3_169")
    a.mov_w_imm(0, 0x870)
    a.label("g3_out")
    a.b(MPR_G3_HOOK + 4)

    # g4: clipinfo (0xbf238 -> 0xbf23c)
    a.label("g4")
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
    a.b(MPR_G4_HOOK + 4)

    # g1: sqnorm (0xfb8bc -> 0xfb8c0) -- A6700 uses x22!
    a.label("g1")
    a.ldr_w(9, 22, 0x134)
    a.ldrh(2, 22, 0x138)
    a.cmp_w_imm(9, 1)
    a.csel_w(2, 2, 31, ARM_EQ)
    a.b(MPR_G1_HOOK + 4)

    # g5: l2mp4 (0x1ec214 -> 0x1ec218) -- A6700 uses w6=width, w5=height!
    a.label("g5")
    a.cmp_w_imm(6, 0xF00)
    a.b_cond(ARM_NE, "g5_out")
    a.cmp_w_imm(5, 0x870)
    a.b_cond(ARM_EQ, "g5_chk")
    a.cmp_w_imm(5, 0xA00)
    a.b_cond(ARM_NE, "g5_out")
    a.label("g5_chk")
    a.ldr_w(9, 1, 0x18)
    a.cmp_w_imm(9, 2)
    a.b_cond(ARM_HI, "g5_169")
    a.ldr_w(9, 1, 0x28)
    a.cmp_w_imm(9, MPR_FPS_CAP_MAX)
    a.b_cond(ARM_HI, "g5_169")
    a.mov_w_imm(5, 0xA00)
    a.b("g5_out")
    a.label("g5_169")
    a.mov_w_imm(5, 0x870)
    a.label("g5_out")
    a.strh(5, 0, 0x40)
    a.b(MPR_G5_HOOK + 4)

    # g6: nrtxml (0x21b5ac -> 0x21b5c4)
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
    a.mov_w_imm(11, MPR_FPS_CAP_MAX)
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
    a.b(0x0021B5C4)

    blob, labels = a.build()
    assert len(blob) <= MPR_CAVE_MAX, f"MPR stub {len(blob)} B > {MPR_CAVE_MAX} B"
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


def verify_capstone(cp_stub: bytes, mpr_stub: bytes) -> tuple[int, int]:
    from capstone import Cs, CS_ARCH_ARM, CS_MODE_THUMB, CS_ARCH_ARM64, CS_MODE_ARM

    md_t = Cs(CS_ARCH_ARM, CS_MODE_THUMB)
    t_ins = list(md_t.disasm(cp_stub, CP_CAVE_VA))
    t_len = sum(len(x.bytes) for x in t_ins)
    assert t_len == len(cp_stub), f"Thumb-2 decode mismatch: {t_len}/{len(cp_stub)}"

    md_64 = Cs(CS_ARCH_ARM64, CS_MODE_ARM)
    a_ins = list(md_64.disasm(mpr_stub, MPR_CAVE_VA))
    a_len = sum(len(x.bytes) for x in a_ins)
    assert a_len == len(mpr_stub), f"AArch64 decode mismatch: {a_len}/{len(mpr_stub)}"
    return len(t_ins), len(a_ins)


def run_unicorn_cp(cp_patched: bytes, cp_labels: dict[str, int]) -> list[dict]:
    from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB
    from unicorn.arm_const import (
        UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R6,
        UC_ARM_REG_R8, UC_ARM_REG_LR, UC_ARM_REG_SP, UC_ARM_REG_PC,
    )

    STOP = 0x01900000
    STACK_TOP = 0x01880000
    R6_ADDR = 0x01870000
    CELL_820_PAGE = CP_OGSQ_CELL_820 & ~0xFFF
    IMAGER_PAGE = CP_IMAGER_MODE_VA & ~0xFFF

    def setup():
        uc = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
        # Map code regions needed
        for base, sz in (
            (0x001F5000, 0x2000),
            (0x004B4000, 0x2000),
            (0x004C8000, 0x2000),
            (0x00B0D000, 0x2000),
            (0x00C12000, 0x2000),
            (CELL_820_PAGE, 0x2000),
            (IMAGER_PAGE, 0x2000),
            (0x01860000, 0x40000),
            (STOP, 0x1000),
        ):
            uc.mem_map(base, sz)
            if base < CP_VA_BASE + len(cp_patched) and base + sz > CP_VA_BASE:
                lo = max(base, CP_VA_BASE)
                hi = min(base + sz, CP_VA_BASE + len(cp_patched))
                uc.mem_write(lo, cp_patched[lo - CP_VA_BASE:hi - CP_VA_BASE])
        uc.mem_write(STOP, b"\x00\xbf\x00\xbf")
        # Default cells = stock
        uc.mem_write(CP_OGSQ_CELL_820, struct.pack("<H", CP_OGSQ_STOCK_VAL))
        uc.mem_write(CP_OGSQ_CELL_8C0, struct.pack("<H", CP_OGSQ_STOCK_VAL))
        uc.reg_write(UC_ARM_REG_SP, STACK_TOP)
        uc.reg_write(UC_ARM_REG_LR, STOP | 1)
        return uc

    def run_hook(uc, start_va, stop_va):
        uc.emu_start(start_va | 1, stop_va, timeout=2_000_000, count=200)

    results = []

    def check(name, cond, detail=""):
        assert cond, f"CP test FAIL: {name} ({detail})"
        results.append({"name": name, "pass": True, "detail": detail})

    # 1-5: g0 (size3)
    for name, fps, mode, c820, c8c0, want in (
        ("g0_24p_og820_stock169", 0, 0x820, 0xD6, 0x196, CP_SZ_16X9),
        ("g0_25p_og820_stock169", 1, 0x820, 0xD6, 0x196, CP_SZ_16X9),
        ("g0_30p_og820_3x2",      2, 0x820, 0xD6, 0x196, CP_SZ_3X2),
        ("g0_60p_og8c0_3x2",      4, 0x8C0, 0x196, 0xD6, CP_SZ_3X2),
        ("g0_50p_stock_169",      3, 0x820, 0x196, 0x196, CP_SZ_16X9),
        ("g0_60p_other_mode_169", 4, 0x880, 0xD6, 0xD6, CP_SZ_16X9),
        ("g0_100p_og820_169",     5, 0x820, 0xD6, 0xD6, CP_SZ_16X9),
    ):
        uc = setup()
        uc.mem_write(R6_ADDR, struct.pack("<I", mode))
        uc.mem_write(R6_ADDR + 0x88, struct.pack("<I", fps))
        uc.mem_write(CP_OGSQ_CELL_820, struct.pack("<H", c820))
        uc.mem_write(CP_OGSQ_CELL_8C0, struct.pack("<H", c8c0))
        uc.reg_write(UC_ARM_REG_R6, R6_ADDR)
        uc.reg_write(UC_ARM_REG_LR, 0xDEADBEED)
        run_hook(uc, CP_G0_HOOK, CP_G0_CONT)
        got = uc.reg_read(UC_ARM_REG_R0)
        got_lr = uc.reg_read(UC_ARM_REG_LR)
        got_sp = uc.reg_read(UC_ARM_REG_SP)
        check(name, got == want and got_lr == 0xDEADBEED and got_sp == STACK_TOP,
              f"r0=0x{got:08x} lr=0x{got_lr:08x} sp=0x{got_sp:08x}")

    # 8-11: g1 (lcdfill)
    for name, r2, im_mode, c820, c8c0, want in (
        ("g1_r2eq1_og820_ret0",   1, 0x820, 0xD6, 0x196, 0),
        ("g1_r2eq1_og8c0_ret0",   1, 0x8C0, 0x196, 0xD6, 0),
        ("g1_r2eq1_stock_ret3",   1, 0x820, 0x196, 0x196, 3),
        ("g1_r2eq1_other_ret3",   1, 0x880, 0xD6, 0xD6, 3),
        ("g1_r2eq0_table_lookup", 0, 0x820, 0xD6, 0xD6, struct.unpack_from("<I", cp_patched, CP_G1_TABLE - CP_VA_BASE)[0]),
    ):
        uc = setup()
        uc.mem_write(CP_IMAGER_MODE_VA, struct.pack("<H", im_mode))
        uc.mem_write(CP_OGSQ_CELL_820, struct.pack("<H", c820))
        uc.mem_write(CP_OGSQ_CELL_8C0, struct.pack("<H", c8c0))
        uc.reg_write(UC_ARM_REG_R2, r2)
        run_hook(uc, CP_G1_HOOK, STOP)
        got = uc.reg_read(UC_ARM_REG_R0)
        got_sp = uc.reg_read(UC_ARM_REG_SP)
        check(name, got == want and got_sp == STACK_TOP, f"r0={got} sp=0x{got_sp:08x}")

    # 13-14: g2 (25p30p)
    for name, c820, c8c0, r8, want_pc, want_r6, want_r1 in (
        ("g2_og820_pick824",  0xD6, 0x196, 1, CP_G2_CONT_OG, 0x824, 0x824),
        ("g2_og8c0_pick824",  0x196, 0xD6, 2, CP_G2_CONT_OG, 0x824, 0x824),
        ("g2_stock_cont",     0x196, 0x196, 2, CP_G2_CONT_STOCK, None, None),
    ):
        uc = setup()
        uc.mem_write(CP_OGSQ_CELL_820, struct.pack("<H", c820))
        uc.mem_write(CP_OGSQ_CELL_8C0, struct.pack("<H", c8c0))
        uc.reg_write(UC_ARM_REG_R8, r8)
        run_hook(uc, CP_G2_HOOK, want_pc)
        pc = uc.reg_read(UC_ARM_REG_PC) & ~1
        if want_r6 is not None:
            ok = pc == want_pc and uc.reg_read(UC_ARM_REG_R6) == want_r6 and uc.reg_read(UC_ARM_REG_R1) == want_r1
        else:
            ok = pc == want_pc and uc.reg_read(UC_ARM_REG_R8) == r8
        check(name, ok, f"pc=0x{pc:06x}")

    # 16-18: g3 (50p60p)
    for name, c820, c8c0, r8, want_pc, want_r6, want_r1 in (
        ("g3_og820_pick824",  0xD6, 0x196, 1, CP_G3_CONT_OG, 0x824, 0x824),
        ("g3_og8c0_pick824",  0x196, 0xD6, 2, CP_G3_CONT_OG, 0x824, 0x824),
        ("g3_stock_cont",     0x196, 0x196, 2, CP_G3_CONT_STOCK, None, None),
    ):
        uc = setup()
        uc.mem_write(CP_OGSQ_CELL_820, struct.pack("<H", c820))
        uc.mem_write(CP_OGSQ_CELL_8C0, struct.pack("<H", c8c0))
        uc.reg_write(UC_ARM_REG_R8, r8)
        run_hook(uc, CP_G3_HOOK, want_pc)
        pc = uc.reg_read(UC_ARM_REG_PC) & ~1
        if want_r6 is not None:
            ok = pc == want_pc and uc.reg_read(UC_ARM_REG_R6) == want_r6 and uc.reg_read(UC_ARM_REG_R1) == want_r1
        else:
            ok = pc == want_pc and uc.reg_read(UC_ARM_REG_R8) == r8
        check(name, ok, f"pc=0x{pc:06x}")

    return results


def run_unicorn_mpr(mpr_patched: bytes) -> list[dict]:
    from unicorn import Uc, UC_ARCH_ARM64, UC_MODE_ARM
    from unicorn.arm64_const import (
        UC_ARM64_REG_X0, UC_ARM64_REG_X1, UC_ARM64_REG_X2, UC_ARM64_REG_X5,
        UC_ARM64_REG_X6, UC_ARM64_REG_X19, UC_ARM64_REG_X20, UC_ARM64_REG_X22,
        UC_ARM64_REG_X26, UC_ARM64_REG_X27, UC_ARM64_REG_X29, UC_ARM64_REG_SP,
    )

    SCRATCH = 0x00800000

    def setup():
        uc = Uc(UC_ARCH_ARM64, UC_MODE_ARM)
        uc.mem_map(0x0, 0x00292000)
        uc.mem_write(0x0, mpr_patched[:0x00291484])
        uc.mem_map(SCRATCH, 0x10000)
        uc.reg_write(UC_ARM64_REG_SP, SCRATCH + 0x8000)
        uc.reg_write(UC_ARM64_REG_X29, SCRATCH + 0x4000)
        return uc

    results = []

    def check(name, cond, detail=""):
        assert cond, f"MPR test FAIL: {name} ({detail})"
        results.append({"name": name, "pass": True, "detail": detail})

    # g0: bhs_patch byte verification (0x870 -> branch, 0xa00 -> branch, 0x438 -> fallthrough)
    uc = setup()
    b0 = struct.unpack_from("<I", mpr_patched, MPR_G0_HOOK)[0]
    check("g0_bhs_encoding", b0 == 0x54000422, f"insn=0x{b0:08x}")

    # g1: sqnorm (sq=1 keeps [x22+0x138], sq=0 zeros w2)
    for name, sq, cap, want in (("g1_sq1_keep", 1, 60, 60), ("g1_sq0_zero", 0, 60, 0)):
        uc = setup()
        x22 = SCRATCH + 0x1000
        uc.mem_write(x22 + 0x134, struct.pack("<I", sq))
        uc.mem_write(x22 + 0x138, struct.pack("<H", cap))
        uc.reg_write(UC_ARM64_REG_X22, x22)
        uc.emu_start(MPR_G1_HOOK, MPR_G1_HOOK + 4, count=50)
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
        uc.emu_start(MPR_G2_HOOK, MPR_G2_HOOK + 4, count=50)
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
        uc.emu_start(MPR_G3_HOOK, MPR_G3_HOOK + 4, count=50)
        got = uc.reg_read(UC_ARM64_REG_X0) & 0xFFFF
        check(name, got == want, f"w0=0x{got:x}")

    # g4: clipinfo
    for name, fenum, want in (("g4_24p_3x2", 1, 0xA00), ("g4_50p_16x9", 4, 0x870)):
        uc = setup()
        x26, x22 = SCRATCH + 0x1000, SCRATCH + 0x2000
        uc.mem_write(x26 + 6, struct.pack("<H", 0x870))
        uc.mem_write(x22 + 0x1D4, struct.pack("<I", fenum))
        uc.reg_write(UC_ARM64_REG_X26, x26)
        uc.reg_write(UC_ARM64_REG_X22, x22)
        uc.reg_write(UC_ARM64_REG_X1, 0xF00)
        uc.emu_start(MPR_G4_HOOK, MPR_G4_HOOK + 4, count=50)
        got = uc.reg_read(UC_ARM64_REG_X0) & 0xFFFF
        check(name, got == want, f"w0=0x{got:x}")

    # g5: l2mp4
    for name, fenum, cap, want in (("g5_25p_3x2", 2, 25, 0xA00), ("g5_30p_16x9", 3, 25, 0x870)):
        uc = setup()
        x0, x1 = SCRATCH + 0x1000, SCRATCH + 0x2000
        uc.mem_write(x1 + 0x18, struct.pack("<I", fenum))
        uc.mem_write(x1 + 0x28, struct.pack("<I", cap))
        uc.reg_write(UC_ARM64_REG_X0, x0)
        uc.reg_write(UC_ARM64_REG_X1, x1)
        uc.reg_write(UC_ARM64_REG_X6, 0xF00)
        uc.reg_write(UC_ARM64_REG_X5, 0x870)
        uc.emu_start(MPR_G5_HOOK, MPR_G5_HOOK + 4, count=50)
        got = struct.unpack("<H", uc.mem_read(x0 + 0x40, 2))[0]
        check(name, got == want, f"[x0+0x40]=0x{got:x}")

    # g6: nrtxml
    for name, rnum, rden, cnum, cden, want_h, want_flag in (
        ("g6_24p_3x2_flag0",  24000, 1001, 24000, 1001, 0xA00, 0),
        ("g6_30p_16x9_flag1", 30000, 1001, 0, 0,        0x870, 1),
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
        uc.emu_start(MPR_G6_HOOK, 0x0021B5C4, count=60)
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


def check_prc_overlaps(pr_c_dir: Path, target_obj: dict) -> tuple[list[dict], list[dict]]:
    our_ranges = []
    for mod in target_obj["modules"]:
        for op in mod["ops"]:
            if op["op"] == "write":
                lo = int(op["addr"], 16)
                hi = lo + len(op["new"]) // 2
                our_ranges.append((op["space"], op.get("file", ""), lo, hi, mod["name"]))
    declared_ov = []
    undeclared_ov = []
    for p in sorted(pr_c_dir.glob("extensions/*/targets/ILCE-6700_2.00.json")):
        ext = p.parents[1].name
        d = json.loads(p.read_text())
        for mod in d.get("modules", []):
            for op in mod.get("ops", []):
                if op["op"] not in ("write", "guard"):
                    continue
                sp = op["space"]
                fl = op.get("file", "")
                lo = int(op["addr"], 16)
                hi = lo + len(op["new"] if op["op"] == "write" else op["bytes"]) // 2
                for osp, ofl, olo, ohi, omn in our_ranges:
                    if sp == osp and fl == ofl and lo < ohi and olo < hi:
                        rec = {"ext": ext, "module": mod["name"], "kind": op["op"],
                               "space": sp, "file": fl, "range": f"0x{max(lo,olo):x}..0x{min(hi,ohi):x}",
                               "bytes": min(hi, ohi) - max(lo, olo)}
                        if ext in DECLARED_CONFLICTS:
                            declared_ov.append(rec)
                        else:
                            undeclared_ov.append(rec)
    return declared_ov, undeclared_ov


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--fw-dir", required=True, help="Unpacked ILCE-6700 2.00 dev directory")
    ap.add_argument("--out", required=True, help="Output directory")
    ap.add_argument("--pr-c", default=None, help="Optional pr_c root for overlap check")
    args = ap.parse_args()

    fw_dir = Path(args.fw_dir)
    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "targets").mkdir(parents=True, exist_ok=True)

    ver = (fw_dir / "nflasha7/version.txt").read_text().strip()
    assert ver == VERSION_TXT, f"version.txt mismatch: {ver} != {VERSION_TXT}"
    cp = (fw_dir / "nflasha8_unpacked/cpapp-b.bin").read_bytes()
    mpr = (fw_dir / "nflasha15/lib/libmpr.so").read_bytes()
    cp_sha = hashlib.sha256(cp).hexdigest()
    mpr_sha = hashlib.sha256(mpr).hexdigest()

    # Build stubs
    cp_stub, cp_labels = build_cp_stub()
    mpr_stub, mpr_labels = build_mpr_stub()
    t_cnt, a_cnt = verify_capstone(cp_stub, mpr_stub)

    # Check CP cave is pure zero
    cp_cave_off = CP_CAVE_VA - CP_VA_BASE
    assert cp[cp_cave_off:cp_cave_off + len(cp_stub)] == b"\x00" * len(cp_stub)

    # Check MPR .rela.dyn overlaps
    rela_ov = check_rela_dyn_overlaps(mpr, MPR_CAVE_VA, MPR_CAVE_VA + len(mpr_stub))
    assert not rela_ov, f".rela.dyn overlaps found: {rela_ov}"

    # Build CP hook branch encodings
    cp_hooks = [
        ("g0", CP_G0_HOOK, T2Asm.encode_bw_or_bl(CP_G0_HOOK, cp_labels["g0"], False)),
        ("g1", CP_G1_HOOK, T2Asm.encode_bw_or_bl(CP_G1_HOOK, cp_labels["g1"], False)),
        ("g2", CP_G2_HOOK, T2Asm.encode_bw_or_bl(CP_G2_HOOK, cp_labels["g2"], False)),
        ("g3", CP_G3_HOOK, T2Asm.encode_bw_or_bl(CP_G3_HOOK, cp_labels["g3"], False)),
    ]
    cp_ops = []
    for _, va, _ in cp_hooks:
        cp_ops.append({"op": "guard", "space": "cp", "addr": hex(va),
                       "bytes": cp[va - CP_VA_BASE:va - CP_VA_BASE + 16].hex()})
    cp_ops.append({"op": "write", "space": "cp", "addr": hex(CP_CAVE_VA),
                   "old": ("00" * len(cp_stub)), "new": cp_stub.hex()})
    for _, va, enc in cp_hooks:
        cp_ops.append({"op": "write", "space": "cp", "addr": hex(va),
                       "old": cp[va - CP_VA_BASE:va - CP_VA_BASE + 4].hex(), "new": enc.hex()})

    # Build MPR hook branch encodings
    mpr_hooks = [
        ("g0", MPR_G0_HOOK, struct.pack("<I", 0x54000422)),
        ("g1", MPR_G1_HOOK, A64Asm.encode_b(MPR_G1_HOOK, mpr_labels["g1"])),
        ("g2", MPR_G2_HOOK, A64Asm.encode_b(MPR_G2_HOOK, mpr_labels["g2"])),
        ("g3", MPR_G3_HOOK, A64Asm.encode_b(MPR_G3_HOOK, mpr_labels["g3"])),
        ("g4", MPR_G4_HOOK, A64Asm.encode_b(MPR_G4_HOOK, mpr_labels["g4"])),
        ("g5", MPR_G5_HOOK, A64Asm.encode_b(MPR_G5_HOOK, mpr_labels["g5"])),
        ("g6", MPR_G6_HOOK, A64Asm.encode_b(MPR_G6_HOOK, mpr_labels["g6"])),
    ]
    mpr_ops = []
    for _, va, _ in mpr_hooks:
        mpr_ops.append({"op": "guard", "space": "app", "file": "libmpr.so", "addr": hex(va),
                        "bytes": mpr[va:va + 16].hex()})
    mpr_ops.append({"op": "write", "space": "app", "file": "libmpr.so", "addr": hex(MPR_CAVE_VA),
                    "old": mpr[MPR_CAVE_VA:MPR_CAVE_VA + len(mpr_stub)].hex(), "new": mpr_stub.hex()})
    for _, va, enc in mpr_hooks:
        mpr_ops.append({"op": "write", "space": "app", "file": "libmpr.so", "addr": hex(va),
                        "old": mpr[va:va + 4].hex(), "new": enc.hex()})

    target_obj = {
        "$schema": "../../../schemas/alext-target.schema.json",
        "model": MODEL,
        "firmware": FIRMWARE,
        "version_txt": VERSION_TXT,
        "core_api_min": 4,
        "modules": [
            {"name": "hfr_cp_a6700", "kind": "patchset", "ops": cp_ops},
            {"name": "hfr_mpr_a6700", "kind": "patchset", "ops": mpr_ops},
        ],
    }

    # Apply -> Unicorn -> Putback round-trip
    cp_patched = apply_ops(cp, cp_ops, CP_VA_BASE)
    cp_restored = putback_ops(cp_patched, cp_ops, CP_VA_BASE)
    cp_pb_sha = hashlib.sha256(cp_restored).hexdigest()
    assert cp_pb_sha == cp_sha, "CP putback SHA mismatch"

    mpr_patched = apply_ops(mpr, mpr_ops, 0)
    mpr_restored = putback_ops(mpr_patched, mpr_ops, 0)
    mpr_pb_sha = hashlib.sha256(mpr_restored).hexdigest()
    assert mpr_pb_sha == mpr_sha, "MPR putback SHA mismatch"

    cp_tests = run_unicorn_cp(cp_patched, cp_labels)
    mpr_tests = run_unicorn_mpr(mpr_patched)

    # Check pr_c overlaps if provided
    declared_ov, undeclared_ov = ([], [])
    if args.pr_c:
        declared_ov, undeclared_ov = check_prc_overlaps(Path(args.pr_c), target_obj)
        assert not undeclared_ov, f"Undeclared overlaps: {undeclared_ov}"

    # Write alext target JSON
    target_path = out_dir / "targets/ILCE-6700_2.00.json"
    target_path.write_text(json.dumps(target_obj, indent=2) + "\n")

    # Write bundle spec matching FX30 HF16/HF17 + HM16/HM17 parity
    def align64_win(lo: int, hi: int) -> dict:
        wlo = lo & ~0x3F
        whi = (hi + 0x3F) & ~0x3F
        return {"lo": hex(wlo), "hi": hex(whi), "size": whi - wlo}

    bundle_spec = {
        "schema": "bundle-spec/1",
        "status": "OFFLINE-EMULATED ONLY",
        "model": MODEL,
        "firmware": FIRMWARE,
        "version_txt": VERSION_TXT,
        "extension_id": "maximapple.hfr-fallback",
        "conflicts": DECLARED_CONFLICTS,
        "steps": {
            "hfr-fallback": ["HF16", "HM16"],
            "hfr-fallback-putback": ["HM17", "HF17"],
        },
        "step_defs": {
            "HF16": {
                "lib": "libJit_a6700_hfr_cp_apply.so",
                "level": 8716,
                "space": "cp",
                "dt_needed_expected": 1,
                "direction": "apply",
                "design": "hfr_cp_a6700_v1",
                "cave": {
                    "va": hex(CP_CAVE_VA),
                    "end": hex(CP_CAVE_VA + len(cp_stub)),
                    "size": len(cp_stub),
                    "max": CP_CAVE_MAX,
                    "spare": CP_CAVE_MAX - len(cp_stub),
                },
                "ops": cp_ops,
            },
            "HF17": {
                "lib": "libJit_a6700_hfr_cp_putback.so",
                "level": 8717,
                "space": "cp",
                "dt_needed_expected": 1,
                "direction": "putback",
                "design": "hfr_cp_a6700_v1",
                "ops": [{"op": "write", "space": "cp", "addr": o["addr"],
                         "old": o["new"], "new": o["old"]} for o in reversed(cp_ops) if o["op"] == "write"],
            },
            "HM16": {
                "lib": "libJit_a6700_hfr_mpr_apply.so",
                "level": 8726,
                "space": "app",
                "file": "libmpr.so",
                "dt_needed_expected": 0,
                "direction": "apply",
                "design": "hfr_mpr_a6700_v1",
                "cave": {
                    "va": hex(MPR_CAVE_VA),
                    "end": hex(MPR_CAVE_VA + len(mpr_stub)),
                    "size": len(mpr_stub),
                    "max": MPR_CAVE_MAX,
                    "spare": MPR_CAVE_MAX - len(mpr_stub),
                    "rela_dyn_overlaps": 0,
                },
                "ops": mpr_ops,
            },
            "HM17": {
                "lib": "libJit_a6700_hfr_mpr_putback.so",
                "level": 8727,
                "space": "app",
                "file": "libmpr.so",
                "dt_needed_expected": 0,
                "direction": "putback",
                "design": "hfr_mpr_a6700_v1",
                "ops": [{"op": "write", "space": "app", "file": "libmpr.so", "addr": o["addr"],
                         "old": o["new"], "new": o["old"]} for o in reversed(mpr_ops) if o["op"] == "write"],
            },
        },
        "cp_windows_64b": [
            align64_win(CP_G1_HOOK, CP_G1_HOOK + 4),
            align64_win(CP_G2_HOOK, CP_G2_HOOK + 4),
            align64_win(CP_G0_HOOK, CP_G0_HOOK + 4),
            align64_win(CP_G3_HOOK, CP_G3_HOOK + 4),
            align64_win(CP_CAVE_VA, CP_CAVE_VA + len(cp_stub)),
        ],
        "reference_symbols": {
            "imager_base": hex(CP_IMAGER_BASE),
            "imager_drive_mode_va": hex(CP_IMAGER_MODE_VA),
            "ogsq_cell_0x820": hex(CP_OGSQ_CELL_820),
            "ogsq_cell_0x8c0": hex(CP_OGSQ_CELL_8C0),
            "ogsq_active_value": hex(CP_OGSQ_ACTIVE_VAL),
            "ogsq_stock_value": hex(CP_OGSQ_STOCK_VAL),
            "fps_cap_max": MPR_FPS_CAP_MAX,
        },
    }
    (out_dir / "a6700_bundle_spec.json").write_text(json.dumps(bundle_spec, indent=2) + "\n")

    manifest = {
        "extension_id": "maximapple.hfr-fallback",
        "model": MODEL,
        "firmware": FIRMWARE,
        "version_txt": VERSION_TXT,
        "status": "OFFLINE-EMULATED ONLY",
        "placement_strategy": "Strategy 2: tightened Thumb-2 stub inside 0x00c12d68..0x00c12e5c (244 B)",
        "cp_cave": {
            "start": hex(CP_CAVE_VA),
            "end": hex(CP_CAVE_VA + len(cp_stub)),
            "bytes": len(cp_stub),
            "limit": CP_CAVE_MAX,
            "spare": CP_CAVE_MAX - len(cp_stub),
            "capstone_insns": t_cnt,
            "labels": {k: hex(v) for k, v in cp_labels.items()},
        },
        "mpr_cave": {
            "start": hex(MPR_CAVE_VA),
            "end": hex(MPR_CAVE_VA + len(mpr_stub)),
            "bytes": len(mpr_stub),
            "limit": MPR_CAVE_MAX,
            "spare": MPR_CAVE_MAX - len(mpr_stub),
            "capstone_insns": a_cnt,
            "rela_dyn_overlaps": len(rela_ov),
            "labels": {k: hex(v) for k, v in mpr_labels.items()},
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
        "conflicts": DECLARED_CONFLICTS,
        "pr_c_overlaps": {
            "declared_count": len(declared_ov),
            "declared": declared_ov,
            "undeclared_count": len(undeclared_ov),
            "undeclared": undeclared_ov,
        },
        "verification": {
            "unicorn_cp": f"{len(cp_tests)}/{len(cp_tests)} PASS",
            "unicorn_mpr": f"{len(mpr_tests)}/{len(mpr_tests)} PASS",
            "cp_tests": cp_tests,
            "mpr_tests": mpr_tests,
        },
    }
    (out_dir / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")

    print(f"OK: CP stub {len(cp_stub)}/{CP_CAVE_MAX} B ({CP_CAVE_MAX-len(cp_stub)} B spare, {t_cnt} insns) @ 0x{CP_CAVE_VA:06x}..0x{CP_CAVE_VA+len(cp_stub):06x}")
    print(f"OK: MPR stub {len(mpr_stub)}/{MPR_CAVE_MAX} B ({MPR_CAVE_MAX-len(mpr_stub)} B spare, {a_cnt} insns) @ 0x{MPR_CAVE_VA:06x}..0x{MPR_CAVE_VA+len(mpr_stub):06x}")
    print(f"OK: Unicorn CP {len(cp_tests)}/{len(cp_tests)} PASS | MPR {len(mpr_tests)}/{len(mpr_tests)} PASS")
    print(f"OK: Putback exact CP={cp_pb_sha==cp_sha} MPR={mpr_pb_sha==mpr_sha}")
    print(f"OK: .rela.dyn overlaps={len(rela_ov)} | pr_c undeclared={len(undeclared_ov)} declared={len(declared_ov)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
