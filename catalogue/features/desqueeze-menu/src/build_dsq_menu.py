#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 Maximapple
# Based on Arcane Lantern's dsqmenu_c2_v1 / dsqmenu_v7 (https://github.com/ArcaneLantern)
# and ZV-E1 port dsqmenu_zv_v1, GPL-3.0-only.

"""Reproducible builder for the shared freestanding PIC AArch64 De-Squeeze menu block (dsq_menu.c).

Compiles dsq_menu.c with `sys.executable -m ziglang cc` for each supported camera body using
addresses verified directly against that body's own appFw.so, libObj.so and cpapp-b.bin in
--firmware-root (or $AL_FIRMWARE_ROOT), emits recipe inputs JSON, and invokes
catalogue/features/desqueeze-menu/recipe.py build.

Dependencies (src/ only; catalogue/tools and catalogue/tests remain stdlib-only):
  ziglang, pyelftools, capstone

Usage:
  python catalogue/features/desqueeze-menu/src/build_dsq_menu.py --firmware-root DIR
  python catalogue/features/desqueeze-menu/src/build_dsq_menu.py --firmware-root DIR --body ILCE-7CR/2.01
"""

import argparse
import hashlib
import io
import json
import os
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

import capstone as C
from elftools.elf.elffile import ELFFile

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
REPO = HERE.parents[3]
SRC_C = HERE / "dsq_menu.c"
RECIPE = REPO / "catalogue" / "features" / "desqueeze-menu" / "recipe.py"
ZIG = [sys.executable, "-m", "ziglang"]

CP_BASE = 0x108000
N = 9
NAMES = ["3:2", "2:1", "2.25:1", "2.4:1", "2.55:1",
         "9:8 (1.33x turned)", "1:1 (1.5x turned)", "15:16 (1.6x turned)", "15:17 (1.7x turned)"]
RATIOS = [(9, 16), (1, 2), (4, 9), (5, 12), (20, 51), (8, 9), (1, 1), (16, 15), (17, 15)]
FITS = [0, 3, 3, 3, 3, 2, 2, 2, 2]
RECTS = [(0, 0, 640, 480), (0, 60, 640, 360), (0, 80, 640, 320), (0, 90, 640, 300), (0, 99, 640, 282),
         (80, 0, 480, 480), (107, 0, 426, 480), (120, 0, 400, 480), (132, 0, 375, 480)]
STOCK_T = (0, 38, 640, 404)
ST_STOCK = (0, 0, 640, 480)
SS_STOCK, SS_ON = 0x2000D101, 0x2000E001

bw = lambda n, d: (0x0E00F04F | (n << 16), 0x2000BF08 | (d << 16))
sk_uncond = lambda n, d: (0x0E00F04F | (n << 16), 0x0000F04F | (d << 16))
w2 = lambda r: (r[1] << 16 | r[0], r[3] << 16 | r[2])
line_of = lambda a: a & ~0x3F

