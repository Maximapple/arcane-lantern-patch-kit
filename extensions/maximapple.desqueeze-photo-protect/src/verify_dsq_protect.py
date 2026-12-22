#!/usr/bin/env python3
"""Build and offline-verify expanded maximapple.desqueeze-photo-protect (14/16 bodies).

Covers:
  - Family A (5 bodies, verbatim from pr_c):
      ILCE-6700 2.00, ZV-E1 2.02, ILCE-7CM2 2.01, ILCE-7CR 2.01, ILCE-9M3 4.00
  - Family B (7 bodies, new in-place 0-cave patches, 0 B overlap w/ pr_c & multi-ratio):
      ILCE-1 4.00, ILCE-1M2 4.00, ILCE-7SM3 5.01,
      ILME-FX3 7.02, ILME-FX3A 2.02, ILME-FX30 6.01, ZV-E10M2 1.02
  - Family B2 (1 body, new in-place 0-cave patch preserving native 4:3 M1/M2):
      ILME-FX2 1.01
  - Family C (1 body, new in-place 0-cave patch):
      ILME-FX6 6.02
  - Not present (2/16 bodies — zero VDF De-Squeeze strings in cpapp-b.bin):
      ILCE-7M4 6.02, ILCE-7RM5 4.00

Status: OFFLINE-EMULATED ONLY — not yet tested on physical hardware.
"""
import argparse
import hashlib
import json
import struct
from pathlib import Path

from capstone import Cs, CS_ARCH_ARM, CS_MODE_THUMB
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_HOOK_CODE, UC_HOOK_MEM_UNMAPPED
from unicorn import arm_const as A

CP_BASE = 0x108000
EXT_DIR = Path(__file__).resolve().parents[1]
DEFAULT_PR_C = EXT_DIR.parent if (EXT_DIR.parent / "maximapple.hdmi32").exists() else None

VERSION_TXT = {
    ("ILCE-6700", "2.00"): "32001_06.2025052401",
    ("ZV-E1",     "2.02"): "32000_08.2025101101",
    ("ILCE-7CM2", "2.01"): "32014_05.2025101101",
    ("ILCE-7CR",  "2.01"): "32013_05.2025101101",
    ("ILCE-9M3",  "4.00"): "32005_07.2025101101",
    ("ILCE-1",    "4.00"): "39185_14.2025110501",
    ("ILCE-1M2",  "4.00"): "34023_06.2025100701",
    ("ILCE-7SM3", "5.01"): "39183_16.2026041504",
    ("ILME-FX2",  "1.01"): "45002_02.2025101101",
    ("ILME-FX3",  "7.02"): "39180_21.2025122503",
    ("ILME-FX3A", "2.02"): "39181_05.2025122504",
    ("ILME-FX30", "6.01"): "31182_15.2025122501",
    ("ZV-E10M2",  "1.02"): "33002_03.2025101101",
    ("ILME-FX6",  "6.02"): "49186_18.2026091001",
}

# --- Minimal verified Thumb-2 encoder for our exact in-place dispatch blocks ---
def enc_cmp_imm8(rn, imm):
    assert 0 <= rn <= 7 and 0 <= imm <= 255
    return struct.pack("<H", 0x2800 | (rn << 8) | imm)

def enc_movs_imm8(rd, imm):
    assert 0 <= rd <= 7 and 0 <= imm <= 255
    return struct.pack("<H", 0x2000 | (rd << 8) | imm)

def enc_mov_lo(rd, rm):
    assert 0 <= rd <= 7 and 0 <= rm <= 7
    return struct.pack("<H", 0x4600 | (rm << 3) | rd)

def enc_add_sp(imm):
    assert imm % 4 == 0 and 0 <= imm <= 508
    return struct.pack("<H", 0xB000 | (imm >> 2))

def enc_nop():
    return b"\x00\xbf"

def enc_b_cond(pc, target, cond):
    diff = target - (pc + 4)
    assert diff % 2 == 0 and -256 <= diff <= 254, f"b.cond out of range: {pc:#x}->{target:#x} ({diff})"
    return struct.pack("<H", 0xD000 | (cond << 8) | ((diff >> 1) & 0xFF))

def enc_b_uncond(pc, target):
    diff = target - (pc + 4)
    assert diff % 2 == 0 and -2048 <= diff <= 2046, f"b out of range: {pc:#x}->{target:#x} ({diff})"
    return struct.pack("<H", 0xE000 | ((diff >> 1) & 0x7FF))

def enc_cbz(pc, rn, target):
    assert 0 <= rn <= 7
    diff = target - (pc + 4)
    assert diff % 2 == 0 and 0 <= diff <= 126, f"cbz out of range: {pc:#x}->{target:#x} ({diff})"
    i = (diff >> 6) & 1
    imm5 = (diff >> 1) & 0x1F
    return struct.pack("<H", 0xB100 | (i << 9) | (imm5 << 3) | rn)

def enc_movw(rd, imm16):
    # T3 encoding: 11110 i 100100 imm4 | 0 imm3 Rd imm8
    imm4 = (imm16 >> 12) & 0xF
    i = (imm16 >> 11) & 1
    imm3 = (imm16 >> 8) & 0x7
    imm8 = imm16 & 0xFF
    h1 = 0xF240 | (i << 10) | imm4
    h2 = (imm3 << 12) | (rd << 8) | imm8
    return struct.pack("<HH", h1, h2)

def enc_mov_w_imm(rd, imm32):
    # Only ThumbExpandImm cases we need: unrotated 8-bit or shifted 8-bit
    if 0 <= imm32 <= 0xFF:
        i, imm3, imm8 = 0, 0, imm32
    else:
        found = None
        for rot in range(8, 32):
            val = ((imm32 << rot) | (imm32 >> (32 - rot))) & 0xFFFFFFFF
            if 0x80 <= val <= 0xFF:
                i = (rot >> 4) & 1
                imm3 = (rot >> 1) & 7
                imm8 = ((rot & 1) << 7) | (val & 0x7F)
                found = (i, imm3, imm8)
                break
        assert found is not None, f"cannot encode mov.w imm {imm32:#x}"
        i, imm3, imm8 = found
    h1 = 0xF04F | (i << 10)
    h2 = (imm3 << 12) | (rd << 8) | imm8
    return struct.pack("<HH", h1, h2)

def enc_pop_w(mask):
    return struct.pack("<HH", 0xE8BD, mask)

def enc_bw(pc, target):
    diff = target - (pc + 4)
    assert diff % 2 == 0 and -(1 << 24) <= diff < (1 << 24)
    s = 1 if diff < 0 else 0
    i1 = (diff >> 23) & 1
    i2 = (diff >> 22) & 1
    j1 = (~(i1 ^ s)) & 1
    j2 = (~(i2 ^ s)) & 1
    imm10 = (diff >> 12) & 0x3FF
    imm11 = (diff >> 1) & 0x7FF
    h1 = 0xF000 | (s << 10) | imm10
    h2 = 0x9000 | (j1 << 13) | (j2 << 11) | imm11
    return struct.pack("<HH", h1, h2)

COND_EQ, COND_NE, COND_HI = 0, 1, 8


class Asm:
    def __init__(self, base):
        self.base = base
        self.items = []  # (kind, args)
        self.labels = {}

    def cur_est(self):
        return self.base + sum(it[0] for it in self.items)

    def label(self, name):
        self.labels[name] = self.cur_est()

    def raw(self, b):
        self.items.append((len(b), lambda pc, b=b: b))

    def ins(self, size, fn):
        self.items.append((size, fn))

    def build(self, max_len=None):
        out = bytearray()
        pc = self.base
        for sz, fn in self.items:
            b = fn(pc)
            assert len(b) == sz, f"size mismatch at {pc:#x}: {len(b)} != {sz}"
            out += b
            pc += sz
        if max_len is not None:
            assert len(out) <= max_len, f"patch overflow: {len(out)} > {max_len}"
            while len(out) < max_len:
                out += enc_nop()
        return bytes(out)


