#!/usr/bin/env python3
"""
Reproducible cross-port builder & Unicorn ARMv7-A Thumb-2 verifier for
maximapple.waveform-v2 (CP-only opt-in trampoline + payload, AP hooks guarded).

Status: OFFLINE-EMULATED ONLY — never tested on physical hardware.
Zero hardcoded local paths: pass --fw-root, --pr-c-ext, --zig (or env vars).
"""
import argparse
import glob
import hashlib
import json
import os
import re
import struct
import subprocess
import sys

from capstone import Cs, CS_ARCH_ARM, CS_MODE_THUMB
from unicorn import (
    Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_MODE_ARM,
    UC_PROT_READ, UC_PROT_WRITE, UC_PROT_EXEC, UC_PROT_ALL,
    UC_HOOK_CODE, UC_HOOK_MEM_FETCH_UNMAPPED,
)
from unicorn.arm_const import (
    UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3,
    UC_ARM_REG_R4, UC_ARM_REG_R5, UC_ARM_REG_R6, UC_ARM_REG_R7,
    UC_ARM_REG_R8, UC_ARM_REG_R9, UC_ARM_REG_R10, UC_ARM_REG_R11,
    UC_ARM_REG_R12, UC_ARM_REG_SP, UC_ARM_REG_LR, UC_ARM_REG_PC,
    UC_ARM_REG_CPSR,
)

CP_BASE = 0x108000
ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC_DIR = os.path.join(ROOT_DIR, "src")
BIN_DIR = os.path.join(ROOT_DIR, "bin")
TGT_DIR = os.path.join(ROOT_DIR, "targets")