# Verified per-body tables (every address checked against the body's own binaries on build).
# Existing 5 upstream camera files (ILCE-7M4/6.02, ILCE-7CM2/2.01, ILME-FX2/1.01, ZV-E1/2.02,
# ZV-E10M2/1.02) are never modified by this builder.
BODIES = {
    "ILCE-7CR/2.01": dict(
        fw_dir="a7cr_201",
        design="dsqmenu_7cr_v1",
        magic=0x52435144,  # "DQCR"
        rw_delta=0x10000,
        row_style="0xb8",
        row_bytes=0xB8,
        row_text=0x08,
        row_help=0x10,
        row_flags=0x20,
        col=9,
        dsq_shown=False,
        option_index=0x51C7168,
        options=5424,
        leaf=0x5A10C08,
        leaf_number=1057,
        dsq_group=1044,
        dsq_setting=0x7E8,
        rows=(3163, 3164, 3165),
        donors=(1551, 1550, 1549, 1548, 1547, 1546),
        donor_setting=0x638,
        donor_group=417,
        group_array=0x3DD2E50,
        group_container=0x7602F70,
        event_array=0x3DE07D8,
        event_pairs=576,
        event_container=0x7603030,
        ev_on=0x21600A4,
        ev_off=0x21600A5,
        ev_none=0x20000001,
        ev_mid=1031,
        ev_leaf=0x5A28BA8,
        key_screen=(0x4B7, 0xD4),
        stock_cb={0x58: 0x59AB578, 0x70: 0x1BF21C0, 0x78: 0x1BA4750, 0x80: 0x1C132F0, 0x88: 0x1C2740C, 0xA8: 0x1BA4670},
        ck=dict(table=0x3E3A5A8, tabs=6, group=0x3EADD50, menu_group=0x38, count=0x3EADD58, count0=4,
                item=0x3EAE19C, item_bytes=0x110, like_off=2, like_index=0x41F, index=0x421, mode="full14"),
        text={"3:2": 0x200A094, "2:1": 0x21C6193, "2.39:1": 0x21C6195},
        funcs=dict(dlsym=0x165E8F0, system_mode=0x285F404, vdf_layout=0x34C6400, sony_get=0x1BA4750, sony_commit=0x1C2740C, sony_set=0x1C132F0),
        libobj=dict(inst=0x174F78, mktext=0x12459C, impl=0x2EC9B8),
        shared_ratio=False,
        cp=dict(fit=0x1F8F18, ratio=0x1F9140, layout=0x1F9244, on_check=0x6E334C, calculator=0x6CE556,
                A=0x1F8F6C, B=0x1F9174, SS=0x1F8F1C, SF=0x1F8F80, SJ=0x1F9154, SJ_byte=0x1F9157, SJ_on=0x18,
                SK_ins=0x1F9186, SK=0x1F9188,
                T=(0xEC315C, 0xEC31D4, 0xEC324C), ST=(0xEC3144, 0xEC31BC, 0xEC3234)),
        lines=[
            ("A", 0x1F8F6C, 1, (-3, -2, -1, 1)),
            ("B", 0x1F9174, 2, (-3, -2, -1, 2)),
            ("T0", 0xEC315C, 2, (-1, 2, 3, 4)),
            ("T1", 0xEC31D4, 2, (-1, 2, 3, 4)),
            ("T2", 0xEC324C, 2, (2, 3, 4, 5)),
            ("SS", 0x1F8F1C, 1, (-3, -2, -1, 1)),
            ("SF", 0x1F8F80, 3, (3, 4, 5, 6)),
            ("SK", 0x1F9188, 2, (-2, -1, 2, 3)),
            ("SJ", 0x1F9154, 1, (-3, -2, -1)),
            ("ST0", 0xEC3144, 1, (2, 3, 4)),
            ("ST0b", 0xEC3148, 1, (1, 2, 3)),
            ("ST1", 0xEC31BC, 1, (-3, -2, -1)),
            ("ST1b", 0xEC31C0, 1, (2, 3, 4)),
            ("ST2", 0xEC3234, 2, (-2, -1, 2)),
        ],
        note=("OFFLINE-EMULATED ONLY — not yet tested on physical hardware. "
              "Port of Arcane Lantern's ILCE-7CM2/2.01 De-Squeeze menu (dsqmenu_c2_v1) to ILCE-7CR/2.01, "
              "compiled from the shared freestanding PIC AArch64 source src/dsq_menu.c (loader code + data slots). "
              "Nine choices for movie and stills, column 9, Display Option custom key (key screen 0x4b7 -> 0xd4). "
              "Sony's native De-Squeeze commit/apply/setter paths are never referenced or called; only Sony's getter "
              "(0x1ba4750) is read diagnostically after an 8-word guard check. Coprocessor sites (3 frame tables) "
              "verified against unpacked cpapp-b.bin and Thumb-2 Unicorn emulation (CONTRIBUTING.md Rule 6)."),
    ),
    "ILCE-7SM3/5.01": dict(
        fw_dir="a7s3_501",
        design="dsqmenu_7sm3_v1",
        magic=0x33535144,  # "DQS3"
        rw_delta=0x10000,
        row_style="0x80",
        row_bytes=0x80,
        row_text=0x08,
        row_help=0x10,
        row_flag_off=0x6A,
        col=1,
        dsq_shown=True,
        option_index=0x5048D48,
        options=5591,
        leaf=0x585FFB8,
        leaf_number=1085,
        dsq_group=1066,
        dsq_setting=0x815,
        rows=(3273, 3274, 3275),
        donors=(1646, 1645, 1644, 1643, 1642, 1641),
        donor_setting=0x65D,
        donor_group=431,
        dsq_inh_slots=(0x507EBB8, 0x507EBC0, 0x507EBC8),
        donor_inh_slots=(0x507C398, 0x507C3A0, 0x507C3A8, 0x507C3B0, 0x507C3B8, 0x507C3C0),
        group_array=0x3E2C768,
        group_container=0x75AAFB8,
        event_array=0x3E3A7C8,
        event_pairs=604,
        event_container=0x75AB078,
        ev_on=0x21600AC,
        ev_off=0x21600AD,
        ev_none=0x20000001,
        ev_mid=1051,
        ev_leaf=0x586D368,
        key_screen=(0x4CF, 0xD4),
        stock_cb={0x58: 0x3F66038, 0x70: 0x1C5DD98, 0x78: 0x1C0D5F0, 0x80: 0x1C800D4, 0x88: 0x1C94CF4, 0xA8: 0x1C0D510},
        ck=dict(table=0x3E99B90, tabs=6, group=0x3F1A108, menu_group=0x3A, count=0x3F1A110, count0=5,
                item=0x3F1A6A0, item_bytes=0x11C, like_off=3, like_index=0x43B, index=0x43D, mode="a7iv_tail"),
        text={"3:2": 0x200A094, "2:1": 0x21C6193, "2.39:1": 0x21C6195},
        funcs=dict(dlsym=0x16D8D60, system_mode=0x28A1408, vdf_layout=0x34FA5D0, sony_get=0x1C0D5F0, sony_commit=0x1C94CF4, sony_set=0x1C800D4),
        libobj=dict(inst=0x170B60, mktext=0x1200F0, impl=0x2D2160),
        shared_ratio=False,
        cp=dict(fit=0x1E4C28, ratio=0x1E4F64, layout=0x1E5068, on_check=0x625856, calculator=0x1E4E50,
                A=0x1E4C7C, B=0x1E4F98, SS=0x1E4C2C, SF=0x1E4C90, SJ=0x1E4F78, SJ_byte=0x1E4F7B, SJ_on=0x18,
                SK_ins=0x1E4FAA, SK=0x1E4FAC,
                T=(0xD4D784, 0xD4D7FC, 0xD4D874), ST=(0xD4D76C, 0xD4D7E4, 0xD4D85C)),
        lines=[
            ("A", 0x1E4C7C, 1, (-3, -2, -1)),
            ("B", 0x1E4F98, 2, (-1, 2, 3)),
            ("T0", 0xD4D784, 2, (2, 3, 4, 5)),
            ("T1", 0xD4D7FC, 1, (-3, -2, -1)),
            ("T1b", 0xD4D800, 1, (1, 2, 3)),
            ("T2", 0xD4D874, 2, (-2, -1, 2)),
            ("SS", 0x1E4C2C, 1, (-3, -2, -1, 1)),
            ("SF", 0x1E4C90, 3, (3, 4, 5, 6)),
            ("SK", 0x1E4FAC, 2, (-2, -1, 2, 3)),
            ("SJ", 0x1E4F78, 1, (-3, -2, -1)),
            ("ST0", 0xD4D76C, 1, (-3, -2, -1)),
            ("ST0b", 0xD4D770, 1, (-4, -3, -2)),
            ("ST1", 0xD4D7E4, 2, (-2, -1, 2)),
            ("ST2", 0xD4D85C, 2, (-2, -1, 2, 3)),
        ],
        note=("OFFLINE-EMULATED ONLY — not yet tested on physical hardware. "
              "Port of Arcane Lantern's ILCE-7M4/6.02 menu layout (0x80-byte rows, separate inhibit pointer table) "
              "paired with the 9-choice conditional moveq coprocessor design (dsqmenu_c2_v1) for ILCE-7SM3/5.01, "
              "compiled from the shared freestanding PIC AArch64 source src/dsq_menu.c (loader code + data slots). "
              "Nine choices for movie and stills, column 1, Display Option custom key (key screen 0x4cf -> 0xd4). "
              "Sony's native De-Squeeze commit/apply/setter paths are never referenced or called; only Sony's getter "
              "(0x1c0d5f0) is read diagnostically after an 8-word guard check. Coprocessor sites (3 frame tables) "
              "verified against unpacked cpapp-b.bin and Thumb-2 Unicorn emulation (CONTRIBUTING.md Rule 6)."),
    ),
    "ILCE-7RM5/4.00": dict(
        fw_dir="a7r5_400",
        design="dsqmenu_7r5_v1",
        magic=0x35525144,  # "DQR5"
        rw_delta=0x10000,
        row_style="0x80",
        row_bytes=0x80,
        row_text=0x08,
        row_help=0x10,
        row_flag_off=0x6A,
        col=1,
        dsq_shown=True,
        option_index=0x5030590,
        options=5591,
        leaf=0x5848FB8,
        leaf_number=1085,
        dsq_group=1066,
        dsq_setting=0x815,
        rows=(3273, 3274, 3275),
        donors=(1646, 1645, 1644, 1643, 1642, 1641),
        donor_setting=0x65D,
        donor_group=431,
        dsq_inh_slots=(0x5066400, 0x5066408, 0x5066410),
        donor_inh_slots=(0x5063BE0, 0x5063BE8, 0x5063BF0, 0x5063BF8, 0x5063C00, 0x5063C08),
        group_array=0x3E1C7B0,
        group_container=0x7545FE0,
        event_array=0x3E2A810,
        event_pairs=604,
        event_container=0x75460A0,
        ev_on=0x21600AC,
        ev_off=0x21600AD,
        ev_none=0x20000001,
        ev_mid=1051,
        ev_leaf=0x5856368,
        key_screen=(0x4CF, 0xD4),
        stock_cb={0x58: 0x3F56080, 0x70: 0x1C5FE6C, 0x78: 0x1C0F6C4, 0x80: 0x1C821A8, 0x88: 0x1C96DC8, 0xA8: 0x1C0F5E4},
        ck=dict(table=0x3E89BD8, tabs=6, group=0x3F0A150, menu_group=0x3A, count=0x3F0A158, count0=5,
                item=0x3F0A6E8, item_bytes=0x11C, like_off=3, like_index=0x43B, index=0x43D, mode="a7iv_tail"),
        text={"3:2": 0x200A094, "2:1": 0x21C6193, "2.39:1": 0x21C6195},
        funcs=dict(dlsym=0x16DAC90, system_mode=0x28A3C28, vdf_layout=0x35016CC, sony_get=0x1C0F6C4, sony_commit=0x1C96DC8, sony_set=0x1C821A8),
        libobj=dict(inst=0x170ACC, mktext=0x12005C, impl=0x2D2160),
        shared_ratio=True,
        cp=dict(fit=0x1F0E54, ratio=0x1F107C, layout=0x1F116C, on_check=None, calculator=None,
                A=0x1F0EA8, B=0x1F10B0, SS=0x1F0E58, SF=0x1F0EBC, SJ=0x1F1090, SJ_on_byte=0x0F,
                SK_ins=0x1F10B0, SK=0x1F10B0,
                T=(0xE897D4, 0xE8984C, 0xE898C4), ST=(0xE897BC, 0xE89834, 0xE898AC)),
        lines=[
            ("A", 0x1F0EA8, 1, (-3, -2, -1, 1)),
            ("T0", 0xE897D4, 2, (-2, -1, 2, 3)),
            ("T1", 0xE8984C, 2, (-2, -1, 2, 3)),
            ("T2", 0xE898C4, 2, (2, 3, 4, 5)),
            ("SS", 0x1F0E58, 1, (-3, -2, -1, 1)),
            ("SF", 0x1F0EBC, 1, (-3, -2, -1)),
            ("SFb", 0x1F0EC0, 2, (2, 3, 4, 5)),
            ("SK", 0x1F10B0, 2, (-2, -1, 2, 3)),
            ("SJ", 0x1F1090, 2, (-2, -1, 2, 3)),
            ("ST0", 0xE897BC, 1, (-3, -2, -1)),
            ("ST0b", 0xE897C0, 1, (2, 3, 4)),
            ("ST1", 0xE89834, 2, (-2, -1, 2)),
            ("ST2", 0xE898AC, 2, (-2, -1, 2, 3)),
        ],
        note=("OFFLINE-EMULATED ONLY — not yet tested on physical hardware. "
              "Port of Arcane Lantern's ILCE-7M4/6.02 menu layout (0x80-byte rows, separate inhibit pointer table) "
              "to ILCE-7RM5/4.00, compiled from the shared freestanding PIC AArch64 source src/dsq_menu.c "
              "(loader code + data slots). Nine choices for movie and stills, column 1, Display Option custom key "
              "(key screen 0x4cf -> 0xd4). On this body's cpapp-b.bin, layout 0x1f116c calls ratio 0x1f107c directly "
              "(no native coprocessor de-squeeze calculator), and SJ redirects both tbb[1] (stills) and tbb[2] (movie) "
              "to SK_ins (0x1f10b0, mov.w lr, #n; mov.w r0, #d); SF straddles a 64-byte line and is split into SF + SFb. "
              "Sony's native De-Squeeze commit/apply/setter paths are never referenced or called; only Sony's getter "
              "(0x1c0f6c4) is read diagnostically after an 8-word guard check. Coprocessor sites (3 frame tables) "
              "verified against unpacked cpapp-b.bin and Thumb-2 Unicorn emulation (CONTRIBUTING.md Rule 6)."),
    ),
}