def find_cp(fw_root: Path, sub: str) -> Path:
    for rel in ("0700_part_image/dev/nflasha8/cpapp-b.bin", "0700_part_image/dev/nflasha8_unpacked/cpapp-b.bin"):
        p = fw_root / sub / rel
        if p.exists():
            return p
    raise FileNotFoundError(sub)


def build_fam_b_std(tbb_va, zero_va, calc_va, rfn_va, m1_169, m2_169, m3_169, m3_179_num, m3_179_den):
    """For ILCE-1, ILCE-7SM3, ILME-FX3, ILME-FX3A, ILME-FX30, ZV-E10M2.

    Leaves M4 default (tbb_va-6..tbb_va), tbb [pc,r0] (tbb_va..tbb_va+4),
    M1_169, M2_169, and M3_169 COMPLETELY UNTOUCHED!
    0 B overlap with hdmi32 (even on ILCE-7SM3!) and desqueeze-multi-ratio!
    """
    tbl_va = tbb_va + 4
    disp_va = tbb_va + 8
    l169_01_va = zero_va + 16
    assert (disp_va - tbl_va) == 4  # tbb offset = 2 -> disp_va

    a = Asm(disp_va)
    # 0: aspect guard (8B)
    a.ins(2, lambda pc: enc_cmp_imm8(6, 2))
    a.ins(2, lambda pc: enc_b_cond(pc, a.labels["L_169"], COND_EQ))
    a.ins(2, lambda pc: enc_cmp_imm8(6, 5))
    a.ins(2, lambda pc: enc_b_cond(pc, zero_va, COND_NE))
    # 8: L_179 (r6 == 5)
    a.ins(2, lambda pc: enc_cmp_imm8(0, 2))
    a.ins(2, lambda pc: enc_b_cond(pc, calc_va, COND_HI))       # mode 4 (r0==3) -> CALC (default 3/8)
    a.ins(2, lambda pc: enc_b_cond(pc, a.labels["M3_179"], COND_EQ))  # mode 3 (r0==2)
    a.ins(2, lambda pc: enc_cbz(pc, 0, a.labels["M1_179"]))     # mode 1 (r0==0)
    # M2_179 (fallthrough, r0 == 1): 45/128 (8B)
    a.ins(4, lambda pc: enc_mov_w_imm(10, 0x2d))
    a.ins(2, lambda pc: enc_movs_imm8(5, 0x80))
    a.ins(2, lambda pc: enc_b_uncond(pc, calc_va))
    # M3_179: (m3_179_num / m3_179_den) (10B)
    a.label("M3_179")
    a.ins(4, lambda pc: enc_mov_w_imm(10, m3_179_num))
    a.ins(4, lambda pc: enc_mov_w_imm(5, m3_179_den))
    a.ins(2, lambda pc: enc_b_uncond(pc, calc_va))
    # M1_179: 0x2a3 / 0x680 (10B)
    a.label("M1_179")
    a.ins(4, lambda pc: enc_movw(10, 0x2a3))
    a.ins(4, lambda pc: enc_mov_w_imm(5, 0x680))
    a.ins(2, lambda pc: enc_b_uncond(pc, calc_va))
    # L_169 (r6 == 2): 8B fits right before zero_va (total 52/52B)!
    a.label("L_169")
    a.ins(2, lambda pc: enc_cmp_imm8(0, 2))
    a.ins(2, lambda pc: enc_b_cond(pc, calc_va, COND_HI))       # mode 4 -> CALC (default 3/8)
    a.ins(2, lambda pc: enc_b_cond(pc, m3_169, COND_EQ))        # mode 3 -> untouched M3_169
    a.ins(2, lambda pc: enc_b_uncond(pc, l169_01_va))           # mode 1/2 -> stub at zero_va+16
    disp_bytes = a.build(max_len=zero_va - disp_va)

    # Tail-call RATIO_FN at zero_va (16B) + L_169_01 stub (4B) + nop (2B) = 22B
    z = Asm(zero_va)
    z.ins(2, lambda pc: enc_mov_lo(1, 4))          # mov r1, r4
    z.ins(2, lambda pc: enc_mov_lo(3, 6))          # mov r3, r6
    z.ins(4, lambda pc: enc_pop_w(0x0700))         # pop.w {r8, sb, sl}
    z.ins(4, lambda pc: enc_pop_w(0x40F0))         # pop.w {r4, r5, r6, r7, lr}
    z.ins(4, lambda pc: enc_bw(pc, rfn_va))        # b.w RATIO_FN
    z.ins(2, lambda pc: enc_cbz(pc, 0, m1_169))    # mode 1 -> untouched M1_169
    z.ins(2, lambda pc: enc_b_uncond(pc, m2_169))  # mode 2 -> untouched M2_169
    tail_bytes = z.build(max_len=20)

    return [(tbl_va, b"\x02\x02\x02\x02"), (disp_va, disp_bytes), (zero_va, tail_bytes)]


def build_a1m2(tbb_va, zero_va, calc_va, rfn_va, m1_169, m2_169):
    """ILCE-1M2 4.00: modes 1 (1.3x), 2 (1.5x), 3 (5/12), 4 (3/8).

    Leaves M3 default (5/12), M1_169 (0x1faeee), and M2_169 (0x1faee6) UNTOUCHED!
    """
    m34_va = zero_va + 16
    a = Asm(tbb_va)
    a.ins(2, lambda pc: enc_cmp_imm8(6, 2))
    a.ins(2, lambda pc: enc_b_cond(pc, a.labels["L_169"], COND_EQ))
    a.ins(2, lambda pc: enc_cmp_imm8(6, 5))
    a.ins(2, lambda pc: enc_b_cond(pc, zero_va, COND_NE))
    # L_179 (r6 == 5)
    a.ins(2, lambda pc: enc_cmp_imm8(0, 1))
    a.ins(2, lambda pc: enc_b_cond(pc, m34_va, COND_HI))        # mode 3/4 -> M34 stub in zero_tail
    a.ins(2, lambda pc: enc_b_cond(pc, a.labels["M2_179"], COND_EQ))
    # M1_179 (r0 == 0)
    a.ins(4, lambda pc: enc_movw(10, 0x2a3))
    a.ins(4, lambda pc: enc_mov_w_imm(5, 0x680))
    a.ins(2, lambda pc: enc_b_uncond(pc, calc_va))
    # M2_179 (r0 == 1)
    a.label("M2_179")
    a.ins(4, lambda pc: enc_mov_w_imm(10, 0x2d))
    a.ins(2, lambda pc: enc_movs_imm8(5, 0x80))
    a.ins(2, lambda pc: enc_b_uncond(pc, calc_va))
    # L_169 (r6 == 2)
    a.label("L_169")
    a.ins(2, lambda pc: enc_cmp_imm8(0, 1))
    a.ins(2, lambda pc: enc_b_cond(pc, m34_va, COND_HI))        # mode 3/4 -> M34 stub in zero_tail
    a.ins(2, lambda pc: enc_cbz(pc, 0, m1_169))                 # mode 1 -> untouched M1_169
    a.ins(2, lambda pc: enc_b_uncond(pc, m2_169))               # mode 2 -> untouched M2_169
    disp_bytes = a.build(max_len=zero_va - tbb_va)

    z = Asm(zero_va)
    z.ins(2, lambda pc: enc_mov_lo(1, 4))
    z.ins(2, lambda pc: enc_mov_lo(3, 6))
    z.ins(4, lambda pc: enc_pop_w(0x0700))         # pop.w {r8, sb, sl}
    z.ins(4, lambda pc: enc_pop_w(0x40F0))         # pop.w {r4-r7, lr}
    z.ins(4, lambda pc: enc_bw(pc, rfn_va))
    # M34 stub (6B at zero_va+16): mode 4 -> 3/8 (m2_169), mode 3 -> 5/12 (calc_va)
    z.ins(2, lambda pc: enc_cmp_imm8(0, 3))
    z.ins(2, lambda pc: enc_b_cond(pc, m2_169, COND_EQ))
    z.ins(2, lambda pc: enc_b_uncond(pc, calc_va))
    tail_bytes = z.build(max_len=22)

    return [(tbb_va, disp_bytes), (zero_va, tail_bytes)]