# All 7 target body specifications (every symbol byte-proven by scan scripts).
TARGETS = [
    {
        "key": "a7cr_201",
        "tag": "a7cr",
        "model": "ILCE-7CR",
        "firmware": "2.01",
        "version_txt": "32013_05.2025101101",
        "gen": "gen2",
        "cp_cave_va": 0xd06000,
        "cp_tramp_va": 0xc2f680,
        "cp_tramp_max": 0x630,  # 0xc2f680..0xc2fcb0 (1,584 B free, 0 conflicts!)
        "cp_rw_va": 0x118800,
        "conflicts": [],
        "opd_pub_reg": "r5",
        "opd_pub_src_reg": "r4",
        "opd_pub_strb_off": 0x7e8,
        "symbols": {
            "OPD_RUN_STATE_VA": 0x1a69c60,
            "OPD_SCALE_B2C_VA": 0x201bcde,
            "OPD_CTRL_CUR_COMPLETED_OFF": 0x1d0,
            "VFX_HIST_INTERLACE_VA": 0x2269ac8,
            "VFX_HIST_CONT_VA": 0x2269acc,
            "VFX_HIST_DONE_CB_VA": 0x1a7d528,
            "CP_GFW_ASPECT_VA": 0x1659800,
            "CP_GFW_EXEC_MODE_VA": 0x165a474,
            "OSAL_GET_MSG_SIZE_VA": 0xbec0e9,
            "WFM2_MMU_CTX_VA": 0x1a92af4,
            "WFM2_MMU_MAP_VA": 0x61aa34,
        },
        "cp_hooks": {
            "opd_publish": {"va": 0x303aec, "is_bl": True,  "old": "85f8e847"},
            "vsync_arm":   {"va": 0xbc739e, "is_bl": False, "old": "45ea0104", "cont": 0xbc73a3},
            "vdf_div":     {"va": 0x6d2642, "is_bl": True,  "old": "99f8cd01"},
            "notify":      {"va": 0x1b8126, "is_bl": False, "old": "0bf10a01", "cont": 0x1b813b},
            "orient_rx":   {"va": 0x4b3ce2, "is_bl": False, "old": "25f07040", "cont": 0x4b3ce7, "free_va": 0x4b3d53},
        },
        "ap_guards": [
            {"name": "on_notify", "va": 0x34f3d34, "old": "e3a58597"},
            {"name": "setup",     "va": 0x17e94cc, "old": "fd7bbba9"},
            {"name": "update",    "va": 0x17e95a4, "old": "010841f9"},
            {"name": "lcd_disp",  "va": 0x20e3ab0, "old": "600e4039"},
            {"name": "evf_disp",  "va": 0x20f46e4, "old": "010c018b"},
        ],
        "ap_note": "5/5 AP hooks + 11/11 PLTs + both epilogues (+0xe0 vs ILCE-7CM2 2.01) verified; hooks guarded pending AP payload mapping/env port.",
    },
    {
        "key": "a7s3_501",
        "tag": "a7s3",
        "model": "ILCE-7SM3",
        "firmware": "5.01",
        "version_txt": "39183_16.2026041504",
        "gen": "gen1",
        "cp_cave_va": 0xf1b000,
        "cp_tramp_va": 0xae3078,
        "cp_tramp_max": 0x918,  # 0xae3078..0xae3990 (2,328 B free, 0 conflicts!)
        "cp_rw_va": 0x118300,
        "conflicts": [],
        "opd_pub_reg": "r8",
        "opd_pub_src_reg": "sl",
        "opd_pub_strb_off": 0x648,
        "symbols": {
            "OPD_RUN_STATE_VA": 0x1401554,
            "OPD_SCALE_B2C_VA": 0x1a15bb6,
            "OPD_CTRL_CUR_COMPLETED_OFF": 0x188,
            "VFX_HIST_INTERLACE_VA": 0x1c6ff10,
            "VFX_HIST_CONT_VA": 0x1c6ff14,
            "VFX_HIST_DONE_CB_VA": 0x14144dc,
            "CP_GFW_ASPECT_VA": 0x10ce768,
            "CP_GFW_EXEC_MODE_VA": 0x10cf3c8,
            "OSAL_GET_MSG_SIZE_VA": 0xa9e8d9,
            "WFM2_MMU_CTX_VA": 0x1429ccc,
            "WFM2_MMU_MAP_VA": 0x561f84,
        },
        "cp_hooks": {
            "opd_publish": {"va": 0x2a211e, "is_bl": True,  "old": "88f848a6"},
            "vsync_arm":   {"va": 0xa7a462, "is_bl": False, "old": "45ea0104", "cont": 0xa7a467},
            "vdf_div":     {"va": 0x614756, "is_bl": True,  "old": "99f8cd01"},
            "notify":      {"va": 0x1a415e, "is_bl": False, "old": "0bf10a01", "cont": 0x1a4173},
            "orient_rx":   {"va": 0x407b1e, "is_bl": False, "old": "25f07040", "cont": 0x407b23, "free_va": 0x407b75},
        },
        "ap_guards": [
            {"name": "setup",  "va": 0x1844604, "old": "fd7bbba9"},
            {"name": "update", "va": 0x18446dc, "old": "010841f9"},
        ],
        "ap_note": "Gen1 AP setup/update verified; on_notify/lcd_disp/evf_disp/PLTs pending AP port.",
    },
    {
        "key": "fx3_702",
        "tag": "fx3",
        "model": "ILME-FX3",
        "firmware": "7.02",
        "version_txt": "39180_21.2025122503",
        "gen": "gen1",
        "cp_cave_va": 0xef3000,
        "cp_tramp_va": 0xacaa90,
        "cp_tramp_max": 0x1b0,  # 0xacaa90..0xacac40 (432 B; conflicts with desqueeze-af)
        "cp_rw_va": 0x116600,
        "conflicts": ["maximapple.desqueeze-af"],
        "opd_pub_reg": "r8",
        "opd_pub_src_reg": "sl",
        "opd_pub_strb_off": 0x648,
        "symbols": {
            "OPD_RUN_STATE_VA": 0x13d8438,
            "OPD_SCALE_B2C_VA": 0x1a135c6,
            "OPD_CTRL_CUR_COMPLETED_OFF": 0x188,
            "VFX_HIST_INTERLACE_VA": 0x1c6d994,
            "VFX_HIST_CONT_VA": 0x1c6d998,
            "VFX_HIST_DONE_CB_VA": 0x13eb1f8,
            "CP_GFW_ASPECT_VA": 0x10a8ec0,
            "CP_GFW_EXEC_MODE_VA": 0x10a9b00,
            "OSAL_GET_MSG_SIZE_VA": 0xa87b3d,
            "WFM2_MMU_CTX_VA": 0x14007c8,
            "WFM2_MMU_MAP_VA": 0x554610,
        },
        "cp_hooks": {
            "opd_publish": {"va": 0x29d1de, "is_bl": True,  "old": "88f848a6"},
            "vsync_arm":   {"va": 0xa63ffe, "is_bl": False, "old": "45ea0104", "cont": 0xa64003},
            "vdf_div":     {"va": 0x5fd262, "is_bl": True,  "old": "99f8cd01"},
            "notify":      {"va": 0x1a0a96, "is_bl": False, "old": "0bf10a01", "cont": 0x1a0aab},
            "orient_rx":   {"va": 0x3fd4d6, "is_bl": False, "old": "25f07040", "cont": 0x3fd4db, "free_va": 0x3fd52d},
        },
        "ap_guards": [
            {"name": "on_notify", "va": 0x2df64c0, "old": "e06d9e97"},
        ],
        "ap_note": "FX3 7.02 on_notify verified (x19/tag 0xb3); setup/update/lcd_disp/PLTs pending AP port.",
    },
    {
        "key": "fx3a_202",
        "tag": "fx3a",
        "model": "ILME-FX3A",
        "firmware": "2.02",
        "version_txt": "39181_05.2025122504",
        "gen": "gen1",
        "cp_cave_va": 0xef3000,
        "cp_tramp_va": 0xacaa90,
        "cp_tramp_max": 0x270,  # 0xacaa90..0xacad00 (624 B; conflicts with desqueeze-af)
        "cp_rw_va": 0x116600,
        "conflicts": ["maximapple.desqueeze-af"],
        "opd_pub_reg": "r8",
        "opd_pub_src_reg": "sl",
        "opd_pub_strb_off": 0x648,
        "symbols": {
            "OPD_RUN_STATE_VA": 0x13d8438,
            "OPD_SCALE_B2C_VA": 0x1a135c6,
            "OPD_CTRL_CUR_COMPLETED_OFF": 0x188,
            "VFX_HIST_INTERLACE_VA": 0x1c6d994,
            "VFX_HIST_CONT_VA": 0x1c6d998,
            "VFX_HIST_DONE_CB_VA": 0x13eb1f8,
            "CP_GFW_ASPECT_VA": 0x10a8ec0,
            "CP_GFW_EXEC_MODE_VA": 0x10a9b00,
            "OSAL_GET_MSG_SIZE_VA": 0xa87b3d,
            "WFM2_MMU_CTX_VA": 0x14007c8,
            "WFM2_MMU_MAP_VA": 0x554610,
        },
        "cp_hooks": {
            "opd_publish": {"va": 0x29d1de, "is_bl": True,  "old": "88f848a6"},
            "vsync_arm":   {"va": 0xa63ffe, "is_bl": False, "old": "45ea0104", "cont": 0xa64003},
            "vdf_div":     {"va": 0x5fd262, "is_bl": True,  "old": "99f8cd01"},
            "notify":      {"va": 0x1a0a96, "is_bl": False, "old": "0bf10a01", "cont": 0x1a0aab},
            "orient_rx":   {"va": 0x3fd4d6, "is_bl": False, "old": "25f07040", "cont": 0x3fd4db, "free_va": 0x3fd52d},
        },
        "ap_guards": [
            {"name": "on_notify", "va": 0x2df64fc, "old": "d16d9e97"},
        ],
        "ap_note": "FX3A 2.02 on_notify verified (+0x3c vs FX3 7.02); setup/update/lcd_disp/PLTs pending AP port.",
    },
    {
        "key": "a6700_200",
        "tag": "a6700",
        "model": "ILCE-6700",
        "firmware": "2.00",
        "version_txt": "32001_06.2025052401",
        "gen": "gen2",
        "cp_cave_va": 0xcdd000,
        "cp_tramp_va": 0xc12d68,
        "cp_tramp_max": 0x1c8,  # 0xc12d68..0xc12f30 (456 B; conflicts w/ hdmi32 + desqueeze-af + lcd-display-cal)
        "cp_rw_va": 0x118800,
        "conflicts": ["maximapple.hdmi32", "maximapple.desqueeze-af", "maximapple.lcd-display-cal"],
        "opd_pub_reg": "r5",
        "opd_pub_src_reg": "r4",
        "opd_pub_strb_off": 0x7e8,
        "symbols": {
            "OPD_RUN_STATE_VA": 0x19b69ac,
            "OPD_SCALE_B2C_VA": 0x201aa7e,
            "OPD_CTRL_CUR_COMPLETED_OFF": 0x1d0,
            "VFX_HIST_INTERLACE_VA": 0x2268868,
            "VFX_HIST_CONT_VA": 0x226886c,
            "VFX_HIST_DONE_CB_VA": 0x19ca278,
            "CP_GFW_ASPECT_VA": 0x15bf440,
            "CP_GFW_EXEC_MODE_VA": 0x15c0060,
            "OSAL_GET_MSG_SIZE_VA": 0xbcfe2f,
            "WFM2_MMU_CTX_VA": 0x19df844,
            "WFM2_MMU_MAP_VA": 0x60e450,
        },
        "cp_hooks": {
            "opd_publish": {"va": 0x2f8840, "is_bl": True,  "old": "85f8e847"},
            "vsync_arm":   {"va": 0xbab1dc, "is_bl": False, "old": "45ea0104", "cont": 0xbab1e1},
            "vdf_div":     {"va": 0x6be182, "is_bl": True,  "old": "99f8cd01"},
            "notify":      {"va": 0x1b5562, "is_bl": False, "old": "0bf10a01", "cont": 0x1b5577},
            "orient_rx":   {"va": 0x4a7e0e, "is_bl": False, "old": "25f07040", "cont": 0x4a7e13, "free_va": 0x4a7e7f},
        },
        "ap_guards": [
            {"name": "on_notify", "va": 0x34ba9cc, "old": "fdbd8a97"},
        ],
        "ap_note": "A6700 2.00 on_notify verified; setup/update/lcd_disp/evf_disp/dir/map/PLTs pending AP port.",
    },
    {
        "key": "fx30_601",
        "tag": "fx30",
        "model": "ILME-FX30",
        "firmware": "6.01",
        "version_txt": "31182_15.2025122501",
        "gen": "gen2",
        "cp_cave_va": 0xc26000,
        "cp_tramp_va": 0xb798e0,
        "cp_tramp_max": 0x1a8,  # 0xb798e0..0xb79a88 (424 B; disjoint from all 5 sibling FX30 CP targets)
        "cp_rw_va": 0x116600,
        "conflicts": [],
        "opd_pub_reg": "r5",
        "opd_pub_src_reg": "r4",
        "opd_pub_strb_off": 0x7e0,
        "symbols": {
            "OPD_RUN_STATE_VA": 0x1573060,
            "OPD_SCALE_B2C_VA": 0x1b17a96,
            "OPD_CTRL_CUR_COMPLETED_OFF": 0x1c8,
            "VFX_HIST_INTERLACE_VA": 0x1d697a8,
            "VFX_HIST_CONT_VA": 0x1d697ac,
            "VFX_HIST_DONE_CB_VA": 0x158623c,
            "CP_GFW_ASPECT_VA": 0x11f7018,
            "CP_GFW_EXEC_MODE_VA": 0x11f7ce8,
            "OSAL_GET_MSG_SIZE_VA": 0xb369d3,
            "WFM2_MMU_CTX_VA": 0x159b804,
            "WFM2_MMU_MAP_VA": 0x5bcc94,
        },
        "cp_hooks": {
            "opd_publish": {"va": 0x2bf48c, "is_bl": True,  "old": "85f8e047"},
            "vsync_arm":   {"va": 0xb12d36, "is_bl": False, "old": "45ea0104", "cont": 0xb12d3b},
            "vdf_div":     {"va": 0x665e38, "is_bl": True,  "old": "99f8cd01"},
            "notify":      {"va": 0x1a42ca, "is_bl": False, "old": "0bf10a01", "cont": 0x1a42df},
            "orient_rx":   {"va": 0x460fda, "is_bl": False, "old": "25f07040", "cont": 0x460fdf, "free_va": 0x461027},
        },
        "ap_guards": [],
        "ap_note": "FX30 6.01 AP hooks pending dedicated AP reversing pass.",
    },
    {
        "key": "fx2_101",
        "tag": "fx2",
        "model": "ILME-FX2",
        "firmware": "1.01",
        "version_txt": "45002_02.2025101101",
        "gen": "gen2",
        "cp_cave_va": 0xd9d000,
        "cp_tramp_va": 0xccc6d0,
        "cp_tramp_max": 0x630,  # 0xccc6d0..0xcccd00 (1,584 B free, 0 conflicts!)
        "cp_rw_va": 0x113000,
        "conflicts": [],
        "opd_pub_reg": "r5",
        "opd_pub_src_reg": "r4",
        "opd_pub_strb_off": 0x7e8,
        "symbols": {
            "OPD_RUN_STATE_VA": 0x190dfa4,
            "OPD_SCALE_B2C_VA": 0x1f20b1c,
            "OPD_CTRL_CUR_COMPLETED_OFF": 0x1d0,
            "VFX_HIST_INTERLACE_VA": 0x216b278,
            "VFX_HIST_CONT_VA": 0x216b27c,
            "VFX_HIST_DONE_CB_VA": 0x1921e1c,
            "CP_GFW_ASPECT_VA": 0x14bf260,
            "CP_GFW_EXEC_MODE_VA": 0x14c00c8,
            "OSAL_GET_MSG_SIZE_VA": 0xc88685,
            "WFM2_MMU_CTX_VA": 0x1937414,
            "WFM2_MMU_MAP_VA": 0x66b598,
        },
        "cp_hooks": {
            "opd_publish": {"va": 0x325e90, "is_bl": True,  "old": "85f8e847"},
            "vsync_arm":   {"va": 0xc63748, "is_bl": False, "old": "45ea0104", "cont": 0xc6374d},
            "vdf_div":     {"va": 0x72411e, "is_bl": True,  "old": "99f8cd01"},
            "notify":      {"va": 0x1b801a, "is_bl": False, "old": "0bf10a01", "cont": 0x1b802f},
            "orient_rx":   {"va": 0x4fb6fe, "is_bl": False, "old": "25f07040", "cont": 0x4fb703, "free_va": 0x4fb76f},
        },
        "ap_guards": [
            {"name": "setup",  "va": 0x1b1c1e0, "old": "fd7bbba9"},
            {"name": "update", "va": 0x1b1c2b8, "old": "010841f9"},
        ],
        "ap_note": "FX2 1.01 setup/update verified; 0x210c on_notify uses inline scaler (no bl memcpy) requiring custom FX2 AP trampoline.",
    },
    {
        "key": "a7r5_400",
        "tag": "a7rv",
        "model": "ILCE-7RM5",
        "firmware": "4.00",
        "version_txt": "31180_08.2025103103",
        "gen": "gen2",
        "cp_cave_va": 0xcc0000,
        "cp_tramp_va": 0xbef3c0,
        "cp_tramp_max": 0x530,  # 0xbef3c0..0xbef8f0 (1,328 B free, clears hdmi32_pro@0xbef344 & ddxcopy_a7r5@0xbef8f0!)
        "cp_rw_va": 0x126000,
        "conflicts": [],
        "opd_pub_reg": "r5",
        "opd_pub_src_reg": "r4",
        "opd_pub_strb_off": 0x7e0,
        "symbols": {
            "OPD_RUN_STATE_VA": 0x192b6b4,
            "OPD_SCALE_B2C_VA": 0x1f13a1e,
            "OPD_CTRL_CUR_COMPLETED_OFF": 0x1c8,
            "VFX_HIST_INTERLACE_VA": 0x2165470,
            "VFX_HIST_CONT_VA": 0x2165474,
            "VFX_HIST_DONE_CB_VA": 0x193e90c,
            "CP_GFW_ASPECT_VA": 0x157aadc,
            "CP_GFW_EXEC_MODE_VA": 0x157b7bc,
            "OSAL_GET_MSG_SIZE_VA": 0xbaad0b,
            "WFM2_MMU_CTX_VA": 0x19541e8,
            "WFM2_MMU_MAP_VA": 0x5f13cc,
        },
        "cp_hooks": {
            "opd_publish": {"va": 0x2ee810, "is_bl": True,  "old": "85f8e047"},
            "vsync_arm":   {"va": 0xb8705a, "is_bl": False, "old": "45ea0104", "cont": 0xb8705f},
            "vdf_div":     {"va": 0x6a47ec, "is_bl": True,  "old": "99f8cd01"},
            "notify":      {"va": 0x1b319e, "is_bl": False, "old": "0bf10a01", "cont": 0x1b31b3},
            "orient_rx":   {"va": 0x496022, "is_bl": False, "old": "25f07040", "cont": 0x496027, "free_va": 0x49606f},
        },
        "ap_guards": [
            {"name": "on_notify", "va": 0x352aa60, "old": "44bb8697"},
            {"name": "setup",     "va": 0x18465fc, "old": "fd7bbba9"},
            {"name": "update",    "va": 0x18466d4, "old": "010841f9"},
            {"name": "lcd_disp",  "va": 0x2146210, "old": "0100018b"},
            {"name": "evf_disp",  "va": 0x2156e64, "old": "010c018b"},
        ],
        "ap_note": "5/5 AP hooks verified (reversed LCD/EVF tables vs A7 IV); hooks guarded pending AP payload init.",
    },
]