class MiniElf:
    def __init__(self, path):
        self.b = Path(path).read_bytes()
        phoff = struct.unpack_from("<Q", self.b, 0x20)[0]
        phentsize, phnum = struct.unpack_from("<HH", self.b, 0x36)
        self.loads = []
        for i in range(phnum):
            t, _fl, off, va, _pa, fs, _ms, _al = struct.unpack_from("<IIQQQQQQ", self.b, phoff + i * phentsize)
            if t == 1:
                self.loads.append((va, off, fs))
        shoff = struct.unpack_from("<Q", self.b, 0x28)[0]
        es, n, si = struct.unpack_from("<HHH", self.b, 0x3A)
        secs = [struct.unpack_from("<IIQQQQIIQQ", self.b, shoff + i * es) for i in range(n)]
        nm = lambda s: self.b[secs[si][4] + s:self.b.index(b"\0", secs[si][4] + s)].decode()
        rela = [s for s in secs if nm(s[0]) == ".rela.dyn"][0]
        self.rel = {}
        for o in range(rela[4], rela[4] + rela[5], 24):
            off, info, add = struct.unpack_from("<QQq", self.b, o)
            if (info & 0xFFFFFFFF) == 1027:
                self.rel[off] = add

    def off(self, va):
        for v, o, fs in self.loads:
            if v <= va < v + fs:
                return va - v + o
        raise KeyError(hex(va))

    def at(self, va, n):
        o = self.off(va)
        return self.b[o:o + n]

    def u16(self, va):
        return struct.unpack_from("<H", self.b, self.off(va))[0]

    def u32(self, va):
        return struct.unpack_from("<I", self.b, self.off(va))[0]


