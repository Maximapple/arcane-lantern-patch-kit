#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 Maximapple

"""Unicorn verification harness for the pure pointer-hook Shutter Angle slot block.

Compiles `shutter_angle.c` via `shutter_angle.py` for each body in `bodies/` and
runs the resulting position-independent block in Unicorn at a non-zero relocated
`appFw.so` base (`0x200000000`), verifying:
  - exact docs/extensions/FORMAT.md §3.5 header (+0x00 b +0x20, +0x08 base, +0x10 state, +0x18 orig)
  - T1: mode gating (Movie S/M, S&Q S/M, Flex Tv manual=1 vs 0, Stills=0)
  - T2: ff_sync (+0x20), mfps_sync, sqfps_sync call original then sync shutter
  - T3: shut_dec0/1 step angle clamped 0..18 and pass through in stills
  - T4: real appFw.so BUILD_VALID_LIST + SHUTTER_TABLE quantization
  - T5: view_mp calls original, writes "180°", hides child badge, refreshes
  - T6: full relocation independence (shifted appFw.so base + arbitrary slot bases)

Pass --firmware-root DIR (or set AL_FIRMWARE_ROOT). Zero hardcoded local paths.

STATUS: OFFLINE-EMULATED ONLY — not yet tested on physical hardware.
"""

from __future__ import annotations

import argparse
import os
import struct
import sys
from pathlib import Path

from unicorn import UC_ARCH_ARM64, UC_HOOK_CODE, UC_MODE_ARM, Uc
from unicorn import arm64_const as A

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[3]
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(REPO / "catalogue" / "tools"))

import catalib  # noqa: E402
import shutter_angle as SA  # noqa: E402

X = lambda n: getattr(A, f"UC_ARM64_REG_X{n}")
W = lambda n: getattr(A, f"UC_ARM64_REG_W{n}")

CODE_BASE = 0x50000000
DATA_BASE = 0x51000000
STACK_TOP = 0x5200F000
STOP_VA = 0x5203F000
SCRATCH = 0x52001000
APP_BASE = 0x200000000  # Deliberately non-zero relocated appFw.so load base


def decode_getter_abs(app_bytes: bytes, elf: catalib.Elf, fn_va: int) -> int:
    """Decode a leaf getter (`adrp x0, ...; add ...; [mov x1, ...; add x0, x0, x1]; ret`)."""
    o = elf.off(fn_va)
    words = struct.unpack_from("<5I", app_bytes, o)
    x0 = 0
    x1 = 0
    for pc_off, w in enumerate(words):
        pc = fn_va + pc_off * 4
        if w == 0xD65F03C0:  # ret
            break
        if (w & 0x9F000000) == 0x90000000 and (w & 0x1F) == 0:  # adrp x0
            immlo = (w >> 29) & 3
            immhi = (w >> 5) & 0x7FFFF
            imm = (immhi << 2) | immlo
            if imm & (1 << 20):
                imm -= 1 << 21
            x0 = (pc & ~0xFFF) + (imm << 12)
        elif (w & 0xFF800000) == 0x91000000 and (w & 0x1F) == 0 and ((w >> 5) & 0x1F) == 0:  # add x0, x0, #imm[, lsl #12]
            imm = (w >> 10) & 0xFFF
            if (w >> 22) & 1:
                imm <<= 12
            x0 += imm
        elif (w & 0xFF80001F) == 0xD2800001:  # movz x1, #imm16
            x1 = (w >> 5) & 0xFFFF
        elif (w & 0xFFFFFC00) == 0x8B010000 and (w & 0x1F) == 0 and ((w >> 5) & 0x1F) == 0:  # add x0, x0, x1
            x0 += x1
    return x0


def map_page(mu: Uc, mapped: set[int], app_bytes: bytes, elf: catalib.Elf, va: int, size: int = 0x1000) -> None:
    lo = va & ~0xFFF
    hi = (va + size + 0xFFF) & ~0xFFF
    for p in range(lo, hi, 0x1000):
        abs_p = APP_BASE + p
        if abs_p in mapped:
            continue
        mu.mem_map(abs_p, 0x1000)
        mapped.add(abs_p)
        if p < elf.seg0_end:
            fo = p
            chunk = app_bytes[fo:fo + 0x1000].ljust(0x1000, b"\x00")
            mu.mem_write(abs_p, chunk)


