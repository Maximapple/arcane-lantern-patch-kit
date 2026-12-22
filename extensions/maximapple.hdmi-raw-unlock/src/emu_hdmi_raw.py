#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 Maximapple

"""Offline AArch64 + ARM32 Thumb-2 Unicorn harness for maximapple.hdmi-raw-unlock.

Status: OFFLINE-EMULATED ONLY — not tested on physical hardware.
Requires the optional `unicorn` Python package.

Reads `extension.json` and all 5 `targets/*.json` files directly and verifies:
  1. Every guard and old-value byte against unpacked `appFw.so` binaries.
  2. Async `Backup_write` clamp trampoline: drops BKIDs 0x02cf0494..0x02cf0496
     (including dirty upper-32 register values), forwards unrelated BKIDs with
     full register/stack/buffer/LR preservation, and executes the real async
     worker sequence (`hook_va - 0x10 .. hook_va + 4`).
  3. On `ZV-E1@2.02`: real model chain (`PRM 0x0000=5 -> mid=19 -> col=13`) and
     all 14 `col[13]` UI unlock sites through the real visibility readers
     (`0x01cb4868`, `0x01cb48f8`, `0x01cb4c70`, `0x01cb4cb0`), plus confirms
     optional DCI `24.00p` (`0x556208e`) remains `0x0000`.
  4. On `ILCE-7CM2@2.01`, `ILCE-7CR@2.01`, `ILME-FX2@1.01`: confirms real
     `opt_vis` reader uses `opt+0x20` (not `opt+0x1c`).
  5. On all 5 bodies: real ARM32 Thumb-2 CP `cpapp-b.bin` PSF selector check
     confirming bit 5 CLEAR falls back cleanly to `dcv_psf_table_movie_4k.bin`
     (and bit 5 SET selects `dcv_psf_table_movie_hdmiraw.bin`).
  6. On `ILCE-7CR@2.01`: checks `sabin/dcv_psf_table_movie_hdmiraw.bin` exists,
     is 33,408 B (`0x8280`), shares the `[0x30:0x90]` geometry header with
     `dcv_psf_table_movie_4k.bin`, and matches the expected SHA-256.
  7. Exact stock restoration (SHA-256 equality) and confirms restored hook
     forwards `0x02cf0494` straight to `Backup_write@PLT`.

Usage:
    python extensions/maximapple.hdmi-raw-unlock/src/emu_hdmi_raw.py --firmware-root <dir>
    AL_FIRMWARE_ROOT=<dir> python extensions/maximapple.hdmi-raw-unlock/src/emu_hdmi_raw.py
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import struct
import sys
from pathlib import Path

from unicorn import (
    UC_ARCH_ARM,
    UC_ARCH_ARM64,
    UC_HOOK_CODE,
    UC_MODE_ARM,
    UC_MODE_THUMB,
    UC_PROT_ALL,
    UC_PROT_READ,
    UC_PROT_WRITE,
    Uc,
)
from unicorn import arm64_const as A64
from unicorn import arm_const as A32

EXT_DIR = Path(__file__).resolve().parent.parent

CP_BASE = 0x108000
STOP_VA = 0x0A000000
STACK_BASE = 0x0B000000
STACK_SIZE = 0x10000
SP_INIT = STACK_BASE + 0x8000
BUF_VA = 0x0B100000
BUF_DATA = bytes(range(0x50, 0x78))

BODY_META = {
    ("ZV-E1", "2.02"): {
        "dir": "zve1_202",
        "plt": 0x17DEAB0,
        "hook": 0x347926C,
        "cave": 0x4AFA880,
        "psf_sel": 0x009041D0,
        "psf_end": 0x00904206,
        "psf_b5": 0x017D680D,
        "psf_mf": 0x017E0A3B,
        "psf_str": 0x00F58830,
        "psf_kind": "zv",
        "zve1_ui": True,
    },
    ("ILCE-7CM2", "2.01"): {
        "dir": "a7c2_201",
        "plt": 0x165EB40,
        "hook": 0x35AA850,
        "cave": 0x51A6D00,
        "psf_sel": 0x00922250,
        "psf_end": 0x0092226A,
        "psf_b5": 0x01893435,
        "psf_str": 0x00F8406B,
        "psf_kind": "mb",
        "ui_check": (0x1B76520, 0x1B76940, 0x5AE4A08, 0x5A55820, 0x34, 0x20),
    },
    ("ILCE-7CR", "2.01"): {
        "dir": "a7cr_201",
        "plt": 0x165EC20,
        "hook": 0x35AAD38,
        "cave": 0x51A7250,
        "psf_sel": 0x00922410,
        "psf_end": 0x0092242A,
        "psf_b5": 0x018921E5,
        "psf_str": 0x00F82C7B,
        "psf_kind": "mb",
        "ui_check": (0x1B76600, 0x1B76A20, 0x5AE4A08, 0x5A55820, 0x34, 0x20),
        "sabin_hdmiraw_sha256": "71f9edbf49bc2383c79277c33786d1dbcf068a45c21abf86186deef28cd36d12",
    },
    ("ILME-FX2", "1.01"): {
        "dir": "fx2_101",
        "plt": 0x19915C0,
        "hook": 0x3949A98,
        "cave": 0x4F5A430,
        "psf_sel": 0x0099590E,
        "psf_end": 0x00995928,
        "psf_b5": 0x0172FAD5,
        "psf_str": 0x01061AEB,
        "psf_kind": "mb",
        "ui_check": (0x1EB4F64, 0x1EB5384, 0x5AB5570, 0x5A267B0, 0x34, 0x20),
    },
    ("ZV-E10M2", "1.02"): {
        "dir": "zve10m2_102",
        "plt": 0x16109B0,
        "hook": 0x31B49B8,
        "cave": 0x46374C8,
        "psf_sel": 0x008A8E14,
        "psf_end": 0x008A8E2E,
        "psf_b5": 0x01439571,
        "psf_str": 0x00EEFE84,
        "psf_kind": "mb",
    },
    ("ILCE-6700", "2.00"): {
        "dir": "a6700_200",
        "plt": 0x176B6D0,
        "hook": 0x356EE90,
        "cave": 0x4488EF0,
        "psf_sel": 0x00906E4C,
        "psf_end": 0x00906E66,
        "psf_b5": 0x017DF3B1,
        "psf_str": 0x00F575DB,
        "psf_kind": "mb",
        "ui_check_compact": (0x22E41F0, 0x22E45F8, 0x4C4E5F8, 0x4C0CA98, 0x2C, 0x1C),
    },
    ("ILCE-9M3", "4.00"): {
        "dir": "a9m3_400",
        "plt": 0x17BC7F0,
        "hook": 0x33A0A10,
        "cave": 0x4978D80,
        "psf_sel": 0x009A50C6,
        "psf_end": 0x009A50E0,
        "psf_b5": 0x01937C01,
        "psf_str": 0x01226D48,
        "psf_kind": "mb",
    },
}

ZVE1_UI_SITES = [
    ("item", 0x55AF4C0, 0x55AF50E),
    ("item", 0x55BD2B8, 0x55BD306),
    ("item", 0x55BD8B8, 0x55BD906),
    ("opt", 0x5526518, 0x552654E),
    ("opt", 0x55265D0, 0x5526606),
    ("opt", 0x5561CC0, 0x5561CF6),
    ("opt", 0x5561D78, 0x5561DAE),
    ("opt", 0x5561E30, 0x5561E66),
    ("opt", 0x5561EE8, 0x5561F1E),
    ("opt", 0x5561FA0, 0x5561FD6),
    ("opt", 0x5562110, 0x5562146),
    ("opt", 0x55931F0, 0x5593226),
    ("opt", 0x55932A8, 0x55932DE),
    ("opt", 0x5593360, 0x5593396),
]
ZVE1_DCI_24P = (0x5562058, 0x556208E)


def find_fw_file(fw_root: Path, model: str, fw: str, rel: str) -> Path:
    dirname = BODY_META[(model, fw)]["dir"]
    for candidate in (
        fw_root / dirname / "0700_part_image/dev" / rel,
        fw_root / dirname / "0700_part_image/dev/nflasha8_unpacked" / Path(rel).name,
        fw_root / dirname / Path(rel).name,
        fw_root / f"{model}_{fw}" / Path(rel).name,
    ):
        if candidate.is_file():
            return candidate
    raise FileNotFoundError(f"{rel} not found for {model}@{fw} under {fw_root}")


def vaddr_to_file_off(elf: bytes, va: int) -> int:
    e_phoff = struct.unpack_from("<Q", elf, 32)[0]
    e_phentsize, e_phnum = struct.unpack_from("<HH", elf, 54)
    for i in range(e_phnum):
        p_type, _p_flags, p_off, p_va, _, p_fsz, _, _ = struct.unpack_from(
            "<IIQQQQQQ", elf, e_phoff + i * e_phentsize
        )
        if p_type == 1 and p_va <= va < p_va + p_fsz:
            return p_off + (va - p_va)
    # Page tail zero padding between PT_LOAD[0].filesz and PT_LOAD[1].offset
    return va


def map_page(mu: Uc, va: int, size: int = 0x1000) -> None:
    lo = va & ~0xFFF
    hi = (va + size + 0xFFF) & ~0xFFF
    mu.mem_map(lo, hi - lo, UC_PROT_ALL)


def load_slice(mu: Uc, elf: bytes, va: int, size: int = 0x1000) -> None:
    lo = va & ~0xFFF
    hi = (va + size + 0xFFF) & ~0xFFF
    for pg in range(lo, hi, 0x1000):
        try:
            mu.mem_map(pg, 0x1000, UC_PROT_ALL)
        except Exception:
            pass
        off = vaddr_to_file_off(elf, pg)
        mu.mem_write(pg, elf[off : off + 0x1000])


def seed_regs(mu: Uc, w0: int, x1: int, x2: int) -> tuple[dict[int, int], bytes]:
    exp: dict[int, int] = {}
    for i in range(3, 16):
        v = 0x1111000000000000 | (i << 16) | 0xBEEF
        mu.reg_write(getattr(A64, f"UC_ARM64_REG_X{i}"), v)
        exp[i] = v
    for i in range(18, 30):
        v = 0x2222000000000000 | (i << 16) | 0xCAFE
        mu.reg_write(getattr(A64, f"UC_ARM64_REG_X{i}"), v)
        exp[i] = v
    mu.reg_write(A64.UC_ARM64_REG_X0, w0)
    mu.reg_write(A64.UC_ARM64_REG_X1, x1)
    mu.reg_write(A64.UC_ARM64_REG_X2, x2)
    mu.reg_write(A64.UC_ARM64_REG_X30, STOP_VA)
    mu.reg_write(A64.UC_ARM64_REG_SP, SP_INIT)
    pat = b"".join(struct.pack("<Q", 0xDEADBEEF00000000 + i) for i in range(16))
    mu.mem_write(SP_INIT - 0x40, pat)
    return exp, pat


def verify_zve1_ui(patched_elf: bytes, stock_elf: bytes) -> int:
    checks = 0
    mu = Uc(UC_ARCH_ARM64, UC_MODE_ARM)
    code_pages: set[int] = set()
    for va in (
        0x019147F4, 0x019149AC, 0x01CA1788, 0x01CABF60,
        0x01CB4868, 0x01CB48F8, 0x01CB4C70, 0x01CB4CB0,
        0x028A3554, 0x03571C18, 0x03571E58, 0x03A64BC0,
    ):
        pg = va & ~0xFFF
        if pg not in code_pages:
            mu.mem_map(pg, 0x1000, UC_PROT_ALL)
            mu.mem_write(pg, stock_elf[pg : pg + 0x1000])
            code_pages.add(pg)
    for pg in (0x05619000, 0x0567F000, 0x07E2B000):
        map_page(mu, pg, 0x1000)
    mu.mem_map(STACK_BASE, STACK_SIZE, UC_PROT_READ | UC_PROT_WRITE)
    map_page(mu, STOP_VA, 0x1000)
    mu.mem_write(STOP_VA, struct.pack("<I", 0xD503201F))
    map_page(mu, 0x02DBA000, 0x1000)
    mu.mem_write(0x02DBA780, struct.pack("<I", 0xD65F03C0))
    mu.mem_write(0x02DBA38C, struct.pack("<I", 0xD65F03C0))

    mu.mem_write(0x07E2B9E8, struct.pack("<I", 5))
    mu.reg_write(A64.UC_ARM64_REG_SP, SP_INIT)
    mu.reg_write(A64.UC_ARM64_REG_X30, STOP_VA)
    mu.emu_start(0x019147F4, STOP_VA)
    mid = struct.unpack("<I", mu.mem_read(0x0567F480, 4))[0]
    mu.reg_write(A64.UC_ARM64_REG_X30, STOP_VA)
    mu.emu_start(0x019149AC, STOP_VA)
    v9 = mu.reg_read(A64.UC_ARM64_REG_W0)
    mu.reg_write(A64.UC_ARM64_REG_X30, STOP_VA)
    mu.emu_start(0x01CA1788, STOP_VA)
    col = mu.reg_read(A64.UC_ARM64_REG_W0)
    assert (mid, v9, col) == (19, 5, 13), (mid, v9, col)
    checks += 1

    mapped: set[int] = set()
    for _kind, dva, _pva in ZVE1_UI_SITES + [("opt", ZVE1_DCI_24P[0], ZVE1_DCI_24P[1])]:
        pg = dva & ~0xFFF
        if pg not in mapped:
            mu.mem_map(pg, 0x1000, UC_PROT_ALL)
            mu.mem_write(pg, stock_elf[pg - 0x10000 : pg - 0x10000 + 0x1000])
            mapped.add(pg)

    def run_vis(fn_va: int, arg0: int) -> int:
        mu.reg_write(A64.UC_ARM64_REG_X0, arg0)
        mu.reg_write(A64.UC_ARM64_REG_X30, STOP_VA)
        mu.reg_write(A64.UC_ARM64_REG_SP, SP_INIT)
        mu.emu_start(fn_va, STOP_VA)
        return mu.reg_read(A64.UC_ARM64_REG_W0) & 0xFF

    for kind, dva, _pva in ZVE1_UI_SITES + [("opt", ZVE1_DCI_24P[0], ZVE1_DCI_24P[1])]:
        if kind == "item":
            assert run_vis(0x01CB4868, dva + 8) == 0 and run_vis(0x01CB48F8, dva + 8) == 0
        else:
            assert run_vis(0x01CB4C70, dva) == 0 and run_vis(0x01CB4CB0, dva) == 0
    checks += 1

    for _kind, dva, pva in ZVE1_UI_SITES:
        off = vaddr_to_file_off(patched_elf, pva)
        mu.mem_write(pva, patched_elf[off : off + 2])
    for kind, dva, _pva in ZVE1_UI_SITES:
        if kind == "item":
            assert run_vis(0x01CB4868, dva + 8) == 1 and run_vis(0x01CB48F8, dva + 8) == 1
        else:
            assert run_vis(0x01CB4C70, dva) == 1 and run_vis(0x01CB4CB0, dva) == 1
    assert run_vis(0x01CB4C70, ZVE1_DCI_24P[0]) == 0 and run_vis(0x01CB4CB0, ZVE1_DCI_24P[0]) == 0
    checks += 2
    return checks


def verify_opt_offset_reader(appfw: bytes, spec: tuple[int, int, int, int, int, int], item_arg_delta: int = 8) -> int:
    ir_va, or_va, d_va, o_va, col_off, ocol_off = spec
    mu = Uc(UC_ARCH_ARM64, UC_MODE_ARM)
    load_slice(mu, appfw, ir_va, 0x1000)
    if (or_va & ~0xFFF) != (ir_va & ~0xFFF):
        load_slice(mu, appfw, or_va, 0x1000)
    load_slice(mu, appfw, d_va, 0x1000)
    load_slice(mu, appfw, o_va, 0x1000)
    mu.mem_map(STACK_BASE, STACK_SIZE, UC_PROT_READ | UC_PROT_WRITE)

    def decode_bl(va: int) -> int:
        w = struct.unpack_from("<I", appfw, va)[0]
        assert (w & 0xFC000000) == 0x94000000, hex(w)
        imm26 = w & 0x3FFFFFF
        if imm26 & (1 << 25):
            imm26 -= 1 << 26
        return va + (imm26 << 2)

    col_fn = decode_bl(ir_va + 0x10)
    assert decode_bl(or_va + 0x10) == col_fn
    map_page(mu, col_fn, 0x1000)

    def on_col(uc: Uc, addr: int, _size: int, _ud: object) -> None:
        if addr == col_fn:
            uc.reg_write(A64.UC_ARM64_REG_W0, 2)
            uc.reg_write(A64.UC_ARM64_REG_PC, uc.reg_read(A64.UC_ARM64_REG_X30))

    mu.hook_add(UC_HOOK_CODE, on_col, begin=col_fn, end=col_fn + 4)
    map_page(mu, STOP_VA, 0x1000)
    mu.mem_write(STOP_VA, struct.pack("<I", 0xD503201F))

    def call(fn_va: int, x0: int) -> int:
        mu.reg_write(A64.UC_ARM64_REG_X0, x0)
        mu.reg_write(A64.UC_ARM64_REG_X30, STOP_VA)
        mu.reg_write(A64.UC_ARM64_REG_SP, SP_INIT)
        mu.emu_start(fn_va, STOP_VA)
        return mu.reg_read(A64.UC_ARM64_REG_W0) & 0xFF

    assert call(ir_va, d_va + item_arg_delta) == 0
    mu.mem_write(d_va + col_off + 4, struct.pack("<H", 1))
    assert call(ir_va, d_va + item_arg_delta) == 1
    if ocol_off == 0x20:
        mu.mem_write(o_va + 0x1C + 4, struct.pack("<H", 1))
        mu.mem_write(o_va + 0x20 + 4, struct.pack("<H", 0))
        assert call(or_va, o_va) == 0
        mu.mem_write(o_va + 0x1C + 4, struct.pack("<H", 0))
        mu.mem_write(o_va + 0x20 + 4, struct.pack("<H", 1))
        assert call(or_va, o_va) == 1
    else:
        mu.mem_write(o_va + 0x20 + 4, struct.pack("<H", 1))
        mu.mem_write(o_va + 0x1C + 4, struct.pack("<H", 0))
        assert call(or_va, o_va) == 0
        mu.mem_write(o_va + 0x20 + 4, struct.pack("<H", 0))
        mu.mem_write(o_va + 0x1C + 4, struct.pack("<H", 1))
        assert call(or_va, o_va) == 1
    return 1


def verify_cp_psf(cp: bytes, meta: dict) -> int:
    sel_va = meta["psf_sel"]
    end_va = meta["psf_end"]
    b5_va = meta["psf_b5"]
    str_va = meta["psf_str"]
    mu = Uc(UC_ARCH_ARM, UC_MODE_ARM | UC_MODE_THUMB)
    s_lo = sel_va & ~0xFFF
    mu.mem_map(s_lo, 0x2000, UC_PROT_ALL)
    mu.mem_write(s_lo, cp[s_lo - CP_BASE : s_lo - CP_BASE + 0x2000])
    map_page(mu, b5_va, 0x1000)

    sentinel = 0x00F00000
    if meta["psf_kind"] == "zv":
        mf_va = meta["psf_mf"]
        mode_va = 0x02000000
        map_page(mu, mf_va, 0x1000)
        map_page(mu, mode_va, 0x1000)
        for bm, mf, md, want in (
            (0x1F, 0, 0, sentinel),
            (0x1F, 1, 2, sentinel),
            (0x3F, 1, 2, str_va),
        ):
            mu.mem_write(b5_va, bytes([bm]))
            mu.mem_write(mf_va, bytes([mf]))
            mu.mem_write(mode_va, struct.pack("<I", md))
            mu.reg_write(A32.UC_ARM_REG_R0, sentinel)
            mu.reg_write(A32.UC_ARM_REG_R2, mode_va)
            mu.reg_write(A32.UC_ARM_REG_R6, 0)
            mu.emu_start(sel_va | 1, end_va)
            got = mu.reg_read(A32.UC_ARM_REG_R6)
            assert got == want, (hex(got), hex(want))
        return 3

    for bm, want in ((0x1F, sentinel), (0x3F, str_va)):
        mu.mem_write(b5_va, bytes([bm]))
        mu.reg_write(A32.UC_ARM_REG_R0, sentinel)
        mu.reg_write(A32.UC_ARM_REG_R6, 0)
        mu.emu_start(sel_va | 1, end_va)
        got = mu.reg_read(A32.UC_ARM_REG_R6)
        assert got == want, (hex(got), hex(want))
    return 2


def verify_target(fw_root: Path, entry: dict) -> int:
    model, fw = entry["model"], entry["firmware"]
    meta = BODY_META[(model, fw)]
    assert entry["status"] == "emulated", (model, fw, entry["status"])

    tdoc = json.loads((EXT_DIR / entry["file"]).read_text(encoding="utf8"))
    assert tdoc["model"] == model and tdoc["firmware"] == fw

    app_path = find_fw_file(fw_root, model, fw, "nflasha15/lib/appFw.so")
    cp_path = find_fw_file(fw_root, model, fw, "nflasha8/cpapp-b.bin")
    orig = app_path.read_bytes()
    orig_sha = hashlib.sha256(orig).hexdigest()
    cp = cp_path.read_bytes()

    checks = 0
    buf = bytearray(orig)
    writes: list[tuple[int, bytes, bytes]] = []
    for mod in tdoc["modules"]:
        for op in mod["ops"]:
            a = int(op["addr"], 16)
            off = vaddr_to_file_off(orig, a)
            if op["op"] == "guard":
                b = bytes.fromhex(op["bytes"])
                assert orig[off : off + len(b)] == b, (model, fw, "guard", hex(a))
                checks += 1
            elif op["op"] == "write":
                old_b = bytes.fromhex(op["old"])
                new_b = bytes.fromhex(op["new"])
                assert buf[off : off + len(old_b)] == old_b, (model, fw, "old", hex(a))
                buf[off : off + len(new_b)] = new_b
                writes.append((a, old_b, new_b))
                checks += 1
            else:
                raise AssertionError(f"unexpected op {op['op']}")

    patched = bytes(buf)

    # Async Backup_write clamp emulation in AArch64 Unicorn
    plt_va = meta["plt"]
    hook_va = meta["hook"]
    cave_va = meta["cave"]
    mu = Uc(UC_ARCH_ARM64, UC_MODE_ARM)
    load_slice(mu, orig, plt_va, 0x1000)
    load_slice(mu, orig, hook_va, 0x1000)
    load_slice(mu, orig, cave_va, 0x1000)
    map_page(mu, STOP_VA, 0x1000)
    mu.mem_write(STOP_VA, struct.pack("<I", 0xD503201F))
    mu.mem_map(STACK_BASE, STACK_SIZE, UC_PROT_READ | UC_PROT_WRITE)
    map_page(mu, BUF_VA, 0x1000)
    mu.mem_write(BUF_VA, BUF_DATA)

    calls: list[dict] = []

    def on_plt(uc: Uc, addr: int, _size: int, _ud: object) -> None:
        if addr == plt_va:
            regs = {f"x{i}": uc.reg_read(getattr(A64, f"UC_ARM64_REG_X{i}")) for i in range(31)}
            sp = uc.reg_read(A64.UC_ARM64_REG_SP)
            calls.append({
                "w0": regs["x0"] & 0xFFFFFFFF,
                "w1": regs["x1"] & 0xFFFFFFFF,
                "x2": regs["x2"],
                "buf": bytes(uc.mem_read(BUF_VA, len(BUF_DATA))),
                "sp": sp,
                "regs": regs,
                "stack": bytes(uc.mem_read(sp - 0x40, 0x80)),
            })
            uc.reg_write(A64.UC_ARM64_REG_W0, 0x42)
            uc.reg_write(A64.UC_ARM64_REG_PC, regs["x30"])

    mu.hook_add(UC_HOOK_CODE, on_plt, begin=plt_va, end=plt_va + 4)

    for a, _old_b, new_b in writes:
        if a == hook_va or (cave_va <= a < cave_va + 0x20):
            mu.mem_write(a, new_b)

    for bkid in (0x02CF0494, 0x02CF0495, 0x02CF0496, 0xABCD000002CF0494):
        calls.clear()
        exp, pat = seed_regs(mu, 0x02CF, bkid, BUF_VA)
        mu.emu_start(hook_va, hook_va + 4)
        assert (
            len(calls) == 0
            and mu.reg_read(A64.UC_ARM64_REG_W0) == 0
            and mu.reg_read(A64.UC_ARM64_REG_SP) == SP_INIT
            and bytes(mu.mem_read(SP_INIT - 0x40, 0x80)) == pat
            and all(mu.reg_read(getattr(A64, f"UC_ARM64_REG_X{i}")) == v for i, v in exp.items())
        ), (model, fw, "drop", hex(bkid))
        checks += 1

    for bkid in (0x02CF0493, 0x02CF0497, 0x02CF0332, 0x02CF1098, 0x02CF0001, 0xFFFFFFFF):
        calls.clear()
        exp, pat = seed_regs(mu, bkid >> 16, bkid, BUF_VA)
        mu.emu_start(hook_va, hook_va + 4)
        assert (
            len(calls) == 1
            and calls[0]["w0"] == (bkid >> 16)
            and calls[0]["w1"] == bkid
            and calls[0]["x2"] == BUF_VA
            and calls[0]["buf"] == BUF_DATA
            and calls[0]["sp"] == SP_INIT
            and calls[0]["stack"] == pat
            and calls[0]["regs"]["x30"] == hook_va + 4
            and all(calls[0]["regs"][f"x{i}"] == v for i, v in exp.items())
            and mu.reg_read(A64.UC_ARM64_REG_W0) == 0x42
        ), (model, fw, "pass", hex(bkid))
        checks += 1

    x29 = SP_INIT - 0x80
    for bkid, drop in ((0x02CF0494, True), (0x02CF0495, True), (0x02CF0496, True), (0x02CF0493, False)):
        calls.clear()
        mu.reg_write(A64.UC_ARM64_REG_X29, x29)
        mu.reg_write(A64.UC_ARM64_REG_SP, SP_INIT - 0x100)
        mu.mem_write(x29 + 0x30, struct.pack("<II", bkid, 0))
        mu.mem_write(x29 + 0x38, bytes.fromhex("0102030405060708"))
        mu.emu_start(hook_va - 0x10, hook_va + 4)
        w0 = mu.reg_read(A64.UC_ARM64_REG_W0)
        if drop:
            assert len(calls) == 0 and w0 == 0, (model, fw, "worker-drop", hex(bkid))
        else:
            assert len(calls) == 1 and calls[0]["w1"] == bkid and w0 == 0x42, (model, fw, "worker-pass", hex(bkid))
        checks += 1

    # CP PSF selector guard check (bit 5 CLEAR -> movie_4k.bin fallback)
    checks += verify_cp_psf(cp, meta)

    # Body-specific UI / sabin checks
    if meta.get("zve1_ui"):
        checks += verify_zve1_ui(patched, orig)
    if meta.get("ui_check"):
        checks += verify_opt_offset_reader(orig, meta["ui_check"], item_arg_delta=8)
    if meta.get("ui_check_compact"):
        checks += verify_opt_offset_reader(orig, meta["ui_check_compact"], item_arg_delta=0)
    if meta.get("sabin_hdmiraw_sha256"):
        sdir = app_path.resolve().parent.parent / "sabin"
        raw_b = (sdir / "dcv_psf_table_movie_hdmiraw.bin").read_bytes()
        m4k_b = (sdir / "dcv_psf_table_movie_4k.bin").read_bytes()
        assert len(raw_b) == 33408
        assert struct.unpack_from("<I", raw_b, 0x30)[0] == len(raw_b)
        assert raw_b[0x30:0x90] == m4k_b[0x30:0x90]
        assert hashlib.sha256(raw_b).hexdigest() == meta["sabin_hdmiraw_sha256"]
        checks += 1

    # Exact restore check (file bytes + live Unicorn execution)
    for a, old_b, _new_b in writes:
        off = vaddr_to_file_off(buf, a)
        buf[off : off + len(old_b)] = old_b
        if a == hook_va or (cave_va <= a < cave_va + 0x20):
            mu.mem_write(a, old_b)
    assert hashlib.sha256(buf).hexdigest() == orig_sha, (model, fw, "restore-sha256")
    mu.ctl_remove_cache(cave_va, cave_va + 0x20)
    mu.ctl_remove_cache(hook_va, hook_va + 4)
    calls.clear()
    seed_regs(mu, 0x02CF, 0x02CF0494, BUF_VA)
    mu.emu_start(hook_va, hook_va + 4)
    assert len(calls) == 1 and calls[0]["w1"] == 0x02CF0494, (model, fw, "restore-emu")
    checks += 2

    print(f"PASS {model:10s} {fw:5s}  cave={hex(cave_va)} hook={hex(hook_va)} plt={hex(plt_va)}  ({checks} checks)")
    return checks


def main() -> int:
    ap = argparse.ArgumentParser(description="Verify maximapple.hdmi-raw-unlock in Unicorn.")
    ap.add_argument("--firmware-root", default=os.environ.get("AL_FIRMWARE_ROOT"), help="Directory of unpacked firmwares")
    args = ap.parse_args()
    if not args.firmware_root:
        ap.error("--firmware-root or AL_FIRMWARE_ROOT is required")

    fw_root = Path(args.firmware_root)
    manifest = json.loads((EXT_DIR / "extension.json").read_text(encoding="utf8"))
    total_checks = 0
    for entry in manifest["targets"]:
        total_checks += verify_target(fw_root, entry)

    print(f"\nDONE: {len(manifest['targets'])}/{len(manifest['targets'])} bodies PASS ({total_checks} Unicorn/guard/restore checks)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