def find_fw_file(fw_root, fw_dir, name):
    hits = sorted(Path(fw_root, fw_dir).rglob(name))
    assert len(hits) == 1, (fw_dir, name, hits)
    return hits[0]


def load_body_files(fw_root, T):
    e = MiniElf(find_fw_file(fw_root, T["fw_dir"], "appFw.so"))
    lib = MiniElf(find_fw_file(fw_root, T["fw_dir"], "libObj.so"))
    cp = find_fw_file(fw_root, T["fw_dir"], "cpapp-b.bin").read_bytes()
    return e, lib, cp


def cp_u32(cp, a):
    return struct.unpack_from("<I", cp, a - CP_BASE)[0]


def row_map(e, T):
    aliases = list(T["rows"]) + list(T["donors"])
    oi = T["option_index"]
    rows = {}
    for k in range(T["options"]):
        a = struct.unpack_from("<i", e.at(oi + 16 * k, 4))[0]
        if a in aliases:
            rows[a] = e.rel[oi + 16 * k + 8]
    assert sorted(rows) == sorted(aliases), (sorted(rows), sorted(aliases))
    return rows, aliases


def sk_words(T, cp):
    a = T["cp"]["SK_ins"]
    if T["shared_ratio"]:
        base = bytearray(cp[a - CP_BASE:a + 8 - CP_BASE])
        out = [struct.unpack_from("<II", base, 0)]
        for k in range(1, N):
            n, d = RATIOS[k]
            out.append(sk_uncond(n, d))
        return out
    base = bytearray(cp[a - 2 - CP_BASE:a + 10 - CP_BASE])
    out = []
    for k in range(N):
        b = bytearray(base)
        if k:
            n, d = RATIOS[k]
            b[2:6] = bytes([0x4F, 0xF0, n, 0x0E])
            b[6:10] = bytes([0x4F, 0xF0, d, 0x00])
        out.append(struct.unpack_from("<II", b, 4))
    return out


def candidates(T, cp):
    cpd = T["cp"]
    st = [ST_STOCK] + RECTS[1:]
    out = {"A": [(f,) for f in FITS]}
    if not T["shared_ratio"]:
        out["B"] = [bw(*RATIOS[k]) for k in range(N)]
    for i in range(len(cpd["T"])):
        w = w2(RECTS[0])
        # Support split T entry (e.g. T1 + T1b)
        tn = "T%d" % i
        tnb = tn + "b"
        names = [d[0] for d in T["lines"]]
        if tnb in names:
            out[tn] = [(w2(r)[0],) for r in RECTS] + [(w2(STOCK_T)[0],)]
            out[tnb] = [(w2(r)[1],) for r in RECTS] + [(w2(STOCK_T)[1],)]
        else:
            out[tn] = [w2(r) for r in RECTS] + [w2(STOCK_T)]
    names = [d[0] for d in T["lines"]]
    out["SS"] = [(SS_STOCK,)] + [(SS_ON,)] * (N - 1)
    if "SFb" in names:
        out["SF"] = [(3,)] + [(f,) for f in FITS[1:]]
        out["SFb"] = [(0, 2)] + [(f, f) for f in FITS[1:]]
    else:
        out["SF"] = [(3, 0, 2)] + [(f, f, f) for f in FITS[1:]]
    out["SK"] = sk_words(T, cp)
    if T["shared_ratio"]:
        w0, w1 = cp_u32(cp, cpd["SJ"]), cp_u32(cp, cpd["SJ"] + 4)
        on = cpd["SJ_on_byte"]
        s0 = (w0 & 0x00FFFFFF) | (on << 24)
        s1 = (w1 & 0xFFFFFF00) | on
        out["SJ"] = [(w0, w1)] + [(s0, s1)] * (N - 1)
    else:
        sj = cp_u32(cp, cpd["SJ"])
        sj_on = (sj & 0x00FFFFFF) | (cpd["SJ_on"] << 24)
        out["SJ"] = [(sj,)] + [(sj_on,)] * (N - 1)
    for i in range(len(cpd["ST"])):
        sn = "ST%d" % i
        snb = sn + "b"
        if snb in names:
            out[sn] = [(w2(r)[0],) for r in st]
            out[snb] = [(w2(r)[1],) for r in st]
        else:
            out[sn] = [w2(r) for r in st]
    return out