def enc_cbnz(pc, rn, target):
    assert 0 <= rn <= 7
    diff = target - (pc + 4)
    assert diff % 2 == 0 and 0 <= diff <= 126, f"cbnz out of range: {pc:#x}->{target:#x} ({diff})"
    i = (diff >> 6) & 1
    imm5 = (diff >> 1) & 0x1F
    return struct.pack("<H", 0xB900 | (i << 9) | (imm5 << 3) | rn)


def build_fx2(disp_va, zero_va, calc_va, rfn_va):
    """ILME-FX2 1.01: 5 modes (1=1.3x, 2=1.5x, 3=1.65x, 4=5/12, 5=3/8 crop).

    EXACT 78/78B dispatch (0x1fa0ee..0x1fa13b) + 22/22B ZERO_RECT (18B tail-call + 4B stub).
    Leaves 0x1fa0e6..0x1fa0ed (M4 default 5/12) AND 0x1fa152..0x1fa173 (mode 1/2/3 loads)
    COMPLETELY UNTOUCHED! Preserves native FX2 4:3 (aspect=0) on modes 1 & 2, and
    protects photo aspects (3:2=1, 1:1=3) on ALL 5 modes plus 4:3=0 on modes 3/4/5!
    """
    m1_43 = 0x1fa158
    m1_169 = 0x1fa162
    m2_43 = 0x1fa16c
    m3_169 = 0x1fa152
    l43_0_va = zero_va + 18

    a = Asm(disp_va)
    # 0: aspect guard (8B)
    a.ins(2, lambda pc: enc_cmp_imm8(6, 2))
    a.ins(2, lambda pc: enc_b_cond(pc, a.labels["OK"], COND_EQ))
    a.ins(2, lambda pc: enc_cmp_imm8(6, 5))
    a.ins(2, lambda pc: enc_b_cond(pc, a.labels["L_0"], COND_NE))
    # 8: OK (r6 is 2 or 5) — share M4/M5 checks across both 16:9 & 17:9 (6B)
    a.label("OK")
    a.ins(2, lambda pc: enc_cmp_imm8(0, 3))
    a.ins(2, lambda pc: enc_b_cond(pc, calc_va, COND_EQ))        # mode 4 -> default 5/12
    a.ins(2, lambda pc: enc_b_cond(pc, a.labels["M25"], COND_HI)) # mode 5 -> 3/8
    # 14: now r0 in {0, 1, 2} (4B)
    a.ins(2, lambda pc: enc_cmp_imm8(6, 2))
    a.ins(2, lambda pc: enc_b_cond(pc, a.labels["L_169"], COND_EQ))
    # 18: L_179 (r6 == 5, r0 in {0, 1, 2}) (6B)
    a.ins(2, lambda pc: enc_cbz(pc, 0, a.labels["M1_179"]))
    a.ins(2, lambda pc: enc_cmp_imm8(0, 1))
    a.ins(2, lambda pc: enc_b_cond(pc, a.labels["M2_179"], COND_EQ))
    # 24: M3_179 (fallthrough, r0 == 2): 0xe1 / 0x2c0 (10B)
    a.ins(4, lambda pc: enc_mov_w_imm(9, 0x2c0))
    a.ins(4, lambda pc: enc_mov_w_imm(10, 0xe1))
    a.ins(2, lambda pc: enc_b_uncond(pc, calc_va))
    # 34: M1_179: 0x680 / 0x2a3 (10B)
    a.label("M1_179")
    a.ins(4, lambda pc: enc_mov_w_imm(9, 0x680))
    a.ins(4, lambda pc: enc_movw(10, 0x2a3))
    a.ins(2, lambda pc: enc_b_uncond(pc, calc_va))
    # 44: M2_179: 0x80 / 0x2d (10B)
    a.label("M2_179")
    a.ins(4, lambda pc: enc_mov_w_imm(9, 0x80))
    a.ins(4, lambda pc: enc_mov_w_imm(10, 0x2d))
    a.ins(2, lambda pc: enc_b_uncond(pc, calc_va))
    # 54: L_0: r6 != 2 && r6 != 5 (8B)
    a.label("L_0")
    a.ins(2, lambda pc: enc_cbnz(pc, 6, zero_va))
    a.ins(2, lambda pc: enc_cmp_imm8(0, 1))
    a.ins(2, lambda pc: enc_b_cond(pc, m2_43, COND_EQ))
    a.ins(2, lambda pc: enc_b_uncond(pc, l43_0_va))
    # 62: L_169 (r6 == 2, r0 in {0, 1, 2}) (6B) — r0==1 falls through to M25!
    a.label("L_169")
    a.ins(2, lambda pc: enc_cbz(pc, 0, m1_169))
    a.ins(2, lambda pc: enc_cmp_imm8(0, 2))
    a.ins(2, lambda pc: enc_b_cond(pc, m3_169, COND_EQ))
    # 68: M25: 3/8 (10B) -> total 78 / 78 bytes!
    a.label("M25")
    a.ins(4, lambda pc: enc_mov_w_imm(9, 8))
    a.ins(4, lambda pc: enc_mov_w_imm(10, 3))
    a.ins(2, lambda pc: enc_b_uncond(pc, calc_va))
    disp_bytes = a.build(max_len=zero_va - disp_va)

    z = Asm(zero_va)
    z.ins(2, lambda pc: enc_add_sp(0xc))           # add sp, #0xc
    z.ins(2, lambda pc: enc_mov_lo(1, 4))          # mov r1, r4
    z.ins(2, lambda pc: enc_mov_lo(3, 6))          # mov r3, r6
    z.ins(4, lambda pc: enc_pop_w(0x0F00))         # pop.w {r8, sb, sl, fp}
    z.ins(4, lambda pc: enc_pop_w(0x40F0))         # pop.w {r4-r7, lr}
    z.ins(4, lambda pc: enc_bw(pc, rfn_va))        # b.w 0x1fa328
    # l43_0 stub (4B): if r0==0 -> m1_43, else ZERO_RECT!
    z.ins(2, lambda pc: enc_cbz(pc, 0, m1_43))
    z.ins(2, lambda pc: enc_b_uncond(pc, zero_va))
    tail_bytes = z.build(max_len=22)

    return [(disp_va, disp_bytes), (zero_va, tail_bytes)]