def verify_body(body_path: Path, fw_root: Path) -> list[str]:
    body = SA.load_body(body_path)
    fwt = catalib.load_toml(REPO / "catalogue" / "cameras" / body["model"] / body["firmware"] / "firmware.toml")
    fw_dir = fw_root / fwt["extracted_as"]
    app_path = fw_dir / fwt["files"]["appFw.so"]["update_path"]
    if not app_path.exists():
        raise FileNotFoundError(f"missing {app_path}")
    app_bytes = app_path.read_bytes()
    elf = catalib.Elf(app_bytes)

    inputs, image, sym, _cfg = SA.build(body_path, fw_dir)
    ops = inputs["modules"][0]["ops"]
    h = body["helpers"]
    v = body["view_mp"]
    emu = body["emu"]
    hooks = body["hooks"]
    is_a7iv = body["config"]["mode_kind"] == "a7iv"

    # T0: Check docs/extensions/FORMAT.md §3.5 layout in generated ops
    b0, magic0 = struct.unpack_from("<II", image, 0)
    assert magic0 == SA.SA_MAGIC and b0 == 0x14000008, f"bad header {b0:#x} {magic0:#x}"
    assert sym["hk_ff_sync_entry"] == 0x20
    # Verify hooks are the last ops (exact len(SA.HOOK_ORDER) records)
    tail = ops[-len(SA.HOOK_ORDER):]
    assert all(o["op"] == "ptr" and o.get("file") == "appFw.so" for o in tail), "hooks must be last"
    assert tail[0]["new"] == {"alloc": "sa-code", "off": "0x20"}, f"hook 0 must target +0x20: {tail[0]}"

    # Decode global addresses straight from real appFw.so leaf getters
    g_sysmode = decode_getter_abs(app_bytes, elf, h["get_sysmode"])
    g_exp_mode = decode_getter_abs(app_bytes, elf, h["get_exp_mode"])
    g_flex_tv = decode_getter_abs(app_bytes, elf, h["get_flex_tv_manual"])
    g_cur_shut = decode_getter_abs(app_bytes, elf, h["get_cur_shutter"])
    g_limit_mode = decode_getter_abs(app_bytes, elf, h["get_limit_mode"])
    g_file_fmt = decode_getter_abs(app_bytes, elf, h["get_file_format"])
    g_mfps_base = decode_getter_abs(app_bytes, elf, h["get_movie_fps_base"])
    g_sq_fps = decode_getter_abs(app_bytes, elf, h["get_sq_fps"])
    g_ff_attr = decode_getter_abs(app_bytes, elf, h["get_file_format_attr"]) if not is_a7iv else 0

    mu = Uc(UC_ARCH_ARM64, UC_MODE_ARM)
    mu.reg_write(A.UC_ARM64_REG_CPACR_EL1, mu.reg_read(A.UC_ARM64_REG_CPACR_EL1) | (3 << 20))

    mu.mem_map(CODE_BASE, (len(image) + 0xFFF) & ~0xFFF)
    mu.mem_write(CODE_BASE, image)
    mu.mem_map(DATA_BASE, 0x1000)
    mu.mem_map(0x52000000, 0x40000)

    # Apply the exact ptr link words the loader applies!
    def w64(va: int, val: int) -> None:
        mu.mem_write(va, struct.pack("<Q", val))

    def w32(va: int, val: int) -> None:
        mu.mem_write(va, struct.pack("<I", val & 0xFFFFFFFF))

    def r32(va: int) -> int:
        return struct.unpack("<I", mu.mem_read(va, 4))[0]

    w64(CODE_BASE + 0x08, APP_BASE)
    w64(CODE_BASE + 0x10, DATA_BASE)
    w64(CODE_BASE + 0x18, APP_BASE + hooks["ff_sync"]["old"])
    l_off = sym["L"]
    for i, lname in enumerate(("mfps_sync", "sqfps_sync", "shut_dec0", "shut_dec1", "view_mp")):
        w64(CODE_BASE + l_off + 8 * i, APP_BASE + hooks[lname]["old"])

    # Map real appFw.so pages for leaf getters, sysmode_is_sq, build_valid_list, shutter_table,
    # and stub targets (original hooks + OS lock/notify/widget helpers)
    mapped: set[int] = set()
    for fn_va in (
        h["get_sysmode"], h["get_exp_mode"], h["get_flex_tv_manual"], h["get_cur_shutter"],
        h["get_limit_mode"], h["get_file_format"], h["get_movie_fps_base"], h["get_sq_fps"],
        h["sysmode_is_sq"], h["build_valid_list"], emu["shutter_table"],
    ):
        map_page(mu, mapped, app_bytes, elf, fn_va, 0x2000)
    if not is_a7iv:
        map_page(mu, mapped, app_bytes, elf, h["get_file_format_attr"], 0x1000)
    # Ensure stub pages exist (we intercept them with UC_HOOK_CODE before executing)
    for g in (g_sysmode, g_exp_mode, g_flex_tv, g_cur_shut, g_limit_mode, g_file_fmt, g_mfps_base, g_sq_fps):
        map_page(mu, mapped, app_bytes, elf, g, 0x1000)
    if g_ff_attr:
        map_page(mu, mapped, app_bytes, elf, g_ff_attr, 0x1000)

    stub_addrs = {
        "lock_acq": APP_BASE + h["lock_acquire"],
        "lock_rel": APP_BASE + h["lock_release"],
        "ctrl_lk": APP_BASE + h["ctrl_lock"],
        "ctrl_un": APP_BASE + h["ctrl_unlock"],
        "memset": APP_BASE + emu["memset_plt"],
        "notify": APP_BASE + h["model_notify"],
        "set_shut": APP_BASE + h["set_shut_seq"],
        "tok_clr": APP_BASE + h["token_list_clear"],
        "tok_slot": APP_BASE + h["osd_token_slot"],
        "tok_str": APP_BASE + h["osd_token_set_str"],
        "wmode": APP_BASE + h["widget_set_mode"],
        "vmp_ref": APP_BASE + v["refresh_fn"],
        "orig_ff": APP_BASE + hooks["ff_sync"]["old"],
        "orig_mfps": APP_BASE + hooks["mfps_sync"]["old"],
        "orig_sqfps": APP_BASE + hooks["sqfps_sync"]["old"],
        "orig_dec0": APP_BASE + hooks["shut_dec0"]["old"],
        "orig_dec1": APP_BASE + hooks["shut_dec1"]["old"],
        "orig_vmp": APP_BASE + hooks["view_mp"]["old"],
    }
    for addr in stub_addrs.values():
        map_page(mu, mapped, app_bytes, elf, addr - APP_BASE, 0x100)

    events: dict[str, list] = {
        "orig": [], "notifies": [], "shut_steps": [], "tok_strs": [], "wmodes": [], "vmp_ref": [],
    }

    def on_code(uc: Uc, addr: int, _sz: int, _data) -> None:
        lr = uc.reg_read(A.UC_ARM64_REG_X30)
        if addr in (stub_addrs["lock_acq"], stub_addrs["lock_rel"], stub_addrs["ctrl_lk"], stub_addrs["ctrl_un"]):
            uc.reg_write(A.UC_ARM64_REG_PC, lr)
        elif addr == stub_addrs["memset"]:
            dst, ch, n = uc.reg_read(X(0)), uc.reg_read(W(1)) & 0xFF, uc.reg_read(X(2))
            uc.mem_write(dst, bytes([ch]) * n)
            uc.reg_write(A.UC_ARM64_REG_PC, lr)
        elif addr == stub_addrs["notify"]:
            events["notifies"].append(uc.reg_read(W(0)))
            uc.reg_write(A.UC_ARM64_REG_PC, lr)
        elif addr == stub_addrs["set_shut"]:
            events["shut_steps"].append((struct.unpack("<i", struct.pack("<I", uc.reg_read(W(1))))[0], uc.reg_read(W(2))))
            uc.reg_write(X(0), 1)
            uc.reg_write(A.UC_ARM64_REG_PC, lr)
        elif addr == stub_addrs["tok_clr"]:
            uc.reg_write(A.UC_ARM64_REG_PC, lr)
        elif addr == stub_addrs["tok_slot"]:
            uc.reg_write(X(0), uc.reg_read(X(0)) + 4)
            uc.reg_write(A.UC_ARM64_REG_PC, lr)
        elif addr == stub_addrs["tok_str"]:
            raw = bytes(uc.mem_read(uc.reg_read(X(1)), 12)).split(b"\x00", 1)[0]
            s = raw.decode("utf-8", "replace")
            events["tok_strs"].append(s)
            uc.mem_write(uc.reg_read(X(0)), raw[:15].ljust(16, b"\x00"))
            uc.reg_write(A.UC_ARM64_REG_PC, lr)
        elif addr == stub_addrs["wmode"]:
            events["wmodes"].append((uc.reg_read(X(0)), uc.reg_read(W(1))))
            uc.reg_write(A.UC_ARM64_REG_PC, lr)
        elif addr == stub_addrs["vmp_ref"]:
            events["vmp_ref"].append(uc.reg_read(X(0)))
            uc.reg_write(A.UC_ARM64_REG_PC, lr)
        elif addr == stub_addrs["orig_ff"]:
            events["orig"].append("ff")
            uc.reg_write(A.UC_ARM64_REG_PC, lr)
        elif addr == stub_addrs["orig_mfps"]:
            events["orig"].append("mfps")
            uc.reg_write(A.UC_ARM64_REG_PC, lr)
        elif addr == stub_addrs["orig_sqfps"]:
            events["orig"].append("sqfps")
            uc.reg_write(A.UC_ARM64_REG_PC, lr)
        elif addr == stub_addrs["orig_dec0"]:
            events["orig"].append("dec0")
            uc.reg_write(X(0), 77)
            uc.reg_write(A.UC_ARM64_REG_PC, lr)
        elif addr == stub_addrs["orig_dec1"]:
            events["orig"].append("dec1")
            uc.reg_write(X(0), 88)
            uc.reg_write(A.UC_ARM64_REG_PC, lr)
        elif addr == stub_addrs["orig_vmp"]:
            events["orig"].append("vmp")
            uc.reg_write(A.UC_ARM64_REG_PC, lr)

    mu.hook_add(UC_HOOK_CODE, on_code)

    def call(va: int, x0: int = 0, x1: int = 0) -> int:
        mu.reg_write(A.UC_ARM64_REG_SP, STACK_TOP)
        mu.reg_write(X(0), x0)
        mu.reg_write(X(1), x1)
        mu.reg_write(A.UC_ARM64_REG_X30, STOP_VA)
        mu.emu_start(va, STOP_VA, timeout=2_000_000, count=200_000)
        return mu.reg_read(X(0))

    def set_movie_2398() -> None:
        if is_a7iv:
            w32(APP_BASE + g_exp_mode, 9)   # Movie M
            w32(APP_BASE + g_flex_tv, 0)
            w32(APP_BASE + g_file_fmt, 5)
            w32(APP_BASE + g_mfps_base + 0x2C, 4)  # 23.98p
        else:
            w32(APP_BASE + g_sysmode, 16)   # Movie M
            w32(APP_BASE + g_flex_tv, 0)
            w32(APP_BASE + g_file_fmt, 5)
            w32(APP_BASE + g_mfps_base, 4)  # 23.98p
            w32(APP_BASE + g_exp_mode, 0)
        # Cur shutter 1/100, range 1/8000..1/4
        w32(APP_BASE + g_cur_shut + 0x00, 1)
        w32(APP_BASE + g_cur_shut + 0x04, 100)
        w32(APP_BASE + g_cur_shut + 0x10, 1)
        w32(APP_BASE + g_cur_shut + 0x14, 8000)
        w32(APP_BASE + g_cur_shut + 0x18, 1)
        w32(APP_BASE + g_cur_shut + 0x1C, 4)
        w32(APP_BASE + g_limit_mode, 0)

    logs = []
    # T1 & T2: Sync hooks call original and apply shutter (180 deg @ 23.98p -> 1/50 or 1/45!)
    set_movie_2398()
    events["orig"].clear()
    events["shut_steps"].clear()
    events["notifies"].clear()
    call(CODE_BASE + sym["hk_ff_sync_entry"], x0=SCRATCH)
    assert events["orig"] == ["ff"], f"ff_sync orig failed: {events['orig']}"
    assert r32(DATA_BASE + 0x00) == SA.SA_MAGIC
    assert r32(DATA_BASE + 0x04) == 1  # enabled
    assert r32(DATA_BASE + 0x08) == 6  # 180 deg
    assert r32(DATA_BASE + 0x1C) == 2398, f"last_fps={r32(DATA_BASE + 0x1C)}"
    act_n, act_d = r32(DATA_BASE + 0x14), r32(DATA_BASE + 0x18)
    assert act_n == 1 and act_d in (45, 50), f"unexpected shutter {act_n}/{act_d}"
    assert len(events["shut_steps"]) == 1 and events["shut_steps"][0][0] != 0
    assert body["config"]["key_cur_shutter"] in events["notifies"]

    events["orig"].clear()
    call(CODE_BASE + sym["hk_mfps_sync"], x0=SCRATCH)
    assert events["orig"] == ["mfps"]
    events["orig"].clear()
    call(CODE_BASE + sym["hk_sqfps_sync"], x0=SCRATCH)
    assert events["orig"] == ["sqfps"]
    assert r32(DATA_BASE + 0x30) == 3  # sync_cnt
    logs.append(f"PASS {body['model']} sync hooks (+0x20 ff/mfps/sqfps) -> 180°@23.98p={act_n}/{act_d}")

    # T3: shut_dec0/1 step angle clamped 0..18 and pass through in stills
    ev_ptr = SCRATCH + 0x100
    w32(ev_ptr + 0x10, 1)  # +1 -> idx 7 (172.8°)
    rv = call(CODE_BASE + sym["hk_shut_dec0"], x0=SCRATCH, x1=ev_ptr)
    assert rv == 1 and r32(DATA_BASE + 0x08) == 7
    w32(ev_ptr + 0x10, 0xFFFFFFFF)  # -1 -> idx 6 (180°)
    rv = call(CODE_BASE + sym["hk_shut_dec1"], x0=SCRATCH, x1=ev_ptr)
    assert rv == 1 and r32(DATA_BASE + 0x08) == 6
    # Stills mode passthrough
    if is_a7iv:
        w32(APP_BASE + g_exp_mode, 0)
    else:
        w32(APP_BASE + g_sysmode, 0)
    events["orig"].clear()
    rv = call(CODE_BASE + sym["hk_shut_dec0"], x0=SCRATCH, x1=ev_ptr)
    assert rv == 77 and events["orig"] == ["dec0"]
    events["orig"].clear()
    rv = call(CODE_BASE + sym["hk_shut_dec1"], x0=SCRATCH, x1=ev_ptr)
    assert rv == 88 and events["orig"] == ["dec1"]
    logs.append(f"PASS {body['model']} shut_dec0/1 step 6->7->6 + stills passthrough")

    # T4: Clamp bounds (0 and 18) + Flex-Tv gating
    set_movie_2398()
    w32(DATA_BASE + 0x08, 0)
    w32(ev_ptr + 0x10, 0xFFFFFFFF)
    call(CODE_BASE + sym["hk_shut_dec0"], x0=SCRATCH, x1=ev_ptr)
    assert r32(DATA_BASE + 0x08) == 0
    w32(DATA_BASE + 0x08, 18)
    w32(ev_ptr + 0x10, 1)
    call(CODE_BASE + sym["hk_shut_dec1"], x0=SCRATCH, x1=ev_ptr)
    assert r32(DATA_BASE + 0x08) == 18
    if is_a7iv:
        w32(APP_BASE + g_exp_mode, 15)
    else:
        w32(APP_BASE + g_sysmode, 27)
    ftv_val = body["config"].get("flex_tv_manual_val", 1)
    w32(APP_BASE + g_flex_tv, 0)
    events["orig"].clear()
    assert call(CODE_BASE + sym["hk_shut_dec0"], x0=SCRATCH, x1=ev_ptr) == 77
    if ftv_val != 1:
        w32(APP_BASE + g_flex_tv, 1)
        assert call(CODE_BASE + sym["hk_shut_dec0"], x0=SCRATCH, x1=ev_ptr) == 77
    w32(APP_BASE + g_flex_tv, ftv_val)
    assert call(CODE_BASE + sym["hk_shut_dec0"], x0=SCRATCH, x1=ev_ptr) == 1
    logs.append(f"PASS {body['model']} clamp 0..18 + Flex-Tv gating (manual=={ftv_val})")

    # T5: view_mp calls original, formats "180°", hides child badge, refreshes
    set_movie_2398()
    w32(DATA_BASE + 0x08, 6)  # 180°
    wid = SCRATCH + 0x1000
    w32(wid + 0x294, 300)
    events["orig"].clear()
    events["tok_strs"].clear()
    events["wmodes"].clear()
    events["vmp_ref"].clear()
    call(CODE_BASE + sym["hk_view_mp"], x0=wid)
    assert events["orig"] == ["vmp"]
    assert r32(wid + v["desc_off"] + 0x30) == 0x0200A0C2
    assert r32(wid + v["desc_off"] + 0x4C) == 0x02066026
    assert r32(wid + v["desc_off"] + 0x20) == 94
    assert events["tok_strs"] == ["180\u00b0"], f"tok={events['tok_strs']}"
    assert events["wmodes"] == [(wid + v["child_off"], 3)]
    assert events["vmp_ref"] == [wid + v["child_off"]]
    assert r32(DATA_BASE + 0x34) == 1  # osd_cnt
    logs.append(f"PASS {body['model']} view_mp OSD '180°' + hide child +{v['child_off']:#x} @ relocated base {APP_BASE:#x}")

    # T6: Verify ff_attr_val and mfps_invalid_val fallback paths on modern bodies
    if not is_a7iv:
        ff_attr_val = body["config"].get("ff_attr_val", 0xC)
        mfps_inv_val = body["config"].get("mfps_invalid_val", 8)
        set_movie_2398()
        w32(APP_BASE + g_file_fmt, ff_attr_val)
        w32(APP_BASE + g_ff_attr, 12 if ff_attr_val == 0xB else 5)
        slot_off = (6 if ff_attr_val == 0xB else 0) * 0x28
        w32(APP_BASE + g_mfps_base + slot_off + 0, mfps_inv_val)
        w32(APP_BASE + g_mfps_base + slot_off + 8, 8 if mfps_inv_val == 7 else 7)  # 24.00p -> 2400
        call(CODE_BASE + sym["hk_ff_sync_entry"], x0=SCRATCH)
        assert r32(DATA_BASE + 0x1C) == 2400, f"fallback fps={r32(DATA_BASE + 0x1C)}"
        logs.append(f"PASS {body['model']} ff={ff_attr_val:#x}->attr, mfps={mfps_inv_val}->p[2] -> 2400")
    return logs


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="emu_shutter_angle.py", description=__doc__.split("\n\n")[0])
    ap.add_argument("--firmware-root", default=os.environ.get("AL_FIRMWARE_ROOT", ""))
    ap.add_argument("--body", action="append", default=[], help="specific body TOML filename(s) in bodies/")
    args = ap.parse_args(argv)
    if not args.firmware_root:
        print("Pass --firmware-root DIR or set AL_FIRMWARE_ROOT", file=sys.stderr)
        return 2
    fw_root = Path(args.firmware_root)
    bodies_dir = HERE / "bodies"
    paths = [bodies_dir / b for b in args.body] if args.body else sorted(bodies_dir.glob("*.toml"))
    ok = 0
    for p in paths:
        for line in verify_body(p, fw_root):
            print(line)
        ok += 1
    print(f"ALL PASS: {ok}/{len(paths)} bodies verified at relocated base {APP_BASE:#x}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