def descriptors(T, cp):
    cand = candidates(T, cp)
    sites = set()
    for _name, first, nw, _g in T["lines"]:
        sites |= {first + 4 * i for i in range(nw)}
    out = []
    for name, first, nw, guards in T["lines"]:
        ln, base = line_of(first), (first & 0x3F) // 4
        assert first % 4 == 0 and base + nw <= 16, (name, hex(first), base, nw)
        g = []
        for o in guards:
            a = first + 4 * o
            assert line_of(a) == ln and a not in sites, (name, o, hex(a))
            g.append((o, cp_u32(cp, a)))
        cs = cand[name]
        assert all(len(c) == nw for c in cs), name
        held = tuple(cp_u32(cp, first + 4 * i) for i in range(nw))
        if name == "A":
            stock_k = 1
        elif name.startswith("T") and not name.startswith("ST"):
            stock_k = N
        else:
            stock_k = 0
        assert held == tuple(cs[stock_k]), (name, [hex(x) for x in held], [hex(x) for x in cs[stock_k]])
        out.append((name, ln, base, g, cs))
    return out


def make_pool(desc):
    words, at = [], {}

    def put(seq):
        seq = tuple(x & 0xFFFFFFFF for x in seq)
        if seq not in at:
            at[seq] = len(words)
            words.extend(seq)
        return at[seq]

    rows = []
    for name, ln, base, g, cs in desc:
        gi = put(x for o, v in g for x in (o, v))
        ci = put(x for c in cs for x in c)
        rows.append((name, ln, base, len(g), len(cs), len(cs[0]), gi, ci))
    assert len(words) < 0x10000
    return words, rows


def make_labels(T, rows):
    lab = [(T["rows"][2], "2.25:1")] + list(zip(T["donors"][1:], ["2.55:1", "1.33V", "1.5V", "1.6V", "1.7V"]))
    out = []
    for alias, text in lab:
        r = rows[alias]
        # Read from MiniElf caller
        out.append((r, alias, text))
    return out


def check_firmware(T, e, lib, cp, rows):
    # Verify leaf callbacks, events, screens, count, and visibility
    L = T["leaf"]
    assert {k: e.rel[L + k] for k in T["stock_cb"]} == T["stock_cb"], "leaf callback mismatch"
    assert e.u32(L + 0x54) == 3
    assert struct.unpack_from("<II", e.at(L + 0x18, 8)) == (T["ev_none"], T["ev_none"])
    assert e.u32(L + 0x24) == T["key_screen"][0]
    assert e.u32(L + 0x64) == T["dsq_setting"]
    assert e.u16(L + 0x2C + 2 * T["col"]) == (1 if T["dsq_shown"] else 0)
    ev = T["ev_leaf"]
    assert struct.unpack_from("<II", e.at(ev + 0x18, 8)) == (T["ev_on"], T["ev_off"])
    assert e.u16(ev + 0x2C + 2 * T["col"]) == 0
    # Verify sony_get prologue (read-only diagnostic)
    md64 = C.Cs(C.CS_ARCH_ARM64, C.CS_MODE_ARM)
    f = T["funcs"]
    g = [(x.mnemonic, x.op_str) for x in md64.disasm(e.at(f["sony_get"], 56), f["sony_get"])]
    assert g[5][0] == "bl" and g[6][0] == "bl" and g[7] == ("ldr", "w20, [x0]") and g[13] == ("ret", ""), g[:14]
    # Verify libObj.so sys_getInstance + impl
    li = [(x.mnemonic, x.op_str) for x in md64.disasm(lib.at(T["libobj"]["inst"], 28), T["libobj"]["inst"])]
    assert li[0][0] == "adrp" and li[1][0] == "ldr" and li[6] == ("ret", ""), li
    impl = int(li[0][1].split("#")[1], 16) + int(li[1][1].split("#")[1].rstrip("]"), 16)
    assert impl == T["libobj"]["impl"], (hex(impl), hex(T["libobj"]["impl"]))
    # Verify group/event arrays
    grp = {struct.unpack_from("<i", e.at(T["group_array"] + 8 * j, 4))[0]:
           struct.unpack_from("<i", e.at(T["group_array"] + 8 * j + 4, 4))[0] for j in range(T["options"])}
    assert all(grp[a] == T["donor_group"] for a in T["donors"])
    assert all(grp[a] == T["dsq_group"] for a in T["rows"])
    evs = [struct.unpack_from("<ii", e.at(T["event_array"] + 8 * k, 8)) for k in range(T["event_pairs"])]
    assert [v for k, v in evs if k in (T["ev_on"], T["ev_off"])] == [T["ev_mid"], T["ev_mid"]]
    # Verify Thumb-2 SK_ins / B encoding
    md_t = C.Cs(C.CS_ARCH_ARM, C.CS_MODE_THUMB)
    cpd = T["cp"]
    for k in range(1, N):
        n, d = RATIOS[k]
        if T["shared_ratio"]:
            got = [(i.mnemonic, i.op_str) for i in md_t.disasm(struct.pack("<II", *sk_uncond(n, d)), cpd["SK_ins"])]
        else:
            code = cp[cpd["B"] - 2 - CP_BASE:cpd["B"] - CP_BASE] + struct.pack("<II", *bw(n, d))
            got = [(i.mnemonic, i.op_str) for i in md_t.disasm(code, cpd["B"] - 2)]
        assert len(got) >= 2 and any("lr" in o for _, o in got) and any("r0" in o for _, o in got), (k, got)