def build_fx6(disp_va, zero_va, calc_va, rfn_va, m1_169, m2_169):
    """ILME-FX6 6.02: 3 modes (1=1.3x, 2=1.5x, 4=2.0x crop).

    Fits EXACTLY in 46B (0x60b310..0x60b33d) + 18B tail-call (0x60b33e..0x60b34f).
    Leaves 0x60b354 (M2_169/M4: 3/8) and 0x60b35c (M1_169: 45/104) UNTOUCHED!
    """
    a = Asm(disp_va)
    a.ins(2, lambda pc: enc_cmp_imm8(6, 2))
    a.ins(2, lambda pc: enc_b_cond(pc, a.labels["OK"], COND_EQ))
    a.ins(2, lambda pc: enc_cmp_imm8(6, 5))
    a.ins(2, lambda pc: enc_b_cond(pc, zero_va, COND_NE))
    a.label("OK")
    a.ins(2, lambda pc: enc_cmp_imm8(0, 4))
    a.ins(2, lambda pc: enc_b_cond(pc, m2_169, COND_EQ))        # mode 4 -> 3/8
    a.ins(2, lambda pc: enc_cmp_imm8(0, 2))
    a.ins(2, lambda pc: enc_b_cond(pc, a.labels["L_M2"], COND_EQ))
    a.ins(2, lambda pc: enc_cmp_imm8(0, 1))
    a.ins(2, lambda pc: enc_b_cond(pc, zero_va, COND_NE))
    # mode 1
    a.ins(2, lambda pc: enc_cmp_imm8(6, 2))
    a.ins(2, lambda pc: enc_b_cond(pc, m1_169, COND_EQ))
    a.ins(4, lambda pc: enc_movw(10, 0x2a3))
    a.ins(4, lambda pc: enc_mov_w_imm(6, 0x680))
    a.ins(2, lambda pc: enc_b_uncond(pc, calc_va))
    # mode 2
    a.label("L_M2")
    a.ins(2, lambda pc: enc_cmp_imm8(6, 2))
    a.ins(2, lambda pc: enc_b_cond(pc, m2_169, COND_EQ))
    a.ins(4, lambda pc: enc_mov_w_imm(10, 0x2d))
    a.ins(2, lambda pc: enc_movs_imm8(6, 0x80))
    a.ins(2, lambda pc: enc_b_uncond(pc, calc_va))
    disp_bytes = a.build(max_len=zero_va - disp_va)

    z = Asm(zero_va)
    z.ins(2, lambda pc: enc_add_sp(0x4))           # add sp, #4
    z.ins(2, lambda pc: enc_mov_lo(1, 4))          # mov r1, r4
    z.ins(2, lambda pc: enc_mov_lo(3, 6))          # mov r3, r6
    z.ins(4, lambda pc: enc_pop_w(0x0F00))         # pop.w {r8, sb, sl, fp}
    z.ins(4, lambda pc: enc_pop_w(0x40F0))         # pop.w {r4-r7, lr}
    z.ins(4, lambda pc: enc_bw(pc, rfn_va))        # b.w 0x1db32c
    tail_bytes = z.build(max_len=18)

    return [(disp_va, disp_bytes), (zero_va, tail_bytes)]


def emu_dsq_dispatch(cp_bytes: bytes, entry_va: int, mode: int, aspect: int,
                     w: int, h: int, fit: int, oid: int, vtbl_dsq_off: int,
                     vtbl_6a8_off: int, extra_stack=(), stop_at=()):
    """Fresh Unicorn ARM Thumb-2 instance executing DSQ_CALC end-to-end with stubbed vtable!"""
    uc = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
    uc.mem_map(0x100000, 0x1600000)
    uc.mem_map(0x2000000, 0x100000)
    uc.mem_write(CP_BASE, cp_bytes)

    RET = 0x20F0000
    STK = 0x20E0000
    CTX = 0x2010000
    OUT = 0x2020000
    VTBL = 0x2030000
    STUB_DSQ = 0x2040000
    STUB_FMT = 0x2040100
    MODE_BUF = 0x2050000

    uc.mem_write(MODE_BUF, bytes([mode, 1, 0, 0]))
    uc.mem_write(CTX, struct.pack("<I", VTBL))
    uc.mem_write(VTBL + vtbl_dsq_off, struct.pack("<I", STUB_DSQ | 1))
    uc.mem_write(VTBL + vtbl_6a8_off, struct.pack("<I", STUB_FMT | 1))
    uc.mem_write(OUT, b"\xAA" * 8)

    events = []
    unmapped = []
    uc.hook_add(UC_HOOK_MEM_UNMAPPED, lambda u, acc, ad, sz, v, _: (unmapped.append((hex(ad), hex(u.reg_read(A.UC_ARM_REG_PC)))), False)[1])

    def s_dsq(u, ad, sz, _):
        u.reg_write(A.UC_ARM_REG_R0, MODE_BUF)
        u.reg_write(A.UC_ARM_REG_PC, u.reg_read(A.UC_ARM_REG_LR))

    def s_fmt(u, ad, sz, _):
        u.reg_write(A.UC_ARM_REG_R0, 0)
        u.reg_write(A.UC_ARM_REG_R1, 0)
        u.reg_write(A.UC_ARM_REG_PC, u.reg_read(A.UC_ARM_REG_LR))

    uc.hook_add(UC_HOOK_CODE, s_dsq, begin=STUB_DSQ, end=STUB_DSQ)
    uc.hook_add(UC_HOOK_CODE, s_fmt, begin=STUB_FMT, end=STUB_FMT)

    for tag, va in stop_at:
        def mk(t):
            return lambda u, ad, sz, _: (events.append(t), u.emu_stop())
        uc.hook_add(UC_HOOK_CODE, mk(tag), begin=va, end=va)

    sp = STK
    stack_vals = [fit, 0, OUT, CTX, oid] + list(extra_stack)
    for i, v in enumerate(stack_vals):
        uc.mem_write(sp + 4 * i, struct.pack("<I", v & 0xFFFFFFFF))

    uc.reg_write(A.UC_ARM_REG_R0, 0)
    uc.reg_write(A.UC_ARM_REG_R1, (w & 0xFFFF) | ((h & 0xFFFF) << 16))
    uc.reg_write(A.UC_ARM_REG_R2, 1)  # panel
    uc.reg_write(A.UC_ARM_REG_R3, aspect)
    uc.reg_write(A.UC_ARM_REG_SP, sp)
    uc.reg_write(A.UC_ARM_REG_LR, RET | 1)

    uc.emu_start(entry_va | 1, RET, count=5000)
    assert not unmapped, f"Unmapped access at mode={mode} aspect={aspect}: {unmapped}"
    rect = list(struct.unpack("<4H", bytes(uc.mem_read(OUT, 8))))
    return events[0] if events else "RET", rect


