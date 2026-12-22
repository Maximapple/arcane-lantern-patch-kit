#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 Maximapple

"""Unicorn ARM64 offline verification harness for cineei-iso-hud across all covered bodies.

Requires the optional `unicorn` Python package (not needed by catalogue.py check or catalogue/tests/).
Executes the real appFw.so machine code for:
  - translator_mp_iso_sensitivity::translate
  - view_mp_iso_sensitivity::update_visibility
  - view_mp_iso_sensitivity::send_to_mp_distributor

Usage:
    python extensions/maximapple.cineei-iso-hud/src/emu_cineei_iso_hud.py --firmware-root <dir>
    AL_FIRMWARE_ROOT=<dir> python extensions/maximapple.cineei-iso-hud/src/emu_cineei_iso_hud.py

Status: OFFLINE-EMULATED ONLY — not yet run on a real camera.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import struct
import sys
import tomllib
from pathlib import Path

from unicorn import UC_ARCH_ARM64, UC_HOOK_CODE, UC_MODE_ARM, Uc
from unicorn.arm64_const import (
    UC_ARM64_REG_LR,
    UC_ARM64_REG_PC,
    UC_ARM64_REG_SP,
    UC_ARM64_REG_W0,
    UC_ARM64_REG_W1,
    UC_ARM64_REG_X0,
    UC_ARM64_REG_X1,
    UC_ARM64_REG_X2,
    UC_ARM64_REG_X3,
)

EXT_DIR = Path(__file__).resolve().parents[1]
REPO = EXT_DIR.parents[1]
CATALOGUE = REPO / "catalogue"
TARGETS_DIR = EXT_DIR / "targets"

# Per-body translator_mp_iso_sensitivity::translate function start and model_t offsets
BODY_META = {
    ("ZV-E1", "2.02"): {"fn_start": 0x249694C, "log_shooting_off": 0x388, "log_movie_off": 0x3D0},
    ("ZV-E10M2", "1.02"): {"fn_start": 0x2298848, "log_shooting_off": 0x388, "log_movie_off": 0x3D0},
    ("ILCE-6700", "2.00"): {"fn_start": 0x2CA3DA8, "log_shooting_off": 0x218, "log_movie_off": 0x234},
    ("ILCE-1", "4.00"): {"fn_start": 0x207FB30, "log_shooting_off": 0x388, "log_movie_off": 0x3D0},
    ("ILCE-1M2", "4.00"): {"fn_start": 0x2266698, "log_shooting_off": 0x388, "log_movie_off": 0x3D0},
    ("ILCE-9M3", "4.00"): {"fn_start": 0x24885EC, "log_shooting_off": 0x388, "log_movie_off": 0x3D0},
    ("ILCE-7CM2", "2.01"): {"fn_start": 0x23E7594, "log_shooting_off": 0x388, "log_movie_off": 0x3D0},
    ("ILCE-7CR", "2.01"): {"fn_start": 0x23E7758, "log_shooting_off": 0x388, "log_movie_off": 0x3D0},
    ("ILCE-7M4", "6.02"): {"fn_start": 0x244D5CC, "log_shooting_off": 0x388, "log_movie_off": 0x3D0},
    ("ILCE-7SM3", "5.01"): {"fn_start": 0x240BFF4, "log_shooting_off": 0x388, "log_movie_off": 0x3D0},
    ("ILCE-7RM5", "4.00"): {"fn_start": 0x240E118, "log_shooting_off": 0x388, "log_movie_off": 0x3D0},
}
ISO_TABLE_COUNT = 42

RET_SENTINEL = 0x0F000000
STACK_BASE = 0x0E000000
STACK_SIZE = 0x00100000
WORK_BASE = 0x0D000000
WORK_SIZE = 0x00100000

PARAM_ADDR = WORK_BASE + 0x01000
MODEL_ADDR = WORK_BASE + 0x02000
VIEW_ADDR = WORK_BASE + 0x04000
VTBL_ADDR = WORK_BASE + 0x08000
STR_OUT_ADDR = WORK_BASE + 0x0A000
DIST_OBJ_ADDR = WORK_BASE + 0x0B000
MAP_STORE = WORK_BASE + 0x0D000

SET_VIS_STUB = 0x0F001000
GET_IS_VERT_STUB = 0x0F001010
GET_POS_STUB = 0x0F001020

PAGE = 0x1000
RET_INSN = b"\xc0\x03\x5f\xd6"


def resolve_fw_root(arg: str | None) -> Path:
    raw = arg or os.environ.get("AL_FIRMWARE_ROOT")
    if not raw:
        raise SystemExit("ERROR: pass --firmware-root <dir> or set AL_FIRMWARE_ROOT")
    p = Path(raw)
    if not p.is_dir():
        raise SystemExit(f"ERROR: firmware root not found: {p}")
    return p


def is_fn_prologue(word: int) -> bool:
    # sub sp, sp, #imm  or  stp x29, x30, [sp, #-imm]!
    return (word & 0xFF0003FF) == 0xD10003FF or (word & 0xFFC07FFF) == 0xA9807BFD or (word & 0xFF807FFF) == 0xA9807BFD


def find_fn_start(data: bytes, inside: int, max_back: int = 0x200) -> int:
    for back in range(0, max_back, 4):
        if inside - back < 0:
            break
        w = struct.unpack_from("<I", data, inside - back)[0]
        if (w & 0xFF0003FF) == 0xD10003FF:
            return inside - back
        if (w & 0xFFC003FF) == 0xA98003E0 or (w & 0xFFE07FFF) == 0xA9B07BFD or (w & 0xFFC07FFF) == 0xA9BC7BFD:
            return inside - back
    # Fallback: scan for stp x29, x30, [sp, #-imm]! (bit 23=1, 22=1, 21=1 for negative imm7)
    for back in range(0, max_back, 4):
        if inside - back < 0:
            break
        w = struct.unpack_from("<I", data, inside - back)[0]
        if (w & 0xFFE07FFF) == 0xA9A07BFD or (w & 0xFF807FFF) == 0xA9807BFD:
            return inside - back
    raise RuntimeError(f"could not locate function start before {inside:#x}")


def find_fn_end(data: bytes, start: int, max_fwd: int = 0x1000) -> int:
    for off in range(start, min(len(data) - 8, start + max_fwd), 4):
        if data[off : off + 4] == RET_INSN:
            nxt = struct.unpack_from("<I", data, off + 4)[0]
            if (nxt & 0xFF0003FF) == 0xD10003FF or (nxt & 0xFF807FFF) == 0xA9807BFD or (nxt & 0xFFC07FFF) == 0xA9007BFD:
                return off + 4
    raise RuntimeError(f"could not locate function end after {start:#x}")


def collect_bls(data: bytes, start: int, end: int) -> list[tuple[int, int]]:
    out = []
    for off in range(start, end, 4):
        w = struct.unpack_from("<I", data, off)[0]
        if (w & 0xFC000000) == 0x94000000:
            imm = w & 0x3FFFFFF
            if imm & (1 << 25):
                imm -= 1 << 26
            out.append((off, off + (imm << 2)))
    return out


def collect_adrp_pages(data: bytes, start: int, end: int) -> set[int]:
    pages = set()
    for off in range(start, end, 4):
        w = struct.unpack_from("<I", data, off)[0]
        if (w & 0x9F000000) == 0x90000000:
            imm = (((w >> 5) & 0x7FFFF) << 2) | ((w >> 29) & 3)
            if imm & (1 << 20):
                imm -= 1 << 21
            pages.add((off & ~0xFFF) + (imm << 12))
    return pages


def find_iso_table(data: bytes, tr_start: int) -> int:
    for off in range(tr_start + 0x200, tr_start + 0x2E0, 4):
        w = struct.unpack_from("<I", data, off)[0]
        if (w & 0x9F000000) == 0x90000000:
            imm = (((w >> 5) & 0x7FFFF) << 2) | ((w >> 29) & 3)
            if imm & (1 << 20):
                imm -= 1 << 21
            page = (off & ~0xFFF) + (imm << 12)
            rd = w & 0x1F
            for k in range(1, 5):
                w2 = struct.unpack_from("<I", data, off + 4 * k)[0]
                if (w2 & 0xFFC00000) == 0x91000000 and ((w2 >> 5) & 0x1F) == rd:
                    cand = page + ((w2 >> 10) & 0xFFF)
                    chunk = data[cand : cand + ISO_TABLE_COUNT * 8]
                    if struct.pack("<II", 14, 800) in chunk and struct.pack("<II", 26, 12800) in chunk:
                        return cand
    raise RuntimeError(f"could not locate ISO map table from translate {tr_start:#x}")


def find_consumers(data: bytes) -> tuple[int, int, int, int, int, int, int, int]:
    """Locate view_mp_iso_sensitivity::update_visibility and send_to_mp_distributor.

    Returns (vis_start, vis_end, dist_start, dist_end, en_off, hide2_off, hide50_off, vis_shown_val).
    """
    vis_m = list(
        re.finditer(
            rb"\x02[\x80-\xbf]\x4a\x39.{4,28}\x02[\x00-\xff]\x42\xb9....\x02[\x00-\x7f]\x4b\x39",
            data,
            re.DOTALL,
        )
    )
    if len(vis_m) != 1:
        raise RuntimeError(f"expected 1 update_visibility match, found {len(vis_m)}")
    m = vis_m[0]
    en_off = (struct.unpack_from("<I", data, m.start())[0] >> 10) & 0xFFF
    h2_m = re.search(rb"\x02[\x00-\xff]\x42\xb9", data[m.start() : m.start() + 0x30])
    h50_m = re.search(rb"\x02[\x00-\x7f]\x4b\x39", data[m.start() : m.start() + 0x40])
    if not h2_m or not h50_m:
        raise RuntimeError("failed to extract hide offsets from update_visibility")
    hide2_off = ((struct.unpack_from("<I", data, m.start() + h2_m.start())[0] >> 10) & 0xFFF) * 4
    hide50_off = (struct.unpack_from("<I", data, m.start() + h50_m.start())[0] >> 10) & 0xFFF
    # Read `mov w1, #imm` or `mov w1, wzr` right after `ldr x2, [x1, #0x30]` (0=ZV-E1/A1/A1M2/A9M3/A6700/ZVE10M2, 2=A7C2/A7CR/A7M4/A7S3/A7R5).
    vis_shown_val = 0
    mv_m = re.search(rb"\x22\x18\x40\xf9(....)\x40\x00\x3f\xd6", data[m.start() : m.start() + 0x40], re.DOTALL)
    if not mv_m:
        raise RuntimeError("could not locate mov w1 before blr x2 in update_visibility")
    w_mv = struct.unpack_from("<I", mv_m.group(1))[0]
    if (w_mv & 0xFFE0001F) == 0x52800001:
        vis_shown_val = (w_mv >> 5) & 0xFFFF
    elif w_mv == 0x2A1F03E1:  # mov w1, wzr
        vis_shown_val = 0
    else:
        raise RuntimeError(f"unexpected visibility instruction {w_mv:#x} in update_visibility")
    vis_start = find_fn_start(data, m.start(), 0x40)
    vis_end = find_fn_end(data, vis_start, 0x200)

    dist_candidates = []
    target_ldrb = 0x39400260 | (hide50_off << 10)  # ldrb w0, [x19, #hide50_off]
    # Frame slot is [x29, #0x5a] on most bodies and [x29, #0x3a] on A7M4/A7S3/A7R5.
    for strb_insn in (0x39016BA0, 0x3900EBA0):
        needle = struct.pack("<II", target_ldrb, strb_insn)
        for dm in re.finditer(re.escape(needle), data):
            dist_candidates.append(dm.start())
    if len(dist_candidates) != 1:
        raise RuntimeError(f"expected 1 send_to_mp_distributor match for hide50={hide50_off:#x}, found {len(dist_candidates)}")
    dist_start = find_fn_start(data, dist_candidates[0], 0x180)
    # The cold logging path sits after `ret`, so stop at the first `ret` after `strb w0, [x29, #0x5a/#0x3a]`.
    dist_end = None
    for off in range(dist_candidates[0], min(len(data) - 4, dist_candidates[0] + 0x80), 4):
        if data[off : off + 4] == RET_INSN:
            dist_end = off + 4
            break
    if dist_end is None:
        raise RuntimeError(f"could not locate send_to_mp_distributor ret after {dist_candidates[0]:#x}")
    return vis_start, vis_end, dist_start, dist_end, en_off, hide2_off, hide50_off, vis_shown_val


def discover_layout(data: bytes, meta: dict) -> dict:
    tr_start = meta["fn_start"]
    tr_end = find_fn_end(data, tr_start)
    iso_tbl = find_iso_table(data, tr_start)
    vis_start, vis_end, dist_start, dist_end, en_off, hide2_off, hide50_off, vis_shown_val = find_consumers(data)

    # Identify external helper BLs inside translate by relative call-site order after +0x220.
    tr_bls = collect_bls(data, tr_start, tr_end)
    late = [(off - tr_start, tgt) for off, tgt in tr_bls if 0x220 <= (off - tr_start) <= 0x3A0]
    # Note: on A7M4/A7S3/A7R5 the map lookup starts at +0x240; on ZV-E1/A1/A1M2/A9M3/A7CM2/A7CR/A6700 it starts at +0x2bc.
    if late and late[0][0] < 0x2A0 and len(late) >= 6 and late[4][1] == late[1][1] and late[5][1] == late[2][1]:
        map_ctor = late[0][1]
        map_find = late[1][1]
        map_at = late[2][1]
        dest_lookup = late[3][1]
        str_ctor = late[6][1]
        str_data = late[7][1]
        str_assign = late[8][1]
        free_fn = late[9][1]
    elif len(late) >= 6 and late[4][1] == late[1][1] and late[5][1] == late[2][1]:
        map_ctor = late[0][1]
        map_find = late[1][1]
        map_at = late[2][1]
        dest_lookup = late[3][1]
        str_ctor = late[6][1]
        if len(late) >= 10 and late[9][0] <= 0x390:
            str_data = late[7][1]
            str_assign = late[8][1]
            free_fn = late[9][1]
        else:
            # A6700: assign is [7] and free is [8]; string data ptr is [x0] directly inside str_ctor buffer.
            str_data = None
            str_assign = late[7][1]
            free_fn = late[8][1]
    else:
        raise RuntimeError(f"unexpected map BL pattern: {late[:10]}")

    # Distributor BLs: last two calls before the end are mp_distributor::instance and mp_distributor::send (or near 0x5a store).
    dist_bls = collect_bls(data, dist_start, dist_end)
    # Find the pair right after strb w0, [x29, #0x5a]
    dist_inst = dist_bls[-2][1]
    dist_send = dist_bls[-1][1]

    return {
        "tr_start": tr_start,
        "tr_end": tr_end,
        "vis_start": vis_start,
        "vis_end": vis_end,
        "dist_start": dist_start,
        "dist_end": dist_end,
        "en_off": en_off,
        "hide2_off": hide2_off,
        "hide50_off": hide50_off,
        "vis_shown_val": vis_shown_val,
        "param_base": hide50_off - 0x50,
        "log_shooting_off": meta["log_shooting_off"],
        "log_movie_off": meta["log_movie_off"],
        "iso_tbl": iso_tbl,
        "map_ctor": map_ctor,
        "map_find": map_find,
        "map_at": map_at,
        "dest_lookup": dest_lookup,
        "str_ctor": str_ctor,
        "str_data": str_data,
        "str_assign": str_assign,
        "free_fn": free_fn,
        "dist_inst": dist_inst,
        "dist_send": dist_send,
        "all_bls": sorted(set(t for _, t in tr_bls) | set(t for _, t in dist_bls)),
    }


def load_iso_map(data: bytes, tbl_va: int) -> dict[int, int]:
    out = {}
    for i in range(ISO_TABLE_COUNT):
        k, v = struct.unpack_from("<II", data, tbl_va + i * 8)
        out[k] = v
    return out


def make_uc(data: bytes, lay: dict, patch: dict | None) -> tuple[Uc, dict]:
    uc = Uc(UC_ARCH_ARM64, UC_MODE_ARM)

    code_pages: set[int] = set()
    for s, e in (
        (lay["tr_start"], lay["tr_end"]),
        (lay["vis_start"], lay["vis_end"]),
        (lay["dist_start"], lay["dist_end"]),
    ):
        for pg in range(s & ~0xFFF, (e + PAGE - 1) & ~0xFFF, PAGE):
            code_pages.add(pg)
    data_pages = (
        collect_adrp_pages(data, lay["tr_start"], lay["tr_end"])
        | collect_adrp_pages(data, lay["vis_start"], lay["vis_end"])
        | collect_adrp_pages(data, lay["dist_start"], lay["dist_end"])
        | {lay["iso_tbl"] & ~0xFFF, (lay["iso_tbl"] + ISO_TABLE_COUNT * 8) & ~0xFFF}
    )
    app_pages = code_pages | data_pages
    mapped: set[int] = set()

    def map_page(pg: int, copy_from_fw: bool) -> None:
        if pg in mapped:
            return
        uc.mem_map(pg, PAGE)
        mapped.add(pg)
        if copy_from_fw and pg < len(data):
            chunk = data[pg : min(pg + PAGE, len(data))]
            uc.mem_write(pg, chunk)

    for pg in sorted(app_pages):
        map_page(pg, True)
    for base, sz in ((STACK_BASE, STACK_SIZE), (WORK_BASE, WORK_SIZE), (0x0F000000, 0x4000)):
        uc.mem_map(base, sz)
        for pg in range(base, base + sz, PAGE):
            mapped.add(pg)

    if patch is not None:
        pva = int(patch["addr"], 16)
        uc.mem_write(pva, bytes.fromhex(patch["new"]))

    for addr in (RET_SENTINEL, SET_VIS_STUB, GET_IS_VERT_STUB, GET_POS_STUB):
        uc.mem_write(addr, RET_INSN)

    iso_map = load_iso_map(data, lay["iso_tbl"])
    state: dict = {
        "vis_calls": [],
        "dist_payload": None,
        "dist_ids": None,
        "text_out": None,
        "next_slot": 0,
    }

    def read_cstr(addr: int) -> str:
        raw = bytes(uc.mem_read(addr, 64))
        nul = raw.find(b"\x00")
        if nul >= 0:
            raw = raw[:nul]
        return raw.decode("ascii", "replace")

    def hook_code(u: Uc, addr: int, _size: int, _user: object) -> None:
        if addr == lay["map_find"]:
            key = u.reg_read(UC_ARM64_REG_W1)
            u.reg_write(UC_ARM64_REG_X0, 1 if key in iso_map else 0)
        elif addr == lay["map_at"]:
            ptr_key = u.reg_read(UC_ARM64_REG_X1)
            key = struct.unpack("<I", u.mem_read(ptr_key, 4))[0]
            slot = MAP_STORE + state["next_slot"] * 4
            state["next_slot"] += 1
            u.mem_write(slot, struct.pack("<I", iso_map.get(key, 0)))
            u.reg_write(UC_ARM64_REG_X0, slot)
        elif addr == lay["dest_lookup"]:
            u.reg_write(UC_ARM64_REG_W0, 0)
        elif addr == lay["str_ctor"]:
            buf = u.reg_read(UC_ARM64_REG_X0)
            u.mem_write(buf, b"\x00" * 0x90)
        elif lay["str_data"] is not None and addr == lay["str_data"]:
            u.reg_write(UC_ARM64_REG_X0, STR_OUT_ADDR)
        elif addr == lay["str_assign"]:
            cptr = u.reg_read(UC_ARM64_REG_X1)
            state["text_out"] = read_cstr(cptr)
        elif addr == lay["dist_inst"]:
            u.reg_write(UC_ARM64_REG_X0, DIST_OBJ_ADDR)
        elif addr == lay["dist_send"]:
            id_ptr = u.reg_read(UC_ARM64_REG_X1)
            pay_ptr = u.reg_read(UC_ARM64_REG_X2)
            state["dist_ids"] = struct.unpack("<II", u.mem_read(id_ptr, 8))
            state["dist_payload"] = bytes(u.mem_read(pay_ptr, 0x14))
        elif addr == SET_VIS_STUB:
            state["vis_calls"].append(u.reg_read(UC_ARM64_REG_W1))
        elif addr == GET_IS_VERT_STUB:
            u.reg_write(UC_ARM64_REG_W0, 0)
        u.reg_write(UC_ARM64_REG_PC, u.reg_read(UC_ARM64_REG_LR))

    stub_addrs = set(lay["all_bls"]) | {SET_VIS_STUB, GET_IS_VERT_STUB, GET_POS_STUB}
    for sa in stub_addrs:
        pg = sa & ~0xFFF
        if pg not in mapped:
            map_page(pg, False)
        uc.mem_write(sa, RET_INSN)
        uc.hook_add(UC_HOOK_CODE, hook_code, begin=sa, end=sa)

    return uc, state


def run_case(
    data: bytes,
    lay: dict,
    patch: dict | None,
    *,
    log_shooting: int,
    is_log_movie: int,
    iso_enum: int,
    cur_iso_enum: int = 0,
    shooting_mode: int = 27,
    widget_enabled: int = 1,
    hide_2: int = 0,
) -> dict:
    uc, state = make_uc(data, lay, patch)
    uc.mem_write(PARAM_ADDR, b"\x00" * 0x200)
    uc.mem_write(MODEL_ADDR, b"\x00" * 0x500)
    uc.mem_write(VIEW_ADDR, b"\x00" * 0x400)
    uc.mem_write(VTBL_ADDR, b"\x00" * 0x200)
    uc.mem_write(STR_OUT_ADDR, b"\x00" * 0x100)

    uc.mem_write(MODEL_ADDR + 0x000, struct.pack("<I", iso_enum))
    uc.mem_write(MODEL_ADDR + 0x100, struct.pack("<I", 0))
    uc.mem_write(MODEL_ADDR + 0x128, struct.pack("<I", shooting_mode))
    uc.mem_write(MODEL_ADDR + 0x278, struct.pack("<I", 1))
    uc.mem_write(MODEL_ADDR + 0x298, struct.pack("<I", 1))
    uc.mem_write(MODEL_ADDR + 0x300, struct.pack("<I", cur_iso_enum))
    uc.mem_write(MODEL_ADDR + lay["log_shooting_off"], struct.pack("<I", log_shooting))
    uc.mem_write(MODEL_ADDR + lay["log_movie_off"], struct.pack("<I", is_log_movie))

    # 1. Execute real translator_mp_iso_sensitivity::translate
    uc.reg_write(UC_ARM64_REG_SP, STACK_BASE + STACK_SIZE - 0x200)
    uc.reg_write(UC_ARM64_REG_X0, WORK_BASE)
    uc.reg_write(UC_ARM64_REG_X1, PARAM_ADDR)
    uc.reg_write(UC_ARM64_REG_X2, WORK_BASE + 0x100)
    uc.reg_write(UC_ARM64_REG_X3, MODEL_ADDR)
    uc.reg_write(UC_ARM64_REG_LR, RET_SENTINEL)
    uc.emu_start(lay["tr_start"], RET_SENTINEL, count=5000)

    param = bytes(uc.mem_read(PARAM_ADDR, 0x100))
    hide_flag_50 = param[0x50]
    iso_num = struct.unpack_from("<I", param, 0x38)[0]
    cur_iso_num = struct.unpack_from("<I", param, 0x4C)[0]

    # 2. Copy param_t into view_mp_iso_sensitivity + param_base and run update_visibility
    uc.mem_write(VTBL_ADDR + 0x30, struct.pack("<Q", SET_VIS_STUB))
    uc.mem_write(VTBL_ADDR + 0x40, struct.pack("<Q", GET_POS_STUB))
    uc.mem_write(VTBL_ADDR + 0x190, struct.pack("<Q", GET_IS_VERT_STUB))
    uc.mem_write(VIEW_ADDR, struct.pack("<Q", VTBL_ADDR))
    uc.mem_write(VIEW_ADDR + lay["param_base"], param)
    uc.mem_write(VIEW_ADDR + lay["en_off"], bytes([widget_enabled]))
    uc.mem_write(VIEW_ADDR + lay["hide2_off"], struct.pack("<I", hide_2))
    uc.mem_write(VIEW_ADDR + lay["param_base"] + 0x49, b"\x01")  # skip position formatting

    uc.reg_write(UC_ARM64_REG_SP, STACK_BASE + STACK_SIZE - 0x200)
    uc.reg_write(UC_ARM64_REG_X0, VIEW_ADDR)
    uc.reg_write(UC_ARM64_REG_LR, RET_SENTINEL)
    uc.emu_start(lay["vis_start"], RET_SENTINEL, count=1000)

    # 3. Execute real view_mp_iso_sensitivity::send_to_mp_distributor
    uc.reg_write(UC_ARM64_REG_SP, STACK_BASE + STACK_SIZE - 0x200)
    uc.reg_write(UC_ARM64_REG_X0, VIEW_ADDR)
    uc.reg_write(UC_ARM64_REG_LR, RET_SENTINEL)
    uc.emu_start(lay["dist_start"], RET_SENTINEL, count=1000)

    return {
        "hide_flag_50": hide_flag_50,
        "iso_num": iso_num,
        "cur_iso_num": cur_iso_num,
        "text_out": state["text_out"],
        "vis_state": state["vis_calls"][0] if state["vis_calls"] else None,
        "dist_hide": state["dist_payload"][0x12] if state["dist_payload"] else None,
    }


def test_camera(fw_root: Path, model: str, firmware: str) -> tuple[int, int]:
    vd = CATALOGUE / "cameras" / model / firmware
    fw = tomllib.loads((vd / "firmware.toml").read_text(encoding="utf-8"))
    doc = json.loads((TARGETS_DIR / f"{model}_{firmware}.json").read_text(encoding="utf-8"))
    entry = fw["files"]["appFw.so"]
    data = (fw_root / fw["extracted_as"] / entry["update_path"]).read_bytes()
    sha = hashlib.sha256(data).hexdigest()
    assert sha == entry["sha256"], f"{model}/{firmware}: SHA-256 mismatch"

    ops = doc["modules"][0]["ops"]
    for op in ops:
        va = int(op["addr"], 16)
        if op["op"] == "guard":
            want = bytes.fromhex(op["bytes"])
            got = data[va : va + len(want)]
            assert got == want, f"{model}/{firmware}: guard mismatch at {va:#x}"
        elif op["op"] == "write":
            want = bytes.fromhex(op["old"])
            got = data[va : va + len(want)]
            assert got == want, f"{model}/{firmware}: write old-value mismatch at {va:#x}"
    patch = next(op for op in ops if op["op"] == "write")
    lay = discover_layout(data, BODY_META[(model, firmware)])

    # Note: A6700 packs model_t differently (cur_iso_enum / iso_enum offsets differ past +0x58),
    # so we verify the exact hide_flag_50 + vis + dist_hide contract on every body, and ISO numeric
    # equality on the 10 identical-layout bodies.
    check_iso_num = lay["log_shooting_off"] == 0x388
    vis_ok = lay["vis_shown_val"]

    cases = [
        (
            "OFF (log=0, movie=0, ISO 800)",
            dict(log_shooting=0, is_log_movie=0, iso_enum=14),
            lambda s, p: s == p and s["hide_flag_50"] == 0 and s["vis_state"] == vis_ok and (not check_iso_num or s["iso_num"] == 800),
        ),
        (
            "Flexible ISO (log=1, movie=1, ISO 12800)",
            dict(log_shooting=1, is_log_movie=1, iso_enum=26),
            lambda s, p: s == p and s["hide_flag_50"] == 0 and s["vis_state"] == vis_ok and (not check_iso_num or s["iso_num"] == 12800),
        ),
        (
            "Cine EI Quick (log=2, movie=1, ISO 800)",
            dict(log_shooting=2, is_log_movie=1, iso_enum=14),
            lambda s, p: (
                s["hide_flag_50"] == 1 and s["vis_state"] == 3 and s["dist_hide"] == 1
                and p["hide_flag_50"] == 0 and p["vis_state"] == vis_ok and p["dist_hide"] == 0
                and (not check_iso_num or p["iso_num"] == 800)
            ),
        ),
        (
            "Cine EI (log=3, movie=1, ISO 12800)",
            dict(log_shooting=3, is_log_movie=1, iso_enum=26),
            lambda s, p: (
                s["hide_flag_50"] == 1 and s["vis_state"] == 3 and s["dist_hide"] == 1
                and p["hide_flag_50"] == 0 and p["vis_state"] == vis_ok and p["dist_hide"] == 0
                and (not check_iso_num or p["iso_num"] == 12800)
            ),
        ),
        (
            "Cine EI non-movie (log=3, movie=0, ISO 12800)",
            dict(log_shooting=3, is_log_movie=0, iso_enum=26),
            lambda s, p: s == p and s["hide_flag_50"] == 0 and s["vis_state"] == vis_ok,
        ),
        (
            "Cine EI AUTO w/ cur_iso=12800",
            dict(log_shooting=3, is_log_movie=1, iso_enum=0, cur_iso_enum=26),
            lambda s, p: (
                s["hide_flag_50"] == 1 and s["vis_state"] == 3 and s["dist_hide"] == 1
                and p["hide_flag_50"] == 0 and p["vis_state"] == vis_ok and p["dist_hide"] == 0
                and (not check_iso_num or p["cur_iso_num"] == 12800)
            ),
        ),
        (
            "Cine EI AUTO w/ cur_iso=0",
            dict(log_shooting=3, is_log_movie=1, iso_enum=0, cur_iso_enum=0),
            lambda s, p: (
                s["hide_flag_50"] == 1 and s["vis_state"] == 3 and s["dist_hide"] == 1
                and p["hide_flag_50"] == 0 and p["vis_state"] == vis_ok and p["dist_hide"] == 0
            ),
        ),
        (
            "Guard: widget disabled",
            dict(log_shooting=3, is_log_movie=1, iso_enum=26, widget_enabled=0),
            lambda s, p: s["vis_state"] == 3 and p["vis_state"] == 3 and p["hide_flag_50"] == 0,
        ),
        (
            "Guard: hide_2 set",
            dict(log_shooting=3, is_log_movie=1, iso_enum=26, hide_2=1),
            lambda s, p: s["vis_state"] == 3 and p["vis_state"] == 3 and p["hide_flag_50"] == 0,
        ),
    ]

    print(f"=== {model}/{firmware} (site={patch['addr']}, tr={lay['tr_start']:#x}, vis={lay['vis_start']:#x}, dist={lay['dist_start']:#x}) ===")
    passed = 0
    for name, kwargs, check in cases:
        s = run_case(data, lay, None, **kwargs)
        p = run_case(data, lay, patch, **kwargs)
        ok = bool(check(s, p))
        passed += int(ok)
        tag = "PASS" if ok else "FAIL"
        print(
            f"  [{tag}] {name}: "
            f"stock(hide50={s['hide_flag_50']},vis={s['vis_state']},dist={s['dist_hide']},iso={s['iso_num']},cur={s['cur_iso_num']}) "
            f"patched(hide50={p['hide_flag_50']},vis={p['vis_state']},dist={p['dist_hide']},iso={p['iso_num']},cur={p['cur_iso_num']})"
        )
    return passed, len(cases)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--firmware-root", help="Extracted updates directory (or set AL_FIRMWARE_ROOT)")
    ap.add_argument("--cameras", nargs="*", help="Optional MODEL/FIRMWARE subset (default: all covered)")
    args = ap.parse_args()
    fw_root = resolve_fw_root(args.firmware_root)

    if args.cameras:
        targets = [tuple(c.split("/", 1)) for c in args.cameras]
    else:
        targets = [
            tuple(p.stem.rsplit("_", 1))
            for p in sorted(TARGETS_DIR.glob("*.json"))
        ]
    if not targets:
        raise SystemExit(f"ERROR: no target JSON files found in {TARGETS_DIR}")

    total_pass = 0
    total_cases = 0
    for model, fw in targets:
        passed, count = test_camera(fw_root, model, fw)
        total_pass += passed
        total_cases += count

    print(f"\nSUMMARY: {total_pass}/{total_cases} tests passed across {len(targets)} bodies (OFFLINE-EMULATED ONLY)")
    return 0 if total_pass == total_cases else 1


if __name__ == "__main__":
    sys.exit(main())