def format_pool_h(model_fw, T, e, lib, words, desc_rows, aliases, lab):
    hx = lambda ws: ", ".join("0x%08x" % (w & 0xFFFFFFFF) for w in ws)
    f = T["funcs"]
    names = [r[0] for r in desc_rows]
    sf_last = names.index("SFb") if "SFb" in names else names.index("SF")
    t_last = max(i for i, nm in enumerate(names) if nm.startswith("T"))
    st_last = max(i for i, nm in enumerate(names) if nm.startswith("ST"))
    g_inst = struct.unpack("<7I", lib.at(T["libobj"]["inst"], 28))
    g_mktext = struct.unpack("<8I", lib.at(T["libobj"]["mktext"], 32))
    g_sget = struct.unpack("<8I", e.at(f["sony_get"], 32))
    enum_items = ["D_%s = %d" % (nm.upper(), i) for i, nm in enumerate(names)]
    enum_items += ["D_SFLAST = %d" % sf_last, "D_TLAST = %d" % t_last, "D_STLAST = %d" % st_last]
    if T["shared_ratio"]:
        enum_items.append("D_B = %d" % names.index("SK"))
    lines = [
        "/* Generated by build_dsq_menu.py (%s). Do not edit. */" % model_fw,
        "#define MAGIC 0x%08xu" % T["magic"],
        "#define APPFW_DLSYM       0x%xUL" % f["dlsym"],
        "#define APPFW_SYSTEM_MODE 0x%xUL" % f["system_mode"],
        "#define APPFW_VDF_LAYOUT  0x%xUL" % f["vdf_layout"],
        "#define SONY_GET          0x%xUL" % f["sony_get"],
        "#define ROW_TEXT          0x%xu" % T["row_text"],
        "#define ROW_HELP          0x%xu" % T["row_help"],
        "#define LIBOBJ_INST       0x%xUL" % T["libobj"]["inst"],
        "#define LIBOBJ_MKTEXT     0x%xUL" % T["libobj"]["mktext"],
        "#define LIBOBJ_IMPL       0x%xUL" % T["libobj"]["impl"],
        "#define SHARED_RATIO      %d" % (1 if T["shared_ratio"] else 0),
        "#define STATES %du" % N,
        "#define NLABELS %du" % len(lab),
        "#define NDESC %d" % len(desc_rows),
        "enum { %s };" % ", ".join(enum_items),
        "static const u32 POOL[%d] = {\n    %s,\n};" % (len(words), hx(words)),
        "static const struct desc DESC[NDESC] = {\n%s\n};" % "\n".join(
            "    { 0x%x, %d, %d, %d, %d, %d, %d }, /* %s */" % (ln, base, ng, nc, nw, gi, ci, nm)
            for nm, ln, base, ng, nc, nw, gi, ci in desc_rows),
        "static const u32 ALIAS[STATES] = { %s };" % ", ".join(str(a) for a in aliases),
        "static const struct label LABELS[NLABELS] = {\n%s\n};" % "\n".join(
            '    { 0x%x, 0x%x, 0x%x, "%s" }, /* option %d */' % x for x in lab),
        "static const u32 G_INST[7] = { %s };" % hx(g_inst),
        "static const u32 G_MKTEXT[8] = { %s };" % hx(g_mktext),
        "static const u32 G_SGET[8] = { %s };" % hx(g_sget),
    ]
    return "\n".join(lines) + "\n"


def compile_block(pool_h_text):
    with tempfile.TemporaryDirectory() as td:
        td = Path(td)
        (td / "dsq_menu.c").write_bytes(SRC_C.read_bytes())
        (td / "pool.h").write_text(pool_h_text, encoding="ascii")
        (td / "link.ld").write_text(
            "ENTRY(dsq_get)\nSECTIONS {\n  . = 0;\n"
            "  .text : { *(.text.0hdr) *(.text*) *(.rodata*) }\n"
            "  /DISCARD/ : { *(.comment) *(.note*) *(.eh_frame*) *(.data*) *(.bss*) *(.got*) }\n}\n",
            encoding="ascii")
        obj, elf = td / "dsq_menu.o", td / "dsq_menu.elf"
        cflags = [
            "-target", "aarch64-linux-gnu", "-Oz", "-ffreestanding", "-fno-builtin",
            "-fno-stack-protector", "-fPIE", "-fno-plt", "-ffixed-x18",
            "-mgeneral-regs-only", "-fno-asynchronous-unwind-tables",
            "-ffunction-sections", "-Wall", "-Wextra", "-Werror",
        ]
        subprocess.run(ZIG + ["cc"] + cflags + ["-c", str(td / "dsq_menu.c"), "-o", str(obj)], check=True)
        subprocess.run(ZIG + ["cc", "-target", "aarch64-linux-gnu", "-nostdlib", "-static",
                              "-Wl,-T," + str(td / "link.ld"), str(obj), "-o", str(elf)], check=True)
        ef = ELFFile(io.BytesIO(elf.read_bytes()))
        text = ef.get_section_by_name(".text")
        assert text["sh_addr"] == 0
        bad = [s.name for s in ef.iter_sections() if s.name.startswith(".rela") or s.name in (".got", ".data", ".bss", ".dynamic")]
        assert not bad, f"block must have no data/reloc sections: {bad}"
        sym = {s.name: s["st_value"] for s in ef.get_section_by_name(".symtab").iter_symbols()}
        return text.data(), sym


def static_scan(T, code, pool_words):
    md = C.Cs(C.CS_ARCH_ARM64, C.CS_MODE_ARM)
    md.skipdata = True
    imm = lambda t: int(t.strip().lstrip("#"), 0)
    consts, acc = set(), {}
    for i in md.disasm(bytes(code), 0):
        m = i.mnemonic
        ps = [x.strip() for x in i.op_str.split(",")]
        sh = lambda k: imm(ps[k].split("#")[1]) if len(ps) > k and "lsl" in ps[k] else 0
        if m in ("movz", "movn") and len(ps) >= 2:
            acc[ps[0]] = imm(ps[1]) << sh(2)
            consts.add(acc[ps[0]])
        elif m == "movk" and len(ps) >= 2:
            acc[ps[0]] = (acc.get(ps[0], 0) & ~(0xFFFF << sh(2))) | (imm(ps[1]) << sh(2))
            consts.add(acc[ps[0]])
        elif m in ("add", "sub") and len(ps) >= 3 and ps[2].startswith("#"):
            v = imm(ps[2]) << sh(3)
            acc[ps[0]] = acc.get(ps[1], 0) + (v if m == "add" else -v)
            consts.add(acc[ps[0]])
        elif m == "mov" and len(ps) == 2 and ps[1].startswith("#"):
            acc[ps[0]] = imm(ps[1]) & 0xFFFFFFFFFFFFFFFF
            consts.add(acc[ps[0]])
        elif m == "mov" and len(ps) == 2 and ps[1] in acc:
            acc[ps[0]] = acc[ps[1]]
        elif ps and ps[0] in acc and m not in ("str", "cmp", "cmn", "tst", "stp", "b", "bl", "cbz", "cbnz"):
            acc.pop(ps[0], None)
    b = bytes(code)
    raw = {int.from_bytes(b[o:o + 4], "little") for o in range(0, len(b) - 3)}
    raw |= {int.from_bytes(b[o:o + 8], "little") for o in range(0, len(b) - 7, 4)}
    allv = consts | raw | {int(w) & 0xFFFFFFFF for w in pool_words}
    f = T["funcs"]
    forbidden = {"sony_commit": f["sony_commit"], "sony_set": f["sony_set"]}
    hits = {k: hex(v) for k, v in forbidden.items() if v in allv}
    assert not hits, f"block references forbidden native apply path: {hits}"
    controls = {"sony_get": f["sony_get"], "system_mode": f["system_mode"], "dlsym": f["dlsym"], "vdf_layout": f["vdf_layout"]}
    missing = [k for k, v in controls.items() if v not in allv]
    assert not missing, f"static scan blind, missing controls: {missing}"