def emu_fx6_full(cp_bytes: bytes, entry_va: int, mode: int, aspect: int,
                 w: int, h: int, fit: int, oid: int, stop_at=()):
    """FX6 DSQ_CALC has (r0, r1=w|h<<16, r2=pc, r3=aspect, [sp]=fit, [sp+4]=out, [sp+8]=ctx, [sp+12]=oid)."""
    uc = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
    uc.mem_map(0x100000, 0x1600000)
    uc.mem_map(0x2000000, 0x100000)
    uc.mem_write(CP_BASE, cp_bytes)

    RET, STK, CTX, OUT, VTBL = 0x20F0000, 0x20E0000, 0x2010000, 0x2020000, 0x2030000
    STUB_DSQ, STUB_FMT, MODE_BUF = 0x2040000, 0x2040100, 0x2050000
    uc.mem_write(MODE_BUF, bytes([mode, 1, 0, 0]))
    uc.mem_write(CTX, struct.pack("<I", VTBL))
    uc.mem_write(VTBL + 0x708, struct.pack("<I", STUB_DSQ | 1))
    uc.mem_write(VTBL + 0x658, struct.pack("<I", STUB_FMT | 1))
    uc.mem_write(OUT, b"\xAA" * 8)

    events, unmapped = [], []
    uc.hook_add(UC_HOOK_MEM_UNMAPPED, lambda u, acc, ad, sz, v, _: (unmapped.append((hex(ad), hex(u.reg_read(A.UC_ARM_REG_PC)))), False)[1])
    uc.hook_add(UC_HOOK_CODE, lambda u, ad, sz, _: (u.reg_write(A.UC_ARM_REG_R0, MODE_BUF), u.reg_write(A.UC_ARM_REG_PC, u.reg_read(A.UC_ARM_REG_LR))), begin=STUB_DSQ, end=STUB_DSQ)
    uc.hook_add(UC_HOOK_CODE, lambda u, ad, sz, _: (u.reg_write(A.UC_ARM_REG_R0, 0), u.reg_write(A.UC_ARM_REG_PC, u.reg_read(A.UC_ARM_REG_LR))), begin=STUB_FMT, end=STUB_FMT)
    for tag, va in stop_at:
        uc.hook_add(UC_HOOK_CODE, lambda u, ad, sz, _, t=tag: (events.append(t), u.emu_stop()), begin=va, end=va)

    for i, v in enumerate([fit, OUT, CTX, oid]):
        uc.mem_write(STK + 4 * i, struct.pack("<I", v & 0xFFFFFFFF))
    uc.reg_write(A.UC_ARM_REG_R0, 0)
    uc.reg_write(A.UC_ARM_REG_R1, (w & 0xFFFF) | ((h & 0xFFFF) << 16))
    uc.reg_write(A.UC_ARM_REG_R2, 1)
    uc.reg_write(A.UC_ARM_REG_R3, aspect)
    uc.reg_write(A.UC_ARM_REG_SP, STK)
    uc.reg_write(A.UC_ARM_REG_LR, RET | 1)
    uc.emu_start(entry_va | 1, RET, count=5000)
    assert not unmapped, f"FX6 unmapped mode={mode} aspect={aspect}: {unmapped}"
    return events[0] if events else "RET", list(struct.unpack("<4H", bytes(uc.mem_read(OUT, 8))))


def emu_fam_b_no_extra(cp_bytes: bytes, entry_va: int, mode: int, aspect: int,
                       w: int, h: int, fit: int, oid: int, vtbl_dsq_off: int,
                       vtbl_6a8_off: int, stop_at=()):
    """FX3 / FX3A / FX30 have 4-word stack: [sp]=fit, [sp+4]=out, [sp+8]=ctx, [sp+12]=oid."""
    uc = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
    uc.mem_map(0x100000, 0x1600000)
    uc.mem_map(0x2000000, 0x100000)
    uc.mem_write(CP_BASE, cp_bytes)

    RET, STK, CTX, OUT, VTBL = 0x20F0000, 0x20E0000, 0x2010000, 0x2020000, 0x2030000
    STUB_DSQ, STUB_FMT, MODE_BUF = 0x2040000, 0x2040100, 0x2050000
    uc.mem_write(MODE_BUF, bytes([mode, 1, 0, 0]))
    uc.mem_write(CTX, struct.pack("<I", VTBL))
    uc.mem_write(VTBL + vtbl_dsq_off, struct.pack("<I", STUB_DSQ | 1))
    uc.mem_write(VTBL + vtbl_6a8_off, struct.pack("<I", STUB_FMT | 1))
    uc.mem_write(OUT, b"\xAA" * 8)

    events, unmapped = [], []
    uc.hook_add(UC_HOOK_MEM_UNMAPPED, lambda u, acc, ad, sz, v, _: (unmapped.append((hex(ad), hex(u.reg_read(A.UC_ARM_REG_PC)))), False)[1])
    uc.hook_add(UC_HOOK_CODE, lambda u, ad, sz, _: (u.reg_write(A.UC_ARM_REG_R0, MODE_BUF), u.reg_write(A.UC_ARM_REG_PC, u.reg_read(A.UC_ARM_REG_LR))), begin=STUB_DSQ, end=STUB_DSQ)
    uc.hook_add(UC_HOOK_CODE, lambda u, ad, sz, _: (u.reg_write(A.UC_ARM_REG_R0, 0), u.reg_write(A.UC_ARM_REG_PC, u.reg_read(A.UC_ARM_REG_LR))), begin=STUB_FMT, end=STUB_FMT)
    for tag, va in stop_at:
        uc.hook_add(UC_HOOK_CODE, lambda u, ad, sz, _, t=tag: (events.append(t), u.emu_stop()), begin=va, end=va)

    for i, v in enumerate([fit, OUT, CTX, oid]):
        uc.mem_write(STK + 4 * i, struct.pack("<I", v & 0xFFFFFFFF))
    uc.reg_write(A.UC_ARM_REG_R0, 0)
    uc.reg_write(A.UC_ARM_REG_R1, (w & 0xFFFF) | ((h & 0xFFFF) << 16))
    uc.reg_write(A.UC_ARM_REG_R2, 1)
    uc.reg_write(A.UC_ARM_REG_R3, aspect)
    uc.reg_write(A.UC_ARM_REG_SP, STK)
    uc.reg_write(A.UC_ARM_REG_LR, RET | 1)
    uc.emu_start(entry_va | 1, RET, count=5000)
    assert not unmapped, f"Unmapped mode={mode} aspect={aspect}: {unmapped}"
    return events[0] if events else "RET", list(struct.unpack("<4H", bytes(uc.mem_read(OUT, 8))))