def sha256(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def encode_thumb_b_or_bl(src: int, dst: int, is_bl: bool) -> bytes:
    """Encode 32-bit Thumb-2 B.W (T4) or BL (T1)."""
    off = dst - (src + 4)
    assert (off & 1) == 0, f"Unaligned Thumb branch {hex(src)} -> {hex(dst)}"
    assert -0x1000000 <= off < 0x1000000, f"Branch out of +/-16 MB range: {off}"
    s = (off >> 24) & 1
    i1 = (off >> 23) & 1
    i2 = (off >> 22) & 1
    j1 = (1 - i1) ^ s
    j2 = (1 - i2) ^ s
    imm10 = (off >> 12) & 0x3ff
    imm11 = (off >> 1) & 0x7ff
    hw1 = 0xf000 | (s << 10) | imm10
    hw2 = (0xd000 if is_bl else 0x9000) | (j1 << 13) | (j2 << 11) | imm11
    return struct.pack("<HH", hw1, hw2)


def run(cmd):
    p = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    if p.returncode != 0:
        raise RuntimeError(f"Command failed: {' '.join(cmd)}\nSTDOUT:\n{p.stdout}\nSTDERR:\n{p.stderr}")
    return p.stdout


def extract_syms_from_elf(zig: str, elf_path: str) -> dict:
    """Parse ELF symbol table using Python pyelftools (no external nm dependency)."""
    from elftools.elf.elffile import ELFFile
    syms = {}
    with open(elf_path, "rb") as f:
        ef = ELFFile(f)
        st = ef.get_section_by_name(".symtab")
        for s in st.iter_symbols():
            if s.name and s["st_value"] != 0:
                syms[s.name] = s["st_value"]
    return syms


def objcopy_raw_bin(elf_path: str, out_path: str):
    """Extract flat linked image of allocatable PROGBITS sections starting at lowest VA."""
    from elftools.elf.elffile import ELFFile
    with open(elf_path, "rb") as f:
        ef = ELFFile(f)
        secs = [s for s in ef.iter_sections() if (s["sh_flags"] & 2) and s["sh_type"] == "SHT_PROGBITS" and s["sh_size"] > 0]
        lo = min(s["sh_addr"] for s in secs)
        hi = max(s["sh_addr"] + s["sh_size"] for s in secs)
        buf = bytearray(hi - lo)
        for s in secs:
            off = s["sh_addr"] - lo
            data = s.data()
            buf[off:off + len(data)] = data
    with open(out_path, "wb") as f:
        f.write(buf)
    return bytes(buf), lo


def load_pr_c_ranges(pr_c_ext: str, model: str, fw: str):
    out = []
    for p in sorted(glob.glob(os.path.join(pr_c_ext, "*", "targets", f"{model}_{fw}.json"))):
        ext = p.split(os.sep)[-3]
        d = json.load(open(p))
        for m in d.get("modules", []):
            for op in m.get("ops", []):
                sp = op.get("space")
                a = int(op["addr"], 16)
                if op["op"] == "write":
                    old = op.get("old", "")
                    new = op.get("new", "")
                    ln = new.get("len", len(old) // 2) if isinstance(new, dict) else len(new) // 2
                elif op["op"] == "guard":
                    ln = len(op.get("bytes", "")) // 2
                else:
                    continue
                out.append((sp, op.get("file", ""), a, a + ln, ext, op["op"]))
    return out


def verify_unicorn(spec: dict, cp_stock: bytes, cp_ram: bytes, cp_tramp: bytes, cp_syms: dict, tr_syms: dict):
    """Run 10/10 ARMv7-A Thumb-2 Unicorn verification matching Wave 25C."""
    results = {}
    cave_va = spec["cp_cave_va"]
    tramp_va = spec["cp_tramp_va"]
    rw_va = spec["cp_rw_va"]
    flag_va = rw_va + 0x7f0
    mmu_ctx = spec["symbols"]["WFM2_MMU_CTX_VA"]
    mmu_map = spec["symbols"]["WFM2_MMU_MAP_VA"]
    osal_msg_sz = spec["symbols"]["OSAL_GET_MSG_SIZE_VA"] & ~1
    opd_run_state = spec["symbols"]["OPD_RUN_STATE_VA"]
    opd_scale = spec["symbols"]["OPD_SCALE_B2C_VA"]
    vfx_int = spec["symbols"]["VFX_HIST_INTERLACE_VA"]
    vfx_cont = spec["symbols"]["VFX_HIST_CONT_VA"]
    vfx_done = spec["symbols"]["VFX_HIST_DONE_CB_VA"]
    gfw_asp = spec["symbols"]["CP_GFW_ASPECT_VA"]
    gfw_em = spec["symbols"]["CP_GFW_EXEC_MODE_VA"]
    strb_off = spec["opd_pub_strb_off"]
    pub_is_r8 = (spec["opd_pub_reg"] == "r8")
    pub_reg_id = UC_ARM_REG_R8 if pub_is_r8 else UC_ARM_REG_R5
    pub_src_id = UC_ARM_REG_R10 if spec["opd_pub_src_reg"] == "sl" else UC_ARM_REG_R4

    def make_uc(cave_exec: bool, mmu_ret: int = 0):
        uc = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
        # Map trampoline page RX, cave page RW (or RWX), RW page RW, stack, pkt, ctrl, mock stubs
        tramp_pg = tramp_va & ~0xfff
        uc.mem_map(tramp_pg, 0x2000, UC_PROT_ALL)
        uc.mem_write(tramp_va, cp_tramp)

        cave_prot = UC_PROT_ALL if cave_exec else (UC_PROT_READ | UC_PROT_WRITE)
        uc.mem_map(cave_va, 0x1000, cave_prot)
        uc.mem_write(cave_va, cp_ram)

        rw_pg = rw_va & ~0xfff
        uc.mem_map(rw_pg, 0x2000, UC_PROT_READ | UC_PROT_WRITE)

        # Stack & scratch
        SCR = 0x30000000
        uc.mem_map(SCR, 0x10000, UC_PROT_ALL)
        uc.reg_write(UC_ARM_REG_SP, SCR + 0x8000)

        # Stubs page for mmu_map, osal_get_msg_size, orient_free, continuations, exit sentinel
        EXIT_VA = 0x40000000
        uc.mem_map(EXIT_VA, 0x1000, UC_PROT_ALL)
        # Map each global page if not already mapped
        for gva in (opd_run_state, opd_scale, vfx_int, vfx_cont, vfx_done, gfw_asp, gfw_em, mmu_ctx):
            pg = gva & ~0xfff
            try:
                uc.mem_map(pg, 0x1000, UC_PROT_READ | UC_PROT_WRITE)
            except Exception:
                pass
        # Map mmu_map (ARM) and osal_get_msg_size (Thumb) pages
        for sva in (mmu_map, osal_msg_sz,
                    spec["cp_hooks"]["vsync_arm"]["cont"] & ~1,
                    spec["cp_hooks"]["notify"]["cont"] & ~1,
                    spec["cp_hooks"]["orient_rx"]["cont"] & ~1,
                    spec["cp_hooks"]["orient_rx"]["free_va"] & ~1):
            pg = sva & ~0xfff
            try:
                uc.mem_map(pg, 0x1000, UC_PROT_ALL)
            except Exception:
                pass
        # Write `bx lr` stubs for mmu_map (ARM: e12fff1e) and osal_get_msg_size (Thumb: 7047)
        uc.mem_write(mmu_map, bytes.fromhex("1eff2fe1"))
        uc.mem_write(osal_msg_sz, bytes.fromhex("0c207047"))  # movs r0, #12; bx lr

        mmu_calls = []
        hit_stop = []

        def hook_code(u, addr, size, user_data):
            if addr == mmu_map:
                sp = u.reg_read(UC_ARM_REG_SP)
                attr, tlbi, ttb = struct.unpack("<III", u.mem_read(sp, 12))
                mmu_calls.append({
                    "ctx": hex(u.reg_read(UC_ARM_REG_R0)),
                    "va": hex(u.reg_read(UC_ARM_REG_R1)),
                    "size": hex(u.reg_read(UC_ARM_REG_R2)),
                    "pa": hex(u.reg_read(UC_ARM_REG_R3)),
                    "attr": hex(attr),
                    "tlbi": tlbi,
                    "ttb": ttb,
                })
                # Emulate mmu_map changing cave XN=1 -> XN=0
                if mmu_ret == 0:
                    u.mem_protect(cave_va, 0x1000, UC_PROT_ALL)
                u.reg_write(UC_ARM_REG_R0, mmu_ret)
                u.reg_write(UC_ARM_REG_PC, u.reg_read(UC_ARM_REG_LR))
            elif addr in (
                spec["cp_hooks"]["vsync_arm"]["cont"] & ~1,
                spec["cp_hooks"]["notify"]["cont"] & ~1,
                spec["cp_hooks"]["orient_rx"]["cont"] & ~1,
                spec["cp_hooks"]["orient_rx"]["free_va"] & ~1,
                EXIT_VA,
            ):
                hit_stop.append(addr)
                u.emu_stop()

        uc.hook_add(UC_HOOK_CODE, hook_code)
        return uc, SCR, EXIT_VA, mmu_calls, hit_stop

    def run_gate(uc, entry_thumb, stop_va):
        uc.reg_write(UC_ARM_REG_LR, stop_va | 1)
        uc.emu_start(entry_thumb, stop_va)

    # 1. Pre-unlock opd_publish (flag=0, cave XN=1): displaced strb.w executes & returns
    uc, SCR, EXIT, mcalls, stops = make_uc(cave_exec=False)
    ctrl = SCR + 0x1000
    uc.reg_write(pub_reg_id, ctrl)
    uc.reg_write(pub_src_id, 0x5a)
    run_gate(uc, tr_syms["wfm2_cp_gate_opd_publish"], EXIT)
    assert uc.mem_read(ctrl + strb_off, 1)[0] == 0x5a
    assert len(mcalls) == 0
    results["pre_unlock_opd_publish"] = "PASS"

    # 2. Pre-unlock vsync_arm (flag=0): orr.w r4, r5, r1 -> cont
    uc, SCR, EXIT, mcalls, stops = make_uc(cave_exec=False)
    uc.reg_write(UC_ARM_REG_R5, 0x10)
    uc.reg_write(UC_ARM_REG_R1, 0x05)
    run_gate(uc, tr_syms["wfm2_cp_gate_vsync_arm"], EXIT)
    assert uc.reg_read(UC_ARM_REG_R4) == 0x15
    assert stops == [spec["cp_hooks"]["vsync_arm"]["cont"] & ~1]
    assert len(mcalls) == 0
    results["pre_unlock_vsync_arm"] = "PASS"

    # 3. Pre-unlock vdf_div (flag=0): ldrb.w r0, [sb, #0x1cd], r5 untouched
    uc, SCR, EXIT, mcalls, stops = make_uc(cave_exec=False)
    sb = SCR + 0x2000
    uc.mem_write(sb + 0x1cd, b"\x77")
    uc.reg_write(UC_ARM_REG_R9, sb)
    uc.reg_write(UC_ARM_REG_R5, 5)
    run_gate(uc, tr_syms["wfm2_cp_gate_vdf_div"], EXIT)
    assert uc.reg_read(UC_ARM_REG_R0) == 0x77
    assert uc.reg_read(UC_ARM_REG_R5) == 5
    assert len(mcalls) == 0
    results["pre_unlock_vdf_div"] = "PASS"

    # 4. Pre-unlock orient_rx (flag=0): bic r0, r5, #0xf0000000 -> cont
    uc, SCR, EXIT, mcalls, stops = make_uc(cave_exec=False)
    uc.reg_write(UC_ARM_REG_R5, 0x80020002)
    run_gate(uc, tr_syms["wfm2_cp_gate_orient_rx"], EXIT)
    assert uc.reg_read(UC_ARM_REG_R0) == 0x00020002
    assert stops == [spec["cp_hooks"]["orient_rx"]["cont"] & ~1]
    assert len(mcalls) == 0
    results["pre_unlock_orient_rx"] = "PASS"

    # 5. Cold notify MMU unlock: flag 0 -> 1 -> mmu_map(...) -> ICIALLU/BPIALL -> flag 2 -> payload pack_notify!
    uc, SCR, EXIT, mcalls, stops = make_uc(cave_exec=False, mmu_ret=0)
    ysrc = SCR + 0x3000
    pkt = SCR + 0x4000
    for i in range(128):
        uc.mem_write(ysrc + i * 2, struct.pack("<H", 0x100 + i))
    uc.reg_write(UC_ARM_REG_R0, ysrc)
    uc.reg_write(UC_ARM_REG_R11, pkt)
    run_gate(uc, tr_syms["wfm2_cp_tramp_notify"], EXIT)
    assert len(mcalls) == 1
    mc = mcalls[0]
    assert int(mc["ctx"], 16) == mmu_ctx
    assert int(mc["va"], 16) == cave_va
    assert int(mc["size"], 16) == 0x1000
    assert int(mc["pa"], 16) == cave_va
    assert int(mc["attr"], 16) == 0xf
    assert mc["tlbi"] == 1 and mc["ttb"] == 0xffffffff
    flag_val = struct.unpack("<I", uc.mem_read(flag_va, 4))[0]
    assert flag_val == 2, f"Expected flag=2, got {flag_val}"
    assert struct.unpack("<H", uc.mem_read(pkt + 0x0a + 2 * 5, 2))[0] == 0x105
    assert stops == [spec["cp_hooks"]["notify"]["cont"] & ~1]
    results["cold_notify_mmu_unlock"] = f"PASS ({mc})"

    # 6. Warm vdf_div clamp: flag=2, r5=5 -> clamped to 2!
    uc, SCR, EXIT, mcalls, stops = make_uc(cave_exec=True)
    uc.mem_write(flag_va, struct.pack("<I", 2))
    sb = SCR + 0x2000
    uc.mem_write(sb + 0x1cd, b"\x33")
    uc.reg_write(UC_ARM_REG_R9, sb)
    uc.reg_write(UC_ARM_REG_R5, 5)
    run_gate(uc, tr_syms["wfm2_cp_gate_vdf_div"], EXIT)
    assert uc.reg_read(UC_ARM_REG_R0) == 0x33
    assert uc.reg_read(UC_ARM_REG_R5) == 2
    results["warm_vdf_div_clamp"] = "PASS"

    # 7. Warm orient_rx WFMO packet: flag=2, tag 0xe8, orient=1 -> screen_orient=1 & jumps to free_va!
    uc, SCR, EXIT, mcalls, stops = make_uc(cave_exec=True)
    uc.mem_write(flag_va, struct.pack("<I", 2))
    msg = SCR + 0x5000
    orient = 1
    wfmo = struct.pack("<BBBBI I", 0xe8, 1, orient, orient ^ 0x5a, 0x4f4d4657, 0x4f4d4657 ^ orient)
    uc.mem_write(msg, wfmo)
    uc.reg_write(UC_ARM_REG_R6, msg)
    uc.reg_write(UC_ARM_REG_R5, 0x80020002)
    run_gate(uc, tr_syms["wfm2_cp_gate_orient_rx"], EXIT)
    # Check screen_orient at rw_va + 25
    got_orient = uc.mem_read(rw_va + 25, 1)[0]
    assert got_orient == 1, f"Expected orient=1, got {got_orient}"
    assert stops == [spec["cp_hooks"]["orient_rx"]["free_va"] & ~1]
    results["warm_orient_rx_wfmo"] = "PASS"

    # 8. Concurrent flag=1: notify takes displaced stock copy loop, NEVER calls mmu_map
    uc, SCR, EXIT, mcalls, stops = make_uc(cave_exec=False)
    uc.mem_write(flag_va, struct.pack("<I", 1))
    ysrc = SCR + 0x3000
    pkt = SCR + 0x4000
    for i in range(128):
        uc.mem_write(ysrc + i * 2, struct.pack("<H", 0x200 + i))
    uc.reg_write(UC_ARM_REG_R0, ysrc)
    uc.reg_write(UC_ARM_REG_R11, pkt)
    run_gate(uc, tr_syms["wfm2_cp_tramp_notify"], EXIT)
    assert len(mcalls) == 0
    assert struct.unpack("<H", uc.mem_read(pkt + 0x0a + 2 * 7, 2))[0] == 0x207
    assert struct.unpack("<I", uc.mem_read(flag_va, 4))[0] == 1
    results["concurrent_flag1_stock"] = "PASS"

    # 9. Fail-closed flag=3: mmu_map returns non-zero -> flag=3 sentinel, subsequent calls stay stock
    uc, SCR, EXIT, mcalls, stops = make_uc(cave_exec=False, mmu_ret=1)
    ysrc = SCR + 0x3000
    pkt = SCR + 0x4000
    for i in range(128):
        uc.mem_write(ysrc + i * 2, struct.pack("<H", 0x300 + i))
    uc.reg_write(UC_ARM_REG_R0, ysrc)
    uc.reg_write(UC_ARM_REG_R11, pkt)
    run_gate(uc, tr_syms["wfm2_cp_tramp_notify"], EXIT)
    assert len(mcalls) == 1
    assert struct.unpack("<I", uc.mem_read(flag_va, 4))[0] == 3
    assert struct.unpack("<H", uc.mem_read(pkt + 0x0a + 2 * 9, 2))[0] == 0x309
    # Second call must NOT invoke mmu_map
    uc.reg_write(UC_ARM_REG_R0, ysrc)
    uc.reg_write(UC_ARM_REG_R11, pkt)
    run_gate(uc, tr_syms["wfm2_cp_tramp_notify"], EXIT)
    assert len(mcalls) == 1
    assert struct.unpack("<I", uc.mem_read(flag_va, 4))[0] == 3
    results["fail_closed_flag3"] = "PASS"

    # 10. Apply -> putback exact SHA-256 round-trip on real cpapp-b.bin buffer
    orig_sha = sha256(cp_stock)
    buf = bytearray(cp_stock)
    t_off = tramp_va - CP_BASE
    c_off = cave_va - CP_BASE
    old_t = bytes(buf[t_off:t_off + len(cp_tramp)])
    old_c = bytes(buf[c_off:c_off + len(cp_ram)])
    assert old_t == b"\x00" * len(cp_tramp)
    assert old_c == b"\x00" * len(cp_ram)
    buf[t_off:t_off + len(cp_tramp)] = cp_tramp
    buf[c_off:c_off + len(cp_ram)] = cp_ram
    assert sha256(buf) != orig_sha
    buf[t_off:t_off + len(cp_tramp)] = old_t
    buf[c_off:c_off + len(cp_ram)] = old_c
    assert sha256(buf) == orig_sha
    results["putback_sha256_exact"] = f"PASS ({orig_sha[:16]}...)"

    return results


def build_target(spec: dict, fw_root: str, pr_c_ext: str, zig: str):
    key = spec["key"]
    tag = spec["tag"]
    model = spec["model"]
    fw = spec["firmware"]
    cp_path = sorted(glob.glob(os.path.join(fw_root, key, "**", "cpapp-b.bin"), recursive=True))[0]
    ap_path = sorted(glob.glob(os.path.join(fw_root, key, "**", "appFw.so"), recursive=True))[0]
    ver_path = sorted(glob.glob(os.path.join(fw_root, key, "**", "version.txt"), recursive=True))[0]
    ver_txt = open(ver_path).read().strip()
    assert ver_txt == spec["version_txt"], f"{key} version.txt mismatch: {ver_txt} != {spec['version_txt']}"

    cp_stock = open(cp_path, "rb").read()
    ap_stock = open(ap_path, "rb").read()

    # Verify all stock CP hook old bytes & AP guard old bytes!
    for hname, h in spec["cp_hooks"].items():
        got = cp_stock[h["va"] - CP_BASE:h["va"] - CP_BASE + 4].hex()
        assert got == h["old"], f"{key} CP hook {hname} @ {hex(h['va'])} mismatch: {got} != {h['old']}"
    for ag in spec["ap_guards"]:
        got = ap_stock[ag["va"]:ag["va"] + 4].hex()
        assert got == ag["old"], f"{key} AP guard {ag['name']} @ {hex(ag['va'])} mismatch: {got} != {ag['old']}"

    # Verify cave & tramp are 100% pure zero in stock cpapp-b.bin
    cave_va = spec["cp_cave_va"]
    tramp_va = spec["cp_tramp_va"]
    rw_va = spec["cp_rw_va"]
    flag_va = rw_va + 0x7f0
    assert cp_stock[cave_va - CP_BASE:cave_va - CP_BASE + 0x1000] == b"\x00" * 0x1000, f"{key} cave not pure zero"
    assert cp_stock[rw_va - CP_BASE:rw_va - CP_BASE + 0x1000] == b"\x00" * 0x1000, f"{key} rw not pure zero"

    # Compile wfm2_cp_ram_<tag>.bin
    build_tmp = os.path.join(BIN_DIR, "_tmp", tag)
    os.makedirs(build_tmp, exist_ok=True)
    ld_ram = os.path.join(build_tmp, "ram.ld")
    open(ld_ram, "w").write(open(os.path.join(SRC_DIR, "wfm2_cp_ram.ld.in")).read().replace("__CP_CAVE_VA__", hex(cave_va)))

    defs_ram = [
        f"-DWFM2_CP_STATE_VA={hex(rw_va)}u",
        f"-DOPD_PUB_REG={spec['opd_pub_reg']}",
        f"-DOPD_PUB_SRC_REG={spec['opd_pub_src_reg']}",
        f"-DOPD_PUB_STRB_OFF={hex(spec['opd_pub_strb_off'])}",
        f"-DVSYNC_ARM_CONT={hex(spec['cp_hooks']['vsync_arm']['cont'])}",
        f"-DNOTIFY_CONT={hex(spec['cp_hooks']['notify']['cont'])}",
        f"-DORIENT_RX_CONT={hex(spec['cp_hooks']['orient_rx']['cont'])}",
        f"-DORIENT_RX_FREE={hex(spec['cp_hooks']['orient_rx']['free_va'])}",
    ]
    for k, v in spec["symbols"].items():
        if k.startswith("WFM2_MMU_"):
            continue
        defs_ram.append(f"-D{k}={hex(v)}u")

    c_obj = os.path.join(build_tmp, "ram.o")
    s_obj = os.path.join(build_tmp, "hooks.o")
    ram_elf = os.path.join(build_tmp, "ram.elf")
    cflags = [zig, "cc", "-target", "thumb-freestanding-eabi", "-mcpu=cortex_a9", "-Os", "-ffreestanding", "-fno-builtin", "-fno-stack-protector", "-fno-exceptions", "-Wall", "-I" + SRC_DIR] + defs_ram
    run(cflags + ["-c", os.path.join(SRC_DIR, "wfm2_cp_ram.c"), "-o", c_obj])
    run(cflags + ["-c", os.path.join(SRC_DIR, "wfm2_cp_ram_hooks.S"), "-o", s_obj])
    run([zig, "ld.lld", "-T", ld_ram, "--gc-sections", "-o", ram_elf, s_obj, c_obj])
    ram_bin_path = os.path.join(BIN_DIR, f"wfm2_cp_ram_{tag}.bin")
    cp_ram, ram_lo = objcopy_raw_bin(ram_elf, ram_bin_path)
    assert ram_lo == cave_va and len(cp_ram) <= 0x1000, f"{key} ram bounds invalid: {hex(ram_lo)} len={len(cp_ram)}"
    cp_syms = extract_syms_from_elf(zig, ram_elf)

    # Compile wfm2_cp_tramp_<tag>.bin
    ld_tr = os.path.join(build_tmp, "tramp.ld")
    open(ld_tr, "w").write(open(os.path.join(SRC_DIR, "wfm2_cp_tramp.ld.in")).read().replace("__CP_TRAMP_VA__", hex(tramp_va)))
    defs_tr = [
        f"-DWFM2_UNLOCK_FLAG_VA={hex(flag_va)}",
        f"-DWFM2_MMU_CTX_VA={hex(spec['symbols']['WFM2_MMU_CTX_VA'])}",
        f"-DWFM2_MMU_MAP_VA={hex(spec['symbols']['WFM2_MMU_MAP_VA'])}",
        f"-DWFM2_RODATA_PAGE_VA={hex(cave_va)}",
        f"-DOPD_PUB_REG={spec['opd_pub_reg']}",
        f"-DOPD_PUB_SRC_REG={spec['opd_pub_src_reg']}",
        f"-DOPD_PUB_STRB_OFF={hex(spec['opd_pub_strb_off'])}",
        f"-DVSYNC_ARM_CONT={hex(spec['cp_hooks']['vsync_arm']['cont'])}",
        f"-DORIENT_RX_CONT={hex(spec['cp_hooks']['orient_rx']['cont'])}",
        f"-DNOTIFY_CONT={hex(spec['cp_hooks']['notify']['cont'])}",
        f"-DWFM2_TGT_OPD_PUBLISH={hex(cp_syms['wfm2_cp_opd_publish_hook'])}",
        f"-DWFM2_TGT_VSYNC_ARM={hex(cp_syms['wfm2_cp_vsync_arm_hook'])}",
        f"-DWFM2_TGT_VDF_DIV={hex(cp_syms['wfm2_cp_vdf_div_hook'])}",
        f"-DWFM2_TGT_ORIENT_RX={hex(cp_syms['wfm2_cp_orient_rx_hook'])}",
        f"-DWFM2_TGT_NOTIFY={hex(cp_syms['wfm2_cp_notify_hook'])}",
    ]
    tr_obj = os.path.join(build_tmp, "tramp.o")
    tr_elf = os.path.join(build_tmp, "tramp.elf")
    run([zig, "cc", "-target", "thumb-freestanding-eabi", "-mcpu=cortex_a9", "-Os", "-ffreestanding"] + defs_tr + ["-c", os.path.join(SRC_DIR, "wfm2_cp_tramp.S"), "-o", tr_obj])
    run([zig, "ld.lld", "-T", ld_tr, "--gc-sections", "-o", tr_elf, tr_obj])
    tr_bin_path = os.path.join(BIN_DIR, f"wfm2_cp_tramp_{tag}.bin")
    cp_tramp, tr_lo = objcopy_raw_bin(tr_elf, tr_bin_path)
    assert tr_lo == tramp_va and len(cp_tramp) <= spec["cp_tramp_max"], f"{key} tramp overflow: {len(cp_tramp)} > {spec['cp_tramp_max']}"
    assert cp_stock[tramp_va - CP_BASE:tramp_va - CP_BASE + len(cp_tramp)] == b"\x00" * len(cp_tramp), f"{key} tramp region not pure zero"
    tr_syms = extract_syms_from_elf(zig, tr_elf)

    # Check exact Thumb-2 branch encodings for all 5 CP hooks -> trampoline
    hook_map = [
        ("opd_publish", "wfm2_cp_gate_opd_publish"),
        ("vsync_arm",   "wfm2_cp_gate_vsync_arm"),
        ("vdf_div",     "wfm2_cp_gate_vdf_div"),
        ("notify",      "wfm2_cp_tramp_notify"),
        ("orient_rx",   "wfm2_cp_gate_orient_rx"),
    ]
    hook_records = []
    for hname, tsym in hook_map:
        h = spec["cp_hooks"][hname]
        tva = tr_syms[tsym] & ~1
        enc = encode_thumb_b_or_bl(h["va"], tva, h["is_bl"])
        hook_records.append({
            "name": hname,
            "va": hex(h["va"]),
            "is_bl": h["is_bl"],
            "old": h["old"],
            "new": enc.hex(),
            "tramp_sym": tsym,
            "tramp_va": hex(tva),
        })

    # Check zero undeclared overlaps against ALL pr_c targets for this body!
    pr_ranges = load_pr_c_ranges(pr_c_ext, model, fw)
    declared = set(spec["conflicts"])
    our_cp_writes = [
        (tramp_va, tramp_va + len(cp_tramp)),
        (cave_va, cave_va + len(cp_ram)),
        (flag_va, flag_va + 4),
    ]
    undeclared_overlaps = []
    declared_overlaps = []
    for sp, fn, a, e, ext, opk in pr_ranges:
        if sp != "cp":
            continue
        for oa, oe in our_cp_writes:
            if e > oa and a < oe:
                rec = {"ext": ext, "op": opk, "other": f"0x{a:x}..0x{e:x}", "ours": f"0x{oa:x}..0x{oe:x}"}
                if ext in declared:
                    declared_overlaps.append(rec)
                else:
                    undeclared_overlaps.append(rec)
    assert len(undeclared_overlaps) == 0, f"{key} UNDECLARED OVERLAPS: {undeclared_overlaps}"

    # Verify Unicorn ARMv7-A Thumb-2 (10/10 tests)
    u_res = verify_unicorn(spec, cp_stock, cp_ram, cp_tramp, cp_syms, tr_syms)
    passed = sum(1 for v in u_res.values() if str(v).startswith("PASS"))
    assert passed == 10, f"{key} Unicorn failed: {u_res}"

    # Build alext/1 target JSON matching ZV-E1_2.02.json schema (hooks guarded, not armed)
    cp_ops = [
        {"op": "guard", "space": "cp", "addr": hex(tramp_va), "bytes": "00" * 32},
        {"op": "guard", "space": "cp", "addr": hex(tramp_va + len(cp_tramp)), "bytes": "00" * 16},
        {"op": "guard", "space": "cp", "addr": hex(cave_va), "bytes": "00" * 32},
        {"op": "guard", "space": "cp", "addr": hex(flag_va), "bytes": "00000000"},
    ]
    for hname, _ in hook_map:
        h = spec["cp_hooks"][hname]
        cp_ops.append({"op": "guard", "space": "cp", "addr": hex(h["va"]), "bytes": h["old"]})
    cp_ops.append({
        "op": "write",
        "space": "cp",
        "addr": hex(tramp_va),
        "old": "00" * len(cp_tramp),
        "new": {"resource": f"wfm2-cp-tramp-{tag}", "transform": "bytes", "from": 0, "len": len(cp_tramp)},
    })
    cp_ops.append({
        "op": "write",
        "space": "cp",
        "addr": hex(cave_va),
        "old": "00" * len(cp_ram),
        "new": {"resource": f"wfm2-cp-ram-{tag}", "transform": "bytes", "from": 0, "len": len(cp_ram)},
    })

    modules = [{"name": f"wfm2_{tag}_cp_tramp_v1", "kind": "patchset", "ops": cp_ops}]
    if spec["ap_guards"]:
        ap_ops = [
            {"op": "guard", "space": "app", "file": "appFw.so", "addr": hex(ag["va"]), "bytes": ag["old"]}
            for ag in spec["ap_guards"]
        ]
        modules.append({"name": f"wfm2_{tag}_ap_guard_v1", "kind": "patchset", "ops": ap_ops})

    target_json = {
        "$schema": "../../../schemas/alext-target.schema.json",
        "model": model,
        "firmware": fw,
        "version_txt": ver_txt,
        "core_api_min": 4,
        "modules": modules,
    }
    tgt_path = os.path.join(TGT_DIR, f"{model}_{fw}.json")
    json.dump(target_json, open(tgt_path, "w"), indent=2)
    open(tgt_path, "a").write("\n")

    return {
        "model": model,
        "firmware": fw,
        "version_txt": ver_txt,
        "gen": spec["gen"],
        "mode": "CP-only (opt-in trampoline+payload; AP hooks guarded)",
        "status": "OFFLINE-EMULATED ONLY",
        "cp_sha256_16": sha256(cp_stock)[:16],
        "ap_sha256_16": sha256(ap_stock)[:16],
        "cp_tramp_va": hex(tramp_va),
        "cp_tramp_bytes": len(cp_tramp),
        "cp_tramp_max": spec["cp_tramp_max"],
        "cp_tramp_spare": spec["cp_tramp_max"] - len(cp_tramp),
        "cp_tramp_sha256": sha256(cp_tramp),
        "cp_cave_va": hex(cave_va),
        "cp_ram_bytes": len(cp_ram),
        "cp_ram_sha256": sha256(cp_ram),
        "cp_rw_va": hex(rw_va),
        "cp_unlock_flag_va": hex(flag_va),
        "conflicts": spec["conflicts"],
        "undeclared_overlaps": len(undeclared_overlaps),
        "declared_overlap_count": len(declared_overlaps),
        "unicorn_passed": passed,
        "unicorn_total": 10,
        "unicorn_results": u_res,
        "symbols": {k: hex(v) for k, v in spec["symbols"].items()},
        "cp_hooks": hook_records,
        "ap_guards": [{"name": a["name"], "va": hex(a["va"]), "old": a["old"]} for a in spec["ap_guards"]],
        "ap_note": spec["ap_note"],
        "target_file": f"targets/{model}_{fw}.json",
        "tramp_bin": f"bin/wfm2_cp_tramp_{tag}.bin",
        "ram_bin": f"bin/wfm2_cp_ram_{tag}.bin",
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--fw-root", default=os.environ.get("ALPK_FW_ROOT", ""))
    ap.add_argument("--pr-c-ext", default=os.environ.get("ALPK_PR_C_EXT", ""))
    ap.add_argument("--zig", default=os.environ.get("ZIG_BIN", "python-zig"))
    ap.add_argument("--only", nargs="*", default=None)
    args = ap.parse_args()
    if not args.fw_root or not args.pr_c_ext:
        raise SystemExit("Pass --fw-root and --pr-c-ext (or set ALPK_FW_ROOT / ALPK_PR_C_EXT)")

    os.makedirs(BIN_DIR, exist_ok=True)
    os.makedirs(TGT_DIR, exist_ok=True)
    manifest = {
        "schema": 1,
        "extension": "maximapple.waveform-v2",
        "status": "OFFLINE-EMULATED ONLY — not yet tested on physical hardware",
        "note": "All 7 targets are staged as opt-in CP-only (trampoline + payload) with read-only AP guards; ZV-E1_2.02 untouched (handled by sibling worker).",
        "targets": {},
    }
    total_tests = 0
    for spec in TARGETS:
        if args.only and spec["key"] not in args.only:
            continue
        res = build_target(spec, args.fw_root, args.pr_c_ext, args.zig)
        manifest["targets"][f"{res['model']}_{res['firmware']}"] = res
        total_tests += res["unicorn_passed"]
        print(
            f"PASS {res['model']:10s} {res['firmware']} | tramp={res['cp_tramp_bytes']}/{res['cp_tramp_max']} B "
            f"(+{res['cp_tramp_spare']} B) @ {res['cp_tramp_va']} | ram={res['cp_ram_bytes']} B @ {res['cp_cave_va']} | "
            f"rw={res['cp_rw_va']} | unicorn={res['unicorn_passed']}/{res['unicorn_total']} | "
            f"conflicts={res['conflicts']} | undecl_ov={res['undeclared_overlaps']}"
        )
    # Remove temp build artifacts
    import shutil
    shutil.rmtree(os.path.join(BIN_DIR, "_tmp"), ignore_errors=True)
    manifest["total_staged"] = len(manifest["targets"])
    manifest["total_unicorn_passed"] = total_tests
    manifest["total_unicorn_tests"] = len(manifest["targets"]) * 10
    mpath = os.path.join(ROOT_DIR, "manifest.json")
    json.dump(manifest, open(mpath, "w"), indent=2)
    open(mpath, "a").write("\n")
    print(f"\nDONE: {manifest['total_staged']}/7 staged, {total_tests}/{len(manifest['targets'])*10} Unicorn ARMv7-A Thumb-2 PASS, 0 undeclared overlaps.")


if __name__ == "__main__":
    main()