def build_ops(T, e, rows, aliases, code, sym):
    tx, hp = T["row_text"], T["row_help"]
    row_style = T["row_style"]
    mod_rows = {a: bytearray(e.at(rows[a], T["row_bytes"])) for a in aliases}
    ops = []

    def add_guard(va, n):
        ops.append({"op": "guard", "space": "app", "file": "appFw.so", "addr": hex(va), "len": n})

    def add_write(va, new_bytes):
        ops.append({"op": "write", "space": "app", "file": "appFw.so", "addr": hex(va), "new": new_bytes.hex()})

    def add_ptr(va, old_off, alloc_name, new_off):
        ops.append({"op": "ptr", "space": "app", "file": "appFw.so", "addr": hex(va),
                    "old": {"file": "appFw.so", "off": hex(old_off)},
                    "new": {"alloc": alloc_name, "off": hex(new_off)}})

    # Guards
    ck = T["ck"]
    L = T["leaf"]
    add_guard(0x0, 16)
    add_guard(ck["table"], 4)
    add_guard(ck["group"], 8)
    for a in sorted(aliases):
        add_guard(rows[a], 4 if row_style == "0x80" else 8)
    add_guard(L, 16)
    add_guard(L + 0x60, 16)
    # Guard text/help slots only on rows that are NOT overwritten by static write records (so re-apply returns ALREADY)
    tx_hp_written = {(T["rows"][0], tx), (T["rows"][1], tx), (T["donors"][0], tx), (T["donors"][0], hp)}
    for a in aliases:
        for off in (tx, hp):
            if (a, off) not in tx_hp_written:
                add_guard(rows[a] + off, 4)

    # Custom-key writes (count last)
    it = ck["item"]
    assert e.at(it, ck["item_bytes"]) == bytes(ck["item_bytes"]), "free ckey slot not zero"
    assert e.u32(ck["table"]) == ck["tabs"] and e.u32(ck["group"]) == ck["menu_group"] and e.u32(ck["count"]) == ck["count0"]
    like_va = ck["group"] + 0x0C + ck["like_off"] * ck["item_bytes"]
    assert e.u32(like_va) == ck["like_index"]
    add_write(it, struct.pack("<I", ck["index"]))
    if ck["mode"] == "full14":
        like_bytes = e.at(like_va + 4 + 14 * T["col"], 14)
        assert like_bytes == bytes([1, 1, 0, 0, 0, 1, 1, 1, 0, 0, 0, 1, 0, 0]), like_bytes.hex()
        add_write(it + 4 + 14 * T["col"], like_bytes)
    else:
        assert e.at(like_va + 0x114, 8) == bytes.fromhex("0101000000010000")
        add_write(it + 0x114, bytes.fromhex("0101"))
        add_write(it + 0x119, bytes.fromhex("01"))
    add_write(ck["count"], struct.pack("<I", ck["count0"] + 1))

    # Tree updates (donor aliases -> dsq_group, donor events -> dsq_group)
    for a in T["donors"]:
        ops.append({"op": "tree", "space": "app", "file": "appFw.so", "addr": hex(T["group_container"]),
                    "key": a, "old": T["donor_group"], "new": T["dsq_group"]})
    for ev in (T["ev_on"], T["ev_off"]):
        ops.append({"op": "tree", "space": "app", "file": "appFw.so", "addr": hex(T["event_container"]),
                    "key": ev, "old": T["ev_mid"], "new": T["dsq_group"]})

    # Prepare row updates (both for the block's embedded rows array and appFw.so writes)
    row_writes = []
    for i, a in enumerate(T["donors"]):
        if row_style == "0xb8":
            off_val, new_val = 0x60, struct.pack("<II", 3 + i, T["dsq_setting"])
        else:
            off_val, new_val = 0x30, struct.pack("<III", 0, 3 + i, T["dsq_setting"])
        row_writes.append((a, off_val, new_val))
    row_writes.append((T["rows"][0], tx, struct.pack("<I", T["text"]["3:2"])))
    row_writes.append((T["rows"][1], tx, struct.pack("<I", T["text"]["2:1"])))
    row_writes.append((T["donors"][0], tx, struct.pack("<I", T["text"]["2.39:1"])))
    row_writes.append((T["donors"][0], hp, struct.pack("<I", T["text"]["2.39:1"])))
    if row_style == "0xb8":
        if not T["dsq_shown"]:
            for a in aliases:
                row_writes.append((a, T["row_flags"] + 2 * T["col"], struct.pack("<H", 1)))
    else:
        for a in aliases:
            row_writes.append((a, T["row_flag_off"], struct.pack("<H", 1)))

    # Apply to embedded row copies first
    for a, off, new_b in row_writes:
        mod_rows[a][off:off + len(new_b)] = new_b

    # Build code slot image
    img = bytearray(code)
    img += bytes((-len(img)) % 0x10)
    rows_off = len(img)
    for a in aliases:
        img += mod_rows[a]
    assert len(img) <= 8192, f"block too large for 8 KiB code slot: {len(img)}"
    struct.pack_into("<7I", img, 24, sym["dsq_avail"], sym["dsq_get"], sym["dsq_set"], sym["dsq_commit"], rows_off, N, sym["dsq_cond"])

    # Split code slot write into <=4096-byte chunks, skipping zero header ptrs at +0x08..+0x18
    ops.append({"op": "write", "space": "app", "alloc": "code", "addr": "0x0", "new": bytes(img[0:8]).hex()})
    pos = 0x18
    while pos < len(img):
        end = min(pos + 4096, len(img))
        ops.append({"op": "write", "space": "app", "alloc": "code", "addr": hex(pos), "new": bytes(img[pos:end]).hex()})
        pos = end
    # Link words in code header (+0x08 -> appFw.so+0, +0x10 -> data+0)
    ops.append({"op": "ptr", "space": "app", "alloc": "code", "addr": "0x8",
                "old": {"off": "0x0"}, "new": {"file": "appFw.so", "off": "0x0"}})
    ops.append({"op": "ptr", "space": "app", "alloc": "code", "addr": "0x10",
                "old": {"off": "0x0"}, "new": {"alloc": "data", "off": "0x0"}})

    # Hooks: leaf callbacks, donor conditions (if embedded in 0xb8 rows), inhibit functions
    add_ptr(L + 0x58, T["stock_cb"][0x58], "code", rows_off)
    add_ptr(L + 0x78, T["stock_cb"][0x78], "code", sym["dsq_get"])
    add_ptr(L + 0x80, T["stock_cb"][0x80], "code", sym["dsq_set"])
    add_ptr(L + 0x88, T["stock_cb"][0x88], "code", sym["dsq_commit"])
    add_ptr(L + 0xA8, T["stock_cb"][0xA8], "code", sym["dsq_avail"])
    if row_style == "0xb8":
        for a in T["donors"]:
            add_ptr(rows[a] + 0x58, e.rel[rows[a] + 0x58], "code", sym["dsq_cond"])
        for a in aliases:
            add_ptr(rows[a] + 0x98, e.rel[rows[a] + 0x98], "code", sym["dsq_avail"])
    else:
        for slot in T["dsq_inh_slots"] + T["donor_inh_slots"]:
            add_ptr(slot, e.rel[slot], "code", sym["dsq_avail"])

    # Row writes (sorted by VA)
    rw_expanded = sorted((rows[a] + off, nb) for a, off, nb in row_writes)
    for va, nb in rw_expanded:
        assert e.at(va, len(nb)) != nb, (hex(va), nb.hex())
        add_write(va, nb)

    # Leaf writes (count 3 -> 9 last)
    add_write(L + 0x18, struct.pack("<II", T["ev_on"], T["ev_off"]))
    add_write(L + 0x24, struct.pack("<I", T["key_screen"][1]))
    if not T["dsq_shown"]:
        add_write(L + 0x2C + 2 * T["col"], struct.pack("<H", 1))
    add_write(L + 0x54, struct.pack("<I", N))

    return ops, bytes(img), rows_off