def expected_rect(w, h, num, den):
    oh = ((w * num + 2 * den) // den) & 0xFFFC
    oy = (h - oh) // 2
    return [0, oy, w, oh]


def check_pr_c_overlap(model, fw, writes, pr_c_ext: Path = None):
    if pr_c_ext is None or not pr_c_ext.exists():
        return []
    overlaps = []
    for tf in sorted(pr_c_ext.glob("*/targets/*.json")):
        if tf.parents[1].name == "maximapple.desqueeze-photo-protect":
            continue
        if tf.name != f"{model}_{fw}.json":
            continue
        d = json.loads(tf.read_text())
        for mod in d.get("modules", []):
            for op in mod.get("ops", []):
                if op.get("space") != "cp" or op["op"] not in ("write", "load"):
                    continue
                ha = int(op["addr"], 16)
                raw = op.get("new", op.get("blob", ""))
                if isinstance(raw, dict):
                    opt_id = raw.get("option")
                    vals = d.get("values", {}).get(opt_id, {}) if opt_id else {}
                    ln = max((len(bytes.fromhex(v)) for v in vals.values()), default=0)
                else:
                    ln = len(bytes.fromhex(raw))
                hb = ha + ln
                for wa, wb in writes:
                    if wa < hb and ha < wb:
                        overlaps.append((tf.parents[1].name, hex(wa), hex(wb), hex(ha), hex(hb)))
    return overlaps


def make_target_json(model, fw, cp, patch_chunks):
    ops = []
    for va, new_b in patch_chunks:
        old_b = cp[va - CP_BASE : va - CP_BASE + len(new_b)]
        ops.append({"op": "guard", "space": "cp", "addr": hex(va), "bytes": old_b.hex()})
    for va, new_b in patch_chunks:
        old_b = cp[va - CP_BASE : va - CP_BASE + len(new_b)]
        ops.append({"op": "write", "space": "cp", "addr": hex(va), "old": old_b.hex(), "new": new_b.hex()})
    return {
        "$schema": "../../../schemas/alext-target.schema.json",
        "model": model,
        "firmware": fw,
        "version_txt": VERSION_TXT[(model, fw)],
        "core_api_min": 4,
        "modules": [{"name": "desqueeze_photo_protect", "kind": "patchset", "ops": ops}],
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--fw-root", type=Path, required=True)
    ap.add_argument("--pr-c-ext", type=Path, default=DEFAULT_PR_C, help="Optional extensions dir for overlap checks")
    ap.add_argument("--build", action="store_true", help="Regenerate staged target JSONs incrementally")
    args = ap.parse_args()
    pr_c_ext = args.pr_c_ext

    tdir = EXT_DIR / "targets"
    tdir.mkdir(parents=True, exist_ok=True)
    results = []

    # --- Family A (5 bodies — exact copies from pr_c) ---
    FAM_A = [
        ("ILCE-6700", "2.00", "a6700_200", 0x6ba392, 0x6ba3b0, 0x6ba3ca, 0x1f6170, 0x778),
        ("ZV-E1",     "2.02", "zve1_202",  0x6ba80a, 0x6ba828, 0x6ba842, 0x1f5e5c, 0x778),
        ("ILCE-7CM2", "2.01", "a7c2_201",  0x6ce33e, 0x6ce35c, 0x6ce376, 0x1f9120, 0x778),
        ("ILCE-7CR",  "2.01", "a7cr_201",  0x6ce556, 0x6ce574, 0x6ce58e, 0x1f9140, 0x778),
        ("ILCE-9M3",  "4.00", "a9m3_400",  0x7255ae, 0x7255cc, 0x7255e6, 0x1fb84c, 0x790),
    ]
    for model, fw, sub, entry, gva, fva, rfn, v_dsq in FAM_A:
        cp = find_cp(args.fw_root, sub).read_bytes()
        sha = hashlib.sha256(cp).hexdigest()
        src_tf = (pr_c_ext / "maximapple.desqueeze-photo-protect" / "targets" / f"{model}_{fw}.json") if pr_c_ext and (pr_c_ext / "maximapple.desqueeze-photo-protect" / "targets" / f"{model}_{fw}.json").exists() else (tdir / f"{model}_{fw}.json")
        tj = json.loads(src_tf.read_text())
        if args.build:
            (tdir / f"{model}_{fw}.json").write_text(json.dumps(tj, indent=2) + "\n")
        patched = bytearray(cp)
        writes = []
        for op in tj["modules"][0]["ops"]:
            va = int(op["addr"], 16)
            if op["op"] == "guard":
                exp = bytes.fromhex(op["bytes"])
                assert cp[va - CP_BASE : va - CP_BASE + len(exp)] == exp
            elif op["op"] == "write":
                old, new = bytes.fromhex(op["old"]), bytes.fromhex(op["new"])
                assert bytes(patched[va - CP_BASE : va - CP_BASE + len(old)]) == old
                patched[va - CP_BASE : va - CP_BASE + len(new)] = new
                writes.append((va, va + len(new)))
        # Putback round-trip
        pb = bytearray(patched)
        for op in tj["modules"][0]["ops"]:
            if op["op"] == "write":
                va = int(op["addr"], 16)
                old = bytes.fromhex(op["old"])
                pb[va - CP_BASE : va - CP_BASE + len(old)] = old
        assert hashlib.sha256(pb).hexdigest() == sha
        ov = check_pr_c_overlap(model, fw, writes, pr_c_ext)
        assert not ov, f"Overlap on {model}: {ov}"
        # Fresh Unicorn per state (stock + patched)
        for m in (1, 2):
            for asp in (0, 1, 2, 3, 5):
                st_ev, _ = emu_dsq_dispatch(cp, entry, m, asp, 720, 480, 3, 1, v_dsq, 0x6a8,
                                            stop_at=[("M2_CROP", gva+0x30), ("M1_FULL", gva+0x38), ("ZERO_RECT", fva), ("RATIO_FN", rfn)])
                pt_ev, _ = emu_dsq_dispatch(bytes(patched), entry, m, asp, 720, 480, 3, 1, v_dsq, 0x6a8,
                                            stop_at=[("M2_CROP", gva+0x30), ("M1_FULL", gva+0x38), ("RATIO_FN", rfn)])
                if m == 2 and asp in (0, 1, 3):
                    assert st_ev == "M2_CROP" and pt_ev == "RATIO_FN", (model, m, asp, st_ev, pt_ev)
                elif m == 1 and asp in (0, 1, 3):
                    assert st_ev == "ZERO_RECT" and pt_ev == "RATIO_FN", (model, m, asp, st_ev, pt_ev)
                elif m == 2:
                    assert pt_ev == "M2_CROP"
                else:
                    assert pt_ev == "M1_FULL"
        results.append({"model": model, "fw": fw, "family": "A", "sha16": sha[:16], "bytes": sum(b-a for a,b in writes), "overlap": 0, "status": "emulated", "note": "5-body base (existing pr_c); M1 DCI 17:9 routes to M1_FULL"})
        print(f"PASS [FamA] {model:10s} {fw} sha={sha[:16]} bytes={sum(b-a for a,b in writes)} ov=0")

    # --- Family B std (6 bodies: A1, A7S3, FX3, FX3A, FX30, ZVE10M2) ---
    FAM_B = [
        ("ILCE-1",    "4.00", "a1_400",      0x1e5928, 0x1e5956, 0x1e5992, 0x1e59be, 0x1e5a3c, 0x1e59a8, 0x1e59b0, 0x1e59b8, 0x4b, 0x100, 0x798, 0x6c8, True),
        ("ILCE-7SM3", "5.01", "a7s3_501",    0x1e4e50, 0x1e4e7e, 0x1e4eba, 0x1e4ee6, 0x1e4f64, 0x1e4ed0, 0x1e4ed8, 0x1e4ee0, 0x4b, 0x100, 0x798, 0x6c8, True),
        ("ZV-E10M2",  "1.02", "zve10m2_102", 0x1e0624, 0x1e0652, 0x1e068e, 0x1e06ba, 0x1e0738, 0x1e06a4, 0x1e06ac, 0x1e06b4, 0x4b, 0x100, 0x798, 0x6c8, True),
        ("ILME-FX3",  "7.02", "fx3_702",     0x1df680, 0x1df6ae, 0x1df6ea, 0x1df716, 0x1df794, 0x1df700, 0x1df708, 0x1df710, 0xe1, 0x2c0, 0x758, 0x698, False),
        ("ILME-FX3A", "2.02", "fx3a_202",    0x1df680, 0x1df6ae, 0x1df6ea, 0x1df716, 0x1df794, 0x1df700, 0x1df708, 0x1df710, 0xe1, 0x2c0, 0x758, 0x698, False),
        ("ILME-FX30", "6.01", "fx30_601",    0x1e2f10, 0x1e2f3e, 0x1e2f7a, 0x1e2fa6, 0x1e3024, 0x1e2f90, 0x1e2f98, 0x1e2fa0, 0xe1, 0x2c0, 0x758, 0x698, False),
    ]
    for (model, fw, sub, entry, tbb_va, zero_va, calc_va, rfn_va,
         m1_169, m2_169, m3_169, m3_179_n, m3_179_d, v_dsq, v_fmt, has_flags_arg) in FAM_B:
        cp = find_cp(args.fw_root, sub).read_bytes()
        sha = hashlib.sha256(cp).hexdigest()
        chunks = build_fam_b_std(tbb_va, zero_va, calc_va, rfn_va, m1_169, m2_169, m3_169, m3_179_n, m3_179_d)
        tj = make_target_json(model, fw, cp, chunks)
        if args.build:
            (tdir / f"{model}_{fw}.json").write_text(json.dumps(tj, indent=2) + "\n")
        else:
            tj = json.loads((tdir / f"{model}_{fw}.json").read_text())
        patched = bytearray(cp)
        writes = []
        for op in tj["modules"][0]["ops"]:
            if op["op"] == "write":
                va = int(op["addr"], 16)
                old, new = bytes.fromhex(op["old"]), bytes.fromhex(op["new"])
                assert bytes(patched[va - CP_BASE : va - CP_BASE + len(old)]) == old
                patched[va - CP_BASE : va - CP_BASE + len(new)] = new
                writes.append((va, va + len(new)))
        pb = bytearray(patched)
        for va, new in chunks:
            pb[va - CP_BASE : va - CP_BASE + len(new)] = cp[va - CP_BASE : va - CP_BASE + len(new)]
        assert hashlib.sha256(pb).hexdigest() == sha
        ov = check_pr_c_overlap(model, fw, writes, pr_c_ext)
        assert not ov, f"Overlap on {model}: {ov}"

        emu_fn = emu_dsq_dispatch if has_flags_arg else emu_fam_b_no_extra
        m3_169_r = (5, 16) if has_flags_arg else (15, 44)
        exp_ratios = {
            (1, 2): (45, 104), (1, 5): (675, 1664),
            (2, 2): (3, 8),    (2, 5): (45, 128),
            (3, 2): m3_169_r,  (3, 5): (m3_179_n, m3_179_d),
            (4, 2): (3, 8),    (4, 5): (3, 8),
        }
        # Verify ALL 4 modes x ALL 5 aspects (0,1,2,3,5) end-to-end (including REAL RATIO_FN execution!)
        for m in (1, 2, 3, 4):
            for asp in (0, 1, 2, 3, 5):
                # Stock check
                st_ev, st_r = emu_fn(cp, entry, m, asp, 720, 480, 0, 1, v_dsq, v_fmt)
                pt_ev, pt_r = emu_fn(bytes(patched), entry, m, asp, 720, 480, 0, 1, v_dsq, v_fmt)
                if asp in (0, 1, 3):
                    # Stock mode 4 squeezes (3/8 -> 720x272); stock modes 1..3 write full 720x480 ZERO_RECT
                    if m == 4:
                        assert st_r == expected_rect(720, 480, 3, 8), (model, "stock m4", asp, st_r)
                    else:
                        assert st_r == [0, 0, 720, 480], (model, "stock zero", m, asp, st_r)
                    # Patched MUST execute RATIO_FN cleanly and produce exact photo rects!
                    exp_photo = {0: [90, 0, 540, 480] if asp == 0 else None, 1: [0, 0, 720, 480], 3: [120, 0, 480, 480]}
                    # Check with fit=2 (pillarbox) for 4:3 (0) and 1:1 (3), fit=0 for 3:2 (1)
                    fit_p = 2 if asp in (0, 3) else 0
                    _, pt_rp = emu_fn(bytes(patched), entry, m, asp, 720, 480, fit_p, 1, v_dsq, v_fmt)
                    ev_p, _ = emu_fn(bytes(patched), entry, m, asp, 720, 480, fit_p, 1, v_dsq, v_fmt,
                                     stop_at=[("RATIO_FN", rfn_va)])
                    assert ev_p == "RATIO_FN", (model, m, asp, ev_p)
                    if asp == 0:
                        assert pt_rp == [40, 0, 640, 480], (model, m, asp, pt_rp)
                    elif asp == 1:
                        assert pt_rp == [0, 0, 720, 480], (model, m, asp, pt_rp)
                    else:
                        assert pt_rp == [120, 0, 480, 480], (model, m, asp, pt_rp)
                else:
                    n, d = exp_ratios[(m, asp)]
                    assert pt_r == expected_rect(720, 480, n, d), (model, m, asp, pt_r, expected_rect(720, 480, n, d))
                    assert st_r == pt_r, (model, "video changed!", m, asp, st_r, pt_r)
        results.append({"model": model, "fw": fw, "family": "B", "sha16": sha[:16], "bytes": sum(b-a for a,b in writes), "overlap": 0, "status": "emulated", "note": "In-place 0-cave; exact DCI 17:9 preserved; M1/M2/M3/M4 ratio loads untouched"})
        print(f"PASS [FamB] {model:10s} {fw} sha={sha[:16]} bytes={sum(b-a for a,b in writes)} ov=0 (exact 17:9 + 0 ov w/ hdmi32)")

    # --- ILCE-1M2 4.00 ---
    model, fw, sub = "ILCE-1M2", "4.00", "a1m2_400"
    entry, tbb_va, zero_va, calc_va, rfn_va = 0x1fae78, 0x1faea6, 0x1faed0, 0x1faef4, 0x1faf70
    m1_169, m2_169 = 0x1faeee, 0x1faee6
    cp = find_cp(args.fw_root, sub).read_bytes()
    sha = hashlib.sha256(cp).hexdigest()
    chunks = build_a1m2(tbb_va, zero_va, calc_va, rfn_va, m1_169, m2_169)
    tj = make_target_json(model, fw, cp, chunks)
    if args.build:
        (tdir / f"{model}_{fw}.json").write_text(json.dumps(tj, indent=2) + "\n")
    patched = bytearray(cp)
    writes = []
    for va, new in chunks:
        patched[va - CP_BASE : va - CP_BASE + len(new)] = new
        writes.append((va, va + len(new)))
    pb = bytearray(patched)
    for va, new in chunks:
        pb[va - CP_BASE : va - CP_BASE + len(new)] = cp[va - CP_BASE : va - CP_BASE + len(new)]
    assert hashlib.sha256(pb).hexdigest() == sha
    assert not check_pr_c_overlap(model, fw, writes, pr_c_ext)
    exp_a1m2 = {
        (1, 2): (45, 104), (1, 5): (675, 1664),
        (2, 2): (3, 8),    (2, 5): (45, 128),
        (3, 2): (5, 12),   (3, 5): (5, 12),
        (4, 2): (3, 8),    (4, 5): (3, 8),
    }
    for m in (1, 2, 3, 4):
        for asp in (0, 1, 2, 3, 5):
            _, st_r = emu_dsq_dispatch(cp, entry, m, asp, 720, 480, 0, 1, 0x798, 0x6d0)
            _, pt_r = emu_dsq_dispatch(bytes(patched), entry, m, asp, 720, 480, 0, 1, 0x798, 0x6d0)
            if asp in (0, 1, 3):
                if m == 3:
                    assert st_r == expected_rect(720, 480, 5, 12)
                elif m == 4:
                    assert st_r == expected_rect(720, 480, 3, 8)
                else:
                    assert st_r == [0, 0, 720, 480]
                fit_p = 2 if asp in (0, 3) else 0
                ev_p, _ = emu_dsq_dispatch(bytes(patched), entry, m, asp, 720, 480, fit_p, 1, 0x798, 0x6d0, stop_at=[("RATIO_FN", rfn_va)])
                _, pt_rp = emu_dsq_dispatch(bytes(patched), entry, m, asp, 720, 480, fit_p, 1, 0x798, 0x6d0)
                assert ev_p == "RATIO_FN"
                assert pt_rp == ({0: [40, 0, 640, 480], 1: [0, 0, 720, 480], 3: [120, 0, 480, 480]}[asp])
            else:
                n, d = exp_a1m2[(m, asp)]
                assert st_r == pt_r == expected_rect(720, 480, n, d), (m, asp, st_r, pt_r)
    results.append({"model": model, "fw": fw, "family": "B", "sha16": sha[:16], "bytes": sum(b-a for a,b in writes), "overlap": 0, "status": "emulated", "note": "In-place 0-cave; guards both mode 3 (5/12) and mode 4 (3/8); exact DCI 17:9"})
    print(f"PASS [FamB] {model:10s} {fw} sha={sha[:16]} bytes={sum(b-a for a,b in writes)} ov=0 (M3+M4 guarded, exact 17:9)")

    # --- ILME-FX2 1.01 (5 modes, preserves native 4:3 in M1 & M2!) ---
    model, fw, sub = "ILME-FX2", "1.01", "fx2_101"
    entry, tbb_va, zero_va, calc_va, rfn_va = 0x1fa0c0, 0x1fa0ee, 0x1fa13c, 0x1fa174, 0x1fa328
    cp = find_cp(args.fw_root, sub).read_bytes()
    sha = hashlib.sha256(cp).hexdigest()
    chunks = build_fx2(tbb_va, zero_va, calc_va, rfn_va)
    tj = make_target_json(model, fw, cp, chunks)
    if args.build:
        (tdir / f"{model}_{fw}.json").write_text(json.dumps(tj, indent=2) + "\n")
    patched = bytearray(cp)
    writes = []
    for va, new in chunks:
        patched[va - CP_BASE : va - CP_BASE + len(new)] = new
        writes.append((va, va + len(new)))
    pb = bytearray(patched)
    for va, new in chunks:
        pb[va - CP_BASE : va - CP_BASE + len(new)] = cp[va - CP_BASE : va - CP_BASE + len(new)]
    assert hashlib.sha256(pb).hexdigest() == sha
    assert not check_pr_c_overlap(model, fw, writes, pr_c_ext)
    exp_fx2 = {
        (1, 0): (15, 26), (1, 2): (45, 104), (1, 5): (675, 1664),
        (2, 0): (1, 2),   (2, 2): (3, 8),    (2, 5): (45, 128),
        (3, 2): (15, 44), (3, 5): (225, 704),
        (4, 2): (5, 12),  (4, 5): (5, 12),
        (5, 2): (3, 8),   (5, 5): (3, 8),
    }
    for m in (1, 2, 3, 4, 5):
        for asp in (0, 1, 2, 3, 5):
            _, st_r = emu_dsq_dispatch(cp, entry, m, asp, 720, 480, 0, 1, 0x798, 0x688)
            _, pt_r = emu_dsq_dispatch(bytes(patched), entry, m, asp, 720, 480, 0, 1, 0x798, 0x688)
            if (m, asp) in exp_fx2:
                n, d = exp_fx2[(m, asp)]
                assert st_r == pt_r == expected_rect(720, 480, n, d), ("FX2", m, asp, st_r, pt_r)
            else:
                fit_p = 2 if asp in (0, 3) else 0
                ev_p, _ = emu_dsq_dispatch(bytes(patched), entry, m, asp, 720, 480, fit_p, 1, 0x798, 0x688, stop_at=[("RATIO_FN", rfn_va)])
                _, pt_rp = emu_dsq_dispatch(bytes(patched), entry, m, asp, 720, 480, fit_p, 1, 0x798, 0x688)
                assert ev_p == "RATIO_FN", ("FX2", m, asp, ev_p)
                assert pt_rp == ({0: [40, 0, 640, 480], 1: [0, 0, 720, 480], 3: [120, 0, 480, 480]}[asp])
    results.append({"model": model, "fw": fw, "family": "B2", "sha16": sha[:16], "bytes": sum(b-a for a,b in writes), "overlap": 0, "status": "emulated", "note": "In-place 0-cave; preserves native 4:3 (aspect=0) on M1/M2; guards M3/M4/M5 and 3:2/1:1 on ALL 5 modes"})
    print(f"PASS [FamB2] {model:9s} {fw} sha={sha[:16]} bytes={sum(b-a for a,b in writes)} ov=0 (5-mode, 4:3 M1/M2 preserved)")

    # --- ILME-FX6 6.02 (3 modes: 1, 2, 4) ---
    model, fw, sub = "ILME-FX6", "6.02", "fx6_602"
    entry, disp_va, zero_va, calc_va, rfn_va = 0x60b2ec, 0x60b310, 0x60b33e, 0x60b362, 0x1db32c
    m1_169, m2_169 = 0x60b35c, 0x60b354
    cp = find_cp(args.fw_root, sub).read_bytes()
    sha = hashlib.sha256(cp).hexdigest()
    chunks = build_fx6(disp_va, zero_va, calc_va, rfn_va, m1_169, m2_169)
    tj = make_target_json(model, fw, cp, chunks)
    if args.build:
        (tdir / f"{model}_{fw}.json").write_text(json.dumps(tj, indent=2) + "\n")
    patched = bytearray(cp)
    writes = []
    for va, new in chunks:
        patched[va - CP_BASE : va - CP_BASE + len(new)] = new
        writes.append((va, va + len(new)))
    pb = bytearray(patched)
    for va, new in chunks:
        pb[va - CP_BASE : va - CP_BASE + len(new)] = cp[va - CP_BASE : va - CP_BASE + len(new)]
    assert hashlib.sha256(pb).hexdigest() == sha
    assert not check_pr_c_overlap(model, fw, writes, pr_c_ext)
    exp_fx6 = {
        (1, 2): (45, 104), (1, 5): (675, 1664),
        (2, 2): (3, 8),    (2, 5): (45, 128),
        (4, 2): (3, 8),    (4, 5): (3, 8),
    }
    for m in (1, 2, 4):
        for asp in (0, 1, 2, 3, 5):
            _, st_r = emu_fx6_full(cp, entry, m, asp, 720, 480, 0, 1)
            _, pt_r = emu_fx6_full(bytes(patched), entry, m, asp, 720, 480, 0, 1)
            if asp in (0, 1, 3):
                if m == 4:
                    assert st_r == expected_rect(720, 480, 3, 8)
                else:
                    assert st_r == [0, 0, 720, 480]
                for fit_p in (0, 2, 3):
                    ev_p, _ = emu_fx6_full(bytes(patched), entry, m, asp, 720, 480, fit_p, 1, stop_at=[("RATIO_FN", rfn_va)])
                    _, pt_rp = emu_fx6_full(bytes(patched), entry, m, asp, 720, 480, fit_p, 1)
                    _, ref_r = emu_fx6_full(cp, rfn_va, 0, asp, 720, 480, fit_p, 1)
                    assert ev_p == "RATIO_FN", ("FX6", m, asp, fit_p, ev_p)
                    assert pt_rp == ref_r, ("FX6 mismatch vs RATIO_FN", m, asp, fit_p, pt_rp, ref_r)
            else:
                n, d = exp_fx6[(m, asp)]
                assert st_r == pt_r == expected_rect(720, 480, n, d), ("FX6", m, asp, st_r, pt_r)
    results.append({"model": model, "fw": fw, "family": "C", "sha16": sha[:16], "bytes": sum(b-a for a,b in writes), "overlap": 0, "status": "emulated", "note": "In-place 0-cave; 46/46B dispatch + 18/22B tail-call to 0x1db32c; exact DCI 17:9"})
    print(f"PASS [FamC] {model:10s} {fw} sha={sha[:16]} bytes={sum(b-a for a,b in writes)} ov=0 (exact 17:9)")

    print(f"\nALL {len(results)}/16 BODIES VERIFIED (2/16 ILCE-7M4/ILCE-7RM5 have no VDF De-Squeeze).")
    if args.build:
        (EXT_DIR.parent.parent / "protect_verify_summary.json").write_text(json.dumps(results, indent=2) + "\n")


if __name__ == "__main__":
    main()