def build_body(model_fw, fw_root, write_recipe=True):
    T = BODIES[model_fw]
    e, lib, cp = load_body_files(fw_root, T)
    rows, aliases = row_map(e, T)
    check_firmware(T, e, lib, cp, rows)
    desc = descriptors(T, cp)
    words, desc_rows = make_pool(desc)
    lab = [(rows[a], e.u32(rows[a] + T["row_text"]), e.u32(rows[a] + T["row_help"]), text, a)
           for _, a, text in make_labels(T, rows)]
    pool_h = format_pool_h(model_fw, T, e, lib, words, desc_rows, aliases, lab)
    code, sym = compile_block(pool_h)
    static_scan(T, code, words)
    ops, img, rows_off = build_ops(T, e, rows, aliases, code, sym)
    inputs = {
        "design": T["design"],
        "design_build": None,
        "from": "catalogue/features/desqueeze-menu/src/dsq_menu.c via src/build_dsq_menu.py",
        "core_api_min": 1,
        "allocs": [
            {"name": "code", "slot": "code", "bytes": 8192, "align": 4096},
            {"name": "data", "slot": "data", "bytes": 4096, "align": 4096},
        ],
        "modules": [{"name": T["design"], "kind": "app-code", "ops": ops}],
        "note": T["note"],
    }
    if write_recipe:
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False, encoding="utf-8") as tf:
            json.dump(inputs, tf, indent=1)
            tf.write("\n")
            tmp_in = Path(tf.name)
        try:
            subprocess.run([sys.executable, str(RECIPE), "build", model_fw,
                            "--firmware", str(Path(fw_root) / T["fw_dir"]),
                            "--inputs", str(tmp_in)], check=True)
        finally:
            tmp_in.unlink(missing_ok=True)
    print("%s: %s block=%dB code=%dB rows_off=%#x desc=%d pool=%d words ops=%d sha256=%s" % (
        model_fw, T["design"], len(img), len(code), rows_off, len(desc_rows), len(words), len(ops),
        hashlib.sha256(img).hexdigest()[:16]))
    return dict(inputs=inputs, image=img, code=code, sym=sym, rows=rows, aliases=aliases,
                desc=desc, lab=lab, rows_off=rows_off, pool_h=pool_h)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--firmware-root", default=os.environ.get("AL_FIRMWARE_ROOT"), required=False)
    ap.add_argument("--body", action="append", help="MODEL/FW to build (default: all bodies in BODIES)")
    ap.add_argument("--no-write", action="store_true", help="compile and verify only, do not run recipe.py build")
    a = ap.parse_args()
    if not a.firmware_root:
        ap.error("pass --firmware-root DIR or set AL_FIRMWARE_ROOT")
    targets = a.body or list(BODIES)
    for m in targets:
        if m not in BODIES:
            raise SystemExit(f"unknown body {m!r}; known: {', '.join(BODIES)}")
        build_body(m, a.firmware_root, write_recipe=not a.no_write)


if __name__ == "__main__":
    main()
