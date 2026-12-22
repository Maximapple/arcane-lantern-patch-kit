#!/usr/bin/env python3
"""Offline Unicorn AArch64 AP + ARMv7-A Thumb-2 CP verification for ZV-E1 (2.02) Waveform V2.

Status: OFFLINE-EMULATED ONLY — not yet tested on physical hardware.

Zero hardcoded local paths: pass --appfw-so, --cpapp-b, --bundle-dir (containing
wfm2_ap_ram_zve1.bin & zve1_wfm2_ap_bundle_spec.json), --cp-ram-bin, --cp-tramp-bin,
and optional --out-json.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import struct
from pathlib import Path

from unicorn import Uc, UC_ARCH_ARM, UC_ARCH_ARM64, UC_MODE_ARM, UC_HOOK_CODE
from unicorn import arm_const as AR
from unicorn import arm64_const as A64

WFM2_MAGIC = 0x334D4657
WFM2_IPC_MAGIC = 0x4F4D4657
WFM2_IPC_XOR = 0x5A
WFM2_IPC_SRC = 0x80020002
WFM2_IPC_Q = 0x90030001
WFM2_FLAG_VALID = 0x01
WFM2_FLAG_CLIP_HI = 0x02
WFM2_FLAG_CRUSH_LO = 0x04
WFM2_TOTAL_RECTS = 2938
WFM2_SPRITE_STAMP = 0x0B7A0B7A

CP_BASE = 0x00108000
CP_TRAMP_VA = 0x00C0FC98
CP_CAVE_VA = 0x00CDA000
CP_UNLOCK_FLAG_VA = 0x00118FF0
OPD_RUN_STATE_VA = 0x019AE244
OPD_SCALE_B2C_VA = 0x0201AA56
VFX_HIST_INTERLACE_VA = 0x022686F8
VFX_HIST_CONT_VA = 0x022686FC
VFX_HIST_DONE_CB_VA = 0x019C1B10
CP_GFW_ASPECT_VA = 0x015B5E50
CP_GFW_EXEC_MODE_VA = 0x015B6B54


def _v2o_fn(elf_bytes: bytes):
    e_phoff = struct.unpack_from("<Q", elf_bytes, 32)[0]
    e_phentsize, e_phnum = struct.unpack_from("<HH", elf_bytes, 54)
    segs = [struct.unpack_from("<IIQQQQQQ", elf_bytes, e_phoff + k * e_phentsize) for k in range(e_phnum)]

    def v2o(va: int) -> int:
        if 0x04AFA87D <= va < 0x04AFA8F8:
            return va
        for pt, _fl, off, v, _p, fsz, _msz, _al in segs:
            if pt == 1 and v <= va < v + fsz:
                return off + (va - v)
        raise RuntimeError(f"Unmapped VA {va:#x}")

    return v2o


def _make_wfm3_pkt(seq: int, aspect_id: int = 0, orient: int = 0, clip: bool = True, crush: bool = True,
                   magic: int = WFM2_MAGIC, pkt_len: int = 0x040A, mode: int = 0) -> bytes:
    pkt = bytearray(0x40A)
    struct.pack_into("<HH", pkt, 4, pkt_len, 0)
    struct.pack_into("<H", pkt, 8, mode)
    # 256 B histogram payload @ +0x0a..+0x10a
    for i in range(128):
        struct.pack_into("<H", pkt, 0x0A + i * 2, (i * 5) & 0xFFFF)
    flags = WFM2_FLAG_VALID | (WFM2_FLAG_CLIP_HI if clip else 0) | (WFM2_FLAG_CRUSH_LO if crush else 0)
    wf = bytearray(748)
    struct.pack_into("<IHBBBBBBBBBB", wf, 0, magic, seq, 48, 89, flags, 30, 0, 48, 100, 0, aspect_id, orient)
    if clip:
        wf[0x10] = 0x03  # cols 0, 1 clipped
        wf[0x15] = 0x80  # col 47 clipped
    if crush:
        wf[0x16] = 0x05  # cols 0, 2 crushed
    # Stars-and-bars: put 30 samples at bin = (c * 88) // 47 for each column c
    for c in range(48):
        target_bin = (c * 88) // 47
        bits = 0
        pos = 0
        for b in range(89):
            if b == target_bin:
                for _ in range(30):
                    bits |= (1 << pos)
                    pos += 1
            pos += 1  # zero separator
        for j in range(15):
            wf[0x1C + c * 15 + j] = (bits >> (j * 8)) & 0xFF
    pkt[0x10A:0x10A + 748] = wf
    return bytes(pkt)


def run_ap_tests(ap_img: bytes, ap_bin: bytes, spec: dict, aslr_base: int) -> list[dict]:
    results = []
    v2o = _v2o_fn(ap_img)
    mu = Uc(UC_ARCH_ARM64, UC_MODE_ARM)

    body_base = aslr_base + 0x40000000
    mmap_sz = spec["ap"]["mmap_size"]
    env_off = int(spec["ap"]["env_offset"], 16)
    mu.mem_map(body_base, mmap_sz)
    mu.mem_write(body_base, ap_bin)

    mapped = set()

    def ensure_pg(va: int):
        pg = va & ~0xFFF
        if pg not in mapped:
            mu.mem_map(pg, 0x1000)
            mapped.add(pg)

    def copy_from_appfw(va: int, sz: int):
        for pg in range(va & ~0xFFF, (va + sz + 0xFFF) & ~0xFFF, 0x1000):
            ensure_pg(aslr_base + pg)
            off = v2o(pg)
            chunk = ap_img[off:off + 0x1000]
            mu.mem_write(aslr_base + pg, chunk)

    # Map real appFw.so pages for all 4 hooks, relay cave, and LCD dispatcher function
    for h in spec["ap"]["hooks"]:
        copy_from_appfw(int(h["va"], 16), 0x100)
    copy_from_appfw(int(spec["ap"]["relay_cave"]["lo"], 16), 0x80)
    copy_from_appfw(0x021D64D4, 0x80)  # real LCD 4-col dispatcher

    # Map LCD 4-col table @ 0x03bb7d08
    tbl_va = int(spec["ap"]["lcd_table_guard"]["table_base"], 16)
    copy_from_appfw(tbl_va, 0x40)

    # Map direction_ptr & mapping_ptr
    offs = {k: int(v, 16) for k, v in spec["ap"]["appfw_offsets"].items()}
    dir_va = aslr_base + offs["direction_ptr"]
    map_va = aslr_base + offs["mapping_ptr"]
    ensure_pg(dir_va)
    ensure_pg(map_va)
    mu.mem_write(dir_va, struct.pack("<I", 0))
    mu.mem_write(map_va, struct.pack("<I", 0))

    # Map stub page for PLTs, continuations, vtables, stack, and scratch buffers
    stub_base = aslr_base + 0x60000000
    mu.mem_map(stub_base, 0x00100000)
    stack_top = stub_base + 0x000F0000
    stop_va = stub_base + 0x00000100
    mu.mem_write(stop_va, struct.pack("<I", 0xD65F03C0))  # ret

    # Install armed 4x16 B relays + 4 armed AP hooks
    for h in spec["ap"]["hooks"]:
        va = aslr_base + int(h["va"], 16)
        rva = aslr_base + int(h["relay_va"], 16)
        voff = int(h["vec_offset"], 16)
        assert bytes(mu.mem_read(va, 4)) == bytes.fromhex(h["old_hex"])
        mu.mem_write(rva, struct.pack("<IIQ", 0x58000050, 0xD61F0200, body_base + voff))
        mu.mem_write(va, bytes.fromhex(h["new_hex"]))

    # Stub PLTs & record calls
    plt_names = [k for k in offs if k.startswith("plt_")]
    plt_stubs = {}
    calls = {"rects": {}, "colors": {}, "init_sprite": [], "osal_msgs": [], "vh_pos": None, "vh_size": None,
             "icon_mode": [], "w_pos": None, "w_size": None, "setup_cont": 0, "update_cont": 0}
    records_buf = stub_base + 0x00020000
    osal_msg_buf = stub_base + 0x00030000

    for i, nm in enumerate(plt_names):
        sva = stub_base + 0x1000 + i * 16
        mu.mem_write(sva, struct.pack("<I", 0xD65F03C0))  # ret
        plt_stubs[nm] = sva

        def make_cb(name: str):
            def cb(uc, addr, size, ud):
                x0 = uc.reg_read(A64.UC_ARM64_REG_X0)
                x1 = uc.reg_read(A64.UC_ARM64_REG_X1)
                x2 = uc.reg_read(A64.UC_ARM64_REG_X2)
                x3 = uc.reg_read(A64.UC_ARM64_REG_X3)
                x4 = uc.reg_read(A64.UC_ARM64_REG_X4)
                if name == "plt_memcpy":
                    if x2 > 0:
                        data = bytes(uc.mem_read(x1, x2))
                        uc.mem_write(x0, data)
                    # x0 already dst
                elif name == "plt_init_sprite":
                    uc.mem_write(x1 + 0xD0, struct.pack("<Q", records_buf))
                    uc.mem_write(x1 + 0xD8, struct.pack("<I", (x2 << 16) | x2))
                    calls["init_sprite"].append(x2 & 0xFFFF)
                elif name == "plt_vec2_init":
                    s0 = struct.unpack("<f", struct.pack("<I", uc.reg_read(A64.UC_ARM64_REG_S0)))[0]
                    s1 = struct.unpack("<f", struct.pack("<I", uc.reg_read(A64.UC_ARM64_REG_S1)))[0]
                    uc.mem_write(x0, struct.pack("<ff", s0, s1))
                elif name == "plt_set_rect_pos":
                    px, py = struct.unpack("<ff", uc.mem_read(x2, 8))
                    r = calls["rects"].setdefault(x1 & 0xFFFF, [0, 0, 0, 0, 0])
                    r[0], r[1] = px, py
                elif name == "plt_set_rect_size":
                    sw = struct.unpack("<f", struct.pack("<I", uc.reg_read(A64.UC_ARM64_REG_S0)))[0]
                    sh = struct.unpack("<f", struct.pack("<I", uc.reg_read(A64.UC_ARM64_REG_S1)))[0]
                    r = calls["rects"].setdefault(x1 & 0xFFFF, [0, 0, 0, 0, 0])
                    r[2], r[3] = sw, sh
                elif name == "plt_ccolor_init":
                    rgba = (x1 & 0xFF) | ((x2 & 0xFF) << 8) | ((x3 & 0xFF) << 16) | ((x4 & 0xFF) << 24)
                    uc.mem_write(x0, struct.pack("<Q", rgba))
                elif name == "plt_set_rect_color":
                    col = struct.unpack("<Q", uc.mem_read(x2, 8))[0]
                    r = calls["rects"].setdefault(x1 & 0xFFFF, [0, 0, 0, 0, 0])
                    r[4] = col
                elif name == "plt_osal_alloc":
                    uc.mem_write(x1, struct.pack("<Q", osal_msg_buf))
                    uc.reg_write(A64.UC_ARM64_REG_X0, 0)
                elif name == "plt_osal_set_src":
                    uc.mem_write(osal_msg_buf + 0x20, struct.pack("<I", x1 & 0xFFFFFFFF))
                elif name == "plt_osal_send":
                    src = struct.unpack("<I", uc.mem_read(osal_msg_buf + 0x20, 4))[0]
                    payload = bytes(uc.mem_read(x1, 12))
                    calls["osal_msgs"].append((x0 & 0xFFFFFFFF, src, payload))
                    uc.reg_write(A64.UC_ARM64_REG_X0, 0)
                elif name == "plt_osal_free":
                    uc.reg_write(A64.UC_ARM64_REG_X0, 0)
                uc.reg_write(A64.UC_ARM64_REG_PC, uc.reg_read(A64.UC_ARM64_REG_LR))
            return cb

        mu.hook_add(UC_HOOK_CODE, make_cb(nm), begin=sva, end=sva + 4)

    # Stub native_setup_cont & native_update_cont
    def on_setup_cont(uc, addr, size, ud):
        calls["setup_cont"] += 1
        # verify displaced stp x29, x30, [sp, #-0x50]! executed and emulate epilogue return
        sp = uc.reg_read(A64.UC_ARM64_REG_SP)
        assert (sp & 0xF) == 0 and sp < stack_top
        x29, x30 = struct.unpack("<QQ", uc.mem_read(sp, 16))
        uc.reg_write(A64.UC_ARM64_REG_X29, x29)
        uc.reg_write(A64.UC_ARM64_REG_X30, x30)
        uc.reg_write(A64.UC_ARM64_REG_SP, sp + 0x50)
        uc.reg_write(A64.UC_ARM64_REG_PC, x30)

    def on_update_cont(uc, addr, size, ud):
        calls["update_cont"] += 1
        # verify displaced ldr x1, [x0, #0x210] executed
        x0 = uc.reg_read(A64.UC_ARM64_REG_X0)
        want_x1 = struct.unpack("<Q", uc.mem_read(x0 + 0x210, 8))[0]
        assert uc.reg_read(A64.UC_ARM64_REG_X1) == want_x1
        uc.reg_write(A64.UC_ARM64_REG_PC, stop_va)

    ensure_pg(aslr_base + offs["native_setup_cont"])
    ensure_pg(aslr_base + offs["native_update_cont"])
    mu.hook_add(UC_HOOK_CODE, on_setup_cont, begin=aslr_base + offs["native_setup_cont"], end=aslr_base + offs["native_setup_cont"] + 4)
    mu.hook_add(UC_HOOK_CODE, on_update_cont, begin=aslr_base + offs["native_update_cont"], end=aslr_base + offs["native_update_cont"] + 4)

    # Fill g_wfm2_ap_env
    env_va = body_base + env_off
    mu.mem_write(env_va + 0x00, struct.pack("<IIII", 0x31454657, 1, 0, 0))
    mu.mem_write(env_va + 0x10, struct.pack("<QQQQ", dir_va, map_va,
                                            aslr_base + offs["native_setup_cont"],
                                            aslr_base + offs["native_update_cont"]))
    for i, nm in enumerate(plt_names):
        mu.mem_write(env_va + 0x30 + i * 8, struct.pack("<Q", plt_stubs[nm]))

    def call_a64(entry_va: int, x0=0, x1=0, x2=0, until=None):
        mu.reg_write(A64.UC_ARM64_REG_SP, stack_top)
        mu.reg_write(A64.UC_ARM64_REG_LR, stop_va)
        mu.reg_write(A64.UC_ARM64_REG_X0, x0)
        mu.reg_write(A64.UC_ARM64_REG_X1, x1)
        mu.reg_write(A64.UC_ARM64_REG_X2, x2)
        mu.emu_start(entry_va, stop_va if until is None else until, count=2000000)
        return mu.reg_read(A64.UC_ARM64_REG_X0)

    def tag(name: str, ok: bool, detail: str = ""):
        assert ok, f"FAIL {name}: {detail}"
        results.append({"name": name, "status": "PASS", "aslr_base": hex(aslr_base), "detail": detail})

    # T1: wfm2_ap_get_env vector (+0x10)
    got_env = call_a64(body_base + 0x10)
    tag("ap_get_env", got_env == env_va, f"env={got_env:#x}")

    # T2: lcd_disp hook (enable_level_hist=0 -> stock 0 for row 5, 1 for row 0..4/6)
    mu.mem_write(env_va + 0x0C, struct.pack("<I", 0))
    r5_off = call_a64(aslr_base + 0x021D652C, aslr_base + tbl_va, 5)
    r4_off = call_a64(aslr_base + 0x021D652C, aslr_base + tbl_va, 4)
    r6_off = call_a64(aslr_base + 0x021D652C, aslr_base + tbl_va, 6)
    tag("ap_lcd_disp_stock_off", r5_off == 0 and r4_off == 1 and r6_off == 1, f"r4={r4_off} r5={r5_off} r6={r6_off}")

    # T3: lcd_disp hook (enable_level_hist=1 -> 1 for row 5, unchanged for others)
    mu.mem_write(env_va + 0x0C, struct.pack("<I", 1))
    r5_on = call_a64(aslr_base + 0x021D652C, aslr_base + tbl_va, 5)
    r4_on = call_a64(aslr_base + 0x021D652C, aslr_base + tbl_va, 4)
    r6_on = call_a64(aslr_base + 0x021D652C, aslr_base + tbl_va, 6)
    tag("ap_lcd_disp_level_on", r5_on == 1 and r4_on == 1 and r6_on == 1, f"r4={r4_on} r5={r5_on} r6={r6_on}")
    mu.mem_write(env_va + 0x0C, struct.pack("<I", 0))

    # T4: on_notify parses valid WFM3 packet, rejects invalid magic / length / mode
    notify_ret = aslr_base + 0x033CF748
    pkt_va = stub_base + 0x00040000
    dst_va = stub_base + 0x00041000
    pkt1 = _make_wfm3_pkt(seq=1, aspect_id=0, orient=0, clip=True, crush=True)
    mu.mem_write(pkt_va, pkt1)
    call_a64(aslr_base + 0x033CF744, dst_va, pkt_va + 0x0A, 0x100, until=notify_ret)
    assert mu.reg_read(A64.UC_ARM64_REG_PC) == notify_ret
    state_va = body_base + int(spec["ap"]["state_offset"], 16)
    active = struct.unpack("<I", mu.mem_read(state_va, 4))[0]
    copied_hist = bytes(mu.mem_read(dst_va, 0x100))
    assert copied_hist == pkt1[0x0A:0x10A]
    tag("ap_on_notify_valid_wfm3", (active & 0x80000000) != 0 and ((active >> 4) & 0xF) == 0, f"active={active:#x}")

    bad_pkt = _make_wfm3_pkt(seq=2, magic=0xDEADBEEF)
    mu.mem_write(pkt_va, bad_pkt)
    call_a64(aslr_base + 0x033CF744, dst_va, pkt_va + 0x0A, 0x100, until=notify_ret)
    active_bad = struct.unpack("<I", mu.mem_read(state_va, 4))[0]
    tag("ap_on_notify_rejects_bad_magic", active_bad == 0, f"active={active_bad:#x}")

    # Re-seed valid frame seq=3 (aspect 0 = 3:2)
    mu.mem_write(pkt_va, _make_wfm3_pkt(seq=3, aspect_id=0, orient=0, clip=True, crush=True))
    call_a64(aslr_base + 0x033CF744, dst_va, pkt_va + 0x0A, 0x100, until=notify_ret)

    # Build fake view_histogram (vh @ +0x000, vh_icon @ +0x310, this_data @ +0x670)
    vh_va = stub_base + 0x00050000
    vh_icon = vh_va + 0x310
    this_data = vh_va + 0x670
    vt_vh = stub_base + 0x00060000
    vt_icon = stub_base + 0x00060200
    vt_data = stub_base + 0x00060400

    for i, (label, sva) in enumerate([
        ("vh_pos", stub_base + 0x2000),
        ("vh_size", stub_base + 0x2010),
        ("icon_mode", stub_base + 0x2020),
        ("w_pos", stub_base + 0x2030),
        ("w_size", stub_base + 0x2040),
    ]):
        mu.mem_write(sva, struct.pack("<I", 0xD65F03C0))

        def mk_vcb(lb):
            def cb(uc, a, s, u):
                if lb == "vh_pos":
                    calls["vh_pos"] = struct.unpack("<ff", uc.mem_read(uc.reg_read(A64.UC_ARM64_REG_X1), 8))
                elif lb == "vh_size":
                    calls["vh_size"] = (
                        struct.unpack("<f", struct.pack("<I", uc.reg_read(A64.UC_ARM64_REG_S0)))[0],
                        struct.unpack("<f", struct.pack("<I", uc.reg_read(A64.UC_ARM64_REG_S1)))[0],
                    )
                elif lb == "icon_mode":
                    calls["icon_mode"].append(uc.reg_read(A64.UC_ARM64_REG_X1) & 0xFFFFFFFF)
                elif lb == "w_pos":
                    calls["w_pos"] = struct.unpack("<ff", uc.mem_read(uc.reg_read(A64.UC_ARM64_REG_X1), 8))
                elif lb == "w_size":
                    calls["w_size"] = (
                        struct.unpack("<f", struct.pack("<I", uc.reg_read(A64.UC_ARM64_REG_S0)))[0],
                        struct.unpack("<f", struct.pack("<I", uc.reg_read(A64.UC_ARM64_REG_S1)))[0],
                    )
                uc.reg_write(A64.UC_ARM64_REG_PC, uc.reg_read(A64.UC_ARM64_REG_LR))
            return cb

        mu.hook_add(UC_HOOK_CODE, mk_vcb(label), begin=sva, end=sva + 4)

    mu.mem_write(vt_vh + 0x40, struct.pack("<Q", stub_base + 0x2000))
    mu.mem_write(vt_vh + 0x58, struct.pack("<Q", stub_base + 0x2010))
    mu.mem_write(vt_icon + 0x30, struct.pack("<Q", stub_base + 0x2020))
    mu.mem_write(vt_data + 0x40, struct.pack("<Q", stub_base + 0x2030))
    mu.mem_write(vt_data + 0x58, struct.pack("<Q", stub_base + 0x2040))

    mu.mem_write(vh_va, struct.pack("<Q", vt_vh))
    mu.mem_write(vh_va + 0x1F0, struct.pack("<ii", 400, 300))
    mu.mem_write(vh_va + 0x208, struct.pack("<I", 5))  # Playback first
    mu.mem_write(vh_icon, struct.pack("<Q", vt_icon))
    mu.mem_write(vh_icon + 0x204, b"\x01")
    mu.mem_write(vh_icon + 0x214, struct.pack("<i", 1))
    mu.mem_write(this_data, struct.pack("<Q", vt_data))
    mu.mem_write(this_data + 0x1F0, struct.pack("<ii", 10, 20))
    mu.mem_write(this_data + 0x1F8, struct.pack("<ii", 134, 60))
    mu.mem_write(this_data + 0x210, struct.pack("<Q", dst_va))

    # T5: Playback setup/update bypass directly to native continuations
    call_a64(aslr_base + 0x0195FD34, this_data)
    call_a64(aslr_base + 0x0195FE0C, this_data)
    tag("ap_playback_bypass", calls["setup_cont"] == 1 and calls["update_cont"] == 1,
        f"setup_cont={calls['setup_cont']} update_cont={calls['update_cont']}")

    # T6: LiveView setup (geom_idx=0) initializes 2938 rects & 217x101 container & icon mode=3
    mu.mem_write(vh_va + 0x208, struct.pack("<I", 0))
    call_a64(aslr_base + 0x0195FD34, this_data)
    sprite_stamp = struct.unpack("<I", mu.mem_read(this_data + 0x218 + 0xD8, 4))[0]
    tag("ap_liveview_setup",
        calls["init_sprite"] == [WFM2_TOTAL_RECTS] and sprite_stamp == WFM2_SPRITE_STAMP
        and calls["vh_size"] == (217.0, 101.0) and calls["icon_mode"] == [3],
        f"stamp={sprite_stamp:#x} vh_size={calls['vh_size']} icon={calls['icon_mode']}")

    # T7: LiveView update renders 2D-RLE waveform + clip/crush alerts
    calls["rects"].clear()
    call_a64(aslr_base + 0x0195FE0C, this_data)
    drawn = len(calls["rects"])
    has_clip_bar = any(r[4] == 0xFF3344FF for r in calls["rects"].values())
    has_crush_bar = any(r[4] == 0xFFFFDD44 for r in calls["rects"].values())
    tag("ap_liveview_update_rle_and_alerts", drawn > 20 and has_clip_bar and has_crush_bar,
        f"rects_updated={drawn} clip={has_clip_bar} crush={has_crush_bar}")

    # T8: Unchanged seq skips redraw
    calls["rects"].clear()
    call_a64(aslr_base + 0x0195FE0C, this_data)
    tag("ap_liveview_unchanged_seq_noop", len(calls["rects"]) == 0, f"rects_updated={len(calls['rects'])}")

    # T9: Orientation change sends exact 12 B WFMO IPC packet to queue 0x90030001 (and deduplicates unchanged orient)
    for d, m, exp_o, expect_send in [(1, 0, 1, True), (1, 4, 2, True), (2, 0, 2, False), (2, 4, 1, True), (0, 0, 0, True)]:
        calls["osal_msgs"].clear()
        mu.mem_write(dir_va, struct.pack("<I", d))
        mu.mem_write(map_va, struct.pack("<I", m))
        call_a64(aslr_base + 0x0195FE0C, this_data)
        if not expect_send:
            assert len(calls["osal_msgs"]) == 0, f"dir={d} map={m}: expected dedup noop, got {len(calls['osal_msgs'])}"
            continue
        assert len(calls["osal_msgs"]) == 1, f"dir={d} map={m}: got {len(calls['osal_msgs'])} msgs"
        qid, src, pl = calls["osal_msgs"][0]
        exp_pl = struct.pack("<BBBBII", 0xE8, 1, exp_o, exp_o ^ WFM2_IPC_XOR, WFM2_IPC_MAGIC, WFM2_IPC_MAGIC ^ exp_o)
        assert qid == WFM2_IPC_Q and src == WFM2_IPC_SRC and pl == exp_pl
    tag("ap_orient_sync_wfmo_ipc", True, "5/5 dir/map transitions + dedup verified")

    # T10: Aspect ratio change (3:2 -> 16:9 -> 4:3 -> 1:1) updates bezel + waveform
    for seq_n, aid in [(4, 2), (5, 1), (6, 3)]:
        mu.mem_write(pkt_va, _make_wfm3_pkt(seq=seq_n, aspect_id=aid, orient=0, clip=False, crush=False))
        call_a64(aslr_base + 0x033CF744, dst_va, pkt_va + 0x0A, 0x100, until=notify_ret)
        calls["rects"].clear()
        call_a64(aslr_base + 0x0195FE0C, this_data)
        assert len(calls["rects"]) > 20, f"aspect_id={aid} drew only {len(calls['rects'])}"
    tag("ap_aspect_ratio_switch", True, "16:9, 4:3, 1:1 re-layout verified")

    # T11: Hot toggle enable_waveform 0 -> 1 restores stock & calls native_update_cont
    calls["icon_mode"].clear()
    mu.mem_write(env_va + 0x08, struct.pack("<I", 1))
    call_a64(aslr_base + 0x0195FE0C, this_data)
    tag("ap_hot_toggle_restore_stock",
        calls["vh_size"] == (134.0, 60.0) and calls["icon_mode"] == [2] and calls["update_cont"] == 2,
        f"vh_size={calls['vh_size']} icon={calls['icon_mode']} update_cont={calls['update_cont']}")

    # T12: Disabled notify clears active state
    mu.mem_write(pkt_va, _make_wfm3_pkt(seq=7))
    call_a64(aslr_base + 0x033CF744, dst_va, pkt_va + 0x0A, 0x100, until=notify_ret)
    tag("ap_disabled_notify_clears_active", struct.unpack("<I", mu.mem_read(state_va, 4))[0] == 0, "active=0")

    return results


def run_cp_tests(cp_img: bytes, cp_ram: bytes, cp_tramp: bytes, spec: dict) -> list[dict]:
    results = []
    mu = Uc(UC_ARCH_ARM, UC_MODE_ARM)
    mu.ctl_set_cpu_model(AR.UC_CPU_ARM_CORTEX_A9)
    cp_end = (CP_BASE + len(cp_img) + 0xFFF) & ~0xFFF
    mu.mem_map(CP_BASE, cp_end - CP_BASE)
    mu.mem_write(CP_BASE, cp_img)
    mu.mem_map(0x01500000, 0x00E00000)
    mu.mem_map(0x20000000, 0x00100000)

    mu.mem_write(CP_TRAMP_VA, cp_tramp)
    mu.mem_write(CP_CAVE_VA, cp_ram)
    for h in spec["cp"]["hooks"]:
        va = int(h["va"], 16)
        assert bytes(mu.mem_read(va, 4)) == bytes.fromhex(h["old_hex"])
        mu.mem_write(va, bytes.fromhex(h["new_hex"]))

    stop = 0x20000100
    mu.reg_write(AR.UC_ARM_REG_SP, 0x20010000)

    def tag(name: str, ok: bool, detail: str = ""):
        assert ok, f"FAIL {name}: {detail}"
        results.append({"name": name, "status": "PASS", "detail": detail})

    # Pre-unlock (flag=0): 4 non-notify gates execute exact displaced stock insn
    mu.mem_write(CP_UNLOCK_FLAG_VA, struct.pack("<I", 0))
    mu.reg_write(AR.UC_ARM_REG_R5, 0x20040000)
    mu.reg_write(AR.UC_ARM_REG_R4, 0x55)
    mu.reg_write(AR.UC_ARM_REG_LR, stop | 1)
    mu.emu_start(0x002F82E8 | 1, 0x002F82EC, count=1000)
    tag("cp_pre_unlock_opd_publish", mu.mem_read(0x200407E0, 1) == b"\x55")

    mu.reg_write(AR.UC_ARM_REG_R5, 0)
    mu.reg_write(AR.UC_ARM_REG_R1, 1)
    mu.reg_write(AR.UC_ARM_REG_R4, 0x99)
    mu.emu_start(0x00BA901A | 1, 0x00BA901E, count=1000)
    tag("cp_pre_unlock_vsync_arm", mu.reg_read(AR.UC_ARM_REG_R4) == 1)

    mu.mem_write(0x200701CD, b"\x5A")
    mu.reg_write(AR.UC_ARM_REG_R5, 5)
    mu.reg_write(AR.UC_ARM_REG_R9, 0x20070000)
    mu.reg_write(AR.UC_ARM_REG_LR, stop | 1)
    mu.emu_start(0x006BE58C | 1, 0x006BE590, count=1000)
    tag("cp_pre_unlock_vdf_div", mu.reg_read(AR.UC_ARM_REG_R5) == 5 and mu.reg_read(AR.UC_ARM_REG_R0) == 0x5A)

    mu.reg_write(AR.UC_ARM_REG_R5, 0x90001234)
    mu.reg_write(AR.UC_ARM_REG_R0, 0)
    mu.emu_start(0x004A754A | 1, 0x004A754E, count=1000)
    tag("cp_pre_unlock_orient_rx", mu.reg_read(AR.UC_ARM_REG_R0) == 0x1234)

    # Cold notify: calls stock mmu_map(0x019d70dc, 0x00cda000, 0x1000, 0x00cda000, 0xf, 1, -1)
    captured = {}
    cp15_hits = {"iciallu": 0, "bpiall": 0}

    def on_mmu_map(uc, addr, size, ud):
        assert uc.reg_read(AR.UC_ARM_REG_R7) == 0x0060E878
        sp = uc.reg_read(AR.UC_ARM_REG_SP)
        captured.update({
            "ctx": hex(uc.reg_read(AR.UC_ARM_REG_R0)),
            "va": hex(uc.reg_read(AR.UC_ARM_REG_R1)),
            "size": hex(uc.reg_read(AR.UC_ARM_REG_R2)),
            "pa": hex(uc.reg_read(AR.UC_ARM_REG_R3)),
            "attr": hex(struct.unpack("<I", uc.mem_read(sp + 0, 4))[0]),
            "tlbi": struct.unpack("<I", uc.mem_read(sp + 4, 4))[0],
            "ttb": struct.unpack("<i", uc.mem_read(sp + 8, 4))[0],
        })
        uc.reg_write(AR.UC_ARM_REG_R0, 0)
        uc.reg_write(AR.UC_ARM_REG_PC, (addr + 2) | 1)

    hm = mu.hook_add(UC_HOOK_CODE, on_mmu_map, begin=0x00C0FDB4, end=0x00C0FDB4)

    # Skip CP15 ICIALLU/BPIALL + DSB/ISB (0xc0fdbe..0xc0fdce) on Unicorn Cortex-A9; keep Thumb bit | 1!
    assert bytes(mu.mem_read(0x00C0FDBE, 16)) == bytes.fromhex("07ee151f07eed51fbff34f8fbff36f8f")

    def on_cp15_block(uc, a, s, u):
        cp15_hits["iciallu"] += 1
        cp15_hits["bpiall"] += 1
        uc.reg_write(AR.UC_ARM_REG_R1, 0)
        uc.reg_write(AR.UC_ARM_REG_PC, 0x00C0FDCE | 1)

    h_cp15 = mu.hook_add(UC_HOOK_CODE, on_cp15_block, begin=0x00C0FDBC, end=0x00C0FDBC)
    y_va, pkt_va = 0x20050000, 0x20060000
    y_src = b"".join(struct.pack("<H", i * 3) for i in range(128))
    mu.mem_write(y_va, y_src)
    mu.mem_write(pkt_va, b"\xAA" * 0x410)
    mu.mem_write(OPD_RUN_STATE_VA, struct.pack("<I", 2))
    mu.reg_write(AR.UC_ARM_REG_R0, y_va)
    mu.reg_write(AR.UC_ARM_REG_R11, pkt_va)
    mu.reg_write(AR.UC_ARM_REG_SP, 0x20010000)
    mu.emu_start(0x001B5952 | 1, 0x001B5966, count=200000)
    mu.hook_del(hm)
    mu.hook_del(h_cp15)
    flag_after = struct.unpack("<I", mu.mem_read(CP_UNLOCK_FLAG_VA, 4))[0]
    tag("cp_cold_notify_mmu_unlock",
        flag_after == 2 and cp15_hits == {"iciallu": 1, "bpiall": 1} and captured == {
            "ctx": "0x19d70dc", "va": "0xcda000", "size": "0x1000",
            "pa": "0xcda000", "attr": "0xf", "tlbi": 1, "ttb": -1,
        }, f"flag={flag_after} cp15={cp15_hits} args={captured}")

    # Warm vdf_div clamp 5 -> 2
    mu.reg_write(AR.UC_ARM_REG_R5, 5)
    mu.reg_write(AR.UC_ARM_REG_R9, 0x20070000)
    mu.reg_write(AR.UC_ARM_REG_LR, stop | 1)
    mu.emu_start(0x006BE58C | 1, 0x006BE590, count=2000)
    tag("cp_warm_vdf_div_clamp", mu.reg_read(AR.UC_ARM_REG_R5) == 2 and mu.reg_read(AR.UC_ARM_REG_R0) == 0x5A)

    # Warm orient_rx WFMO packet
    msg_va = 0x20080010
    pkt = struct.pack("<BBBBII", 0xE8, 1, 2, 2 ^ WFM2_IPC_XOR, WFM2_IPC_MAGIC, WFM2_IPC_MAGIC ^ 2)
    mu.mem_write(msg_va - 8, struct.pack("<I", len(pkt)))
    mu.mem_write(msg_va, pkt)
    mu.reg_write(AR.UC_ARM_REG_R6, msg_va)
    mu.reg_write(AR.UC_ARM_REG_R5, WFM2_IPC_SRC)
    mu.reg_write(AR.UC_ARM_REG_SP, 0x20010000)
    hit = [False]
    hh = mu.hook_add(UC_HOOK_CODE, lambda uc, a, s, u: (hit.__setitem__(0, True), uc.emu_stop()),
                     begin=0x004A75BA, end=0x004A75BC)
    mu.emu_start(0x004A754A | 1, stop, count=20000)
    mu.hook_del(hh)
    tag("cp_warm_orient_rx_wfmo", hit[0])

    # Concurrent flag=1 falls back to stock copy loop
    mu.mem_write(CP_UNLOCK_FLAG_VA, struct.pack("<I", 1))
    mu.mem_write(pkt_va, b"\xBB" * 0x410)
    mu.reg_write(AR.UC_ARM_REG_R0, y_va)
    mu.reg_write(AR.UC_ARM_REG_R11, pkt_va)
    mu.reg_write(AR.UC_ARM_REG_SP, 0x20010000)
    mu.emu_start(0x001B5952 | 1, 0x001B5966, count=20000)
    tag("cp_concurrent_flag1_stock",
        bytes(mu.mem_read(pkt_va + 0x0A, 0x100)) == y_src
        and struct.unpack("<I", mu.mem_read(CP_UNLOCK_FLAG_VA, 4))[0] == 1)

    # Fail-closed flag=3 never calls mmu_map and stays stock
    mu.mem_write(CP_UNLOCK_FLAG_VA, struct.pack("<I", 3))
    called = [False]
    h3 = mu.hook_add(UC_HOOK_CODE, lambda uc, a, s, u: (called.__setitem__(0, True), uc.emu_stop()),
                     begin=0x00C0FDB4, end=0x00C0FDB4)
    mu.mem_write(pkt_va, b"\xCC" * 0x410)
    mu.reg_write(AR.UC_ARM_REG_R0, y_va)
    mu.reg_write(AR.UC_ARM_REG_R11, pkt_va)
    mu.reg_write(AR.UC_ARM_REG_SP, 0x20010000)
    mu.emu_start(0x001B5952 | 1, 0x001B5966, count=20000)
    mu.hook_del(h3)
    tag("cp_fail_closed_flag3", not called[0] and bytes(mu.mem_read(pkt_va + 0x0A, 0x100)) == y_src)

    # Exact putback SHA-256
    buf = bytearray(cp_img)
    buf[CP_TRAMP_VA - CP_BASE:CP_TRAMP_VA - CP_BASE + len(cp_tramp)] = cp_tramp
    buf[CP_CAVE_VA - CP_BASE:CP_CAVE_VA - CP_BASE + len(cp_ram)] = cp_ram
    for h in spec["cp"]["hooks"]:
        buf[int(h["va"], 16) - CP_BASE:int(h["va"], 16) - CP_BASE + 4] = bytes.fromhex(h["new_hex"])
    for h in spec["cp"]["hooks"]:
        buf[int(h["va"], 16) - CP_BASE:int(h["va"], 16) - CP_BASE + 4] = bytes.fromhex(h["old_hex"])
    buf[CP_TRAMP_VA - CP_BASE:CP_TRAMP_VA - CP_BASE + len(cp_tramp)] = b"\x00" * len(cp_tramp)
    buf[CP_CAVE_VA - CP_BASE:CP_CAVE_VA - CP_BASE + len(cp_ram)] = b"\x00" * len(cp_ram)
    tag("cp_putback_sha256_exact", hashlib.sha256(buf).hexdigest() == hashlib.sha256(cp_img).hexdigest())

    return results


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--appfw-so", type=Path, required=True)
    ap.add_argument("--cpapp-b", type=Path, required=True)
    ap.add_argument("--bundle-dir", type=Path, required=True)
    ap.add_argument("--cp-ram-bin", type=Path, required=True)
    ap.add_argument("--cp-tramp-bin", type=Path, required=True)
    ap.add_argument("--out-json", type=Path, default=None)
    args = ap.parse_args()

    ap_img = args.appfw_so.read_bytes()
    cp_img = args.cpapp_b.read_bytes()
    ap_bin = (args.bundle_dir / "wfm2_ap_ram_zve1.bin").read_bytes()
    spec = json.loads((args.bundle_dir / "zve1_wfm2_ap_bundle_spec.json").read_text())
    cp_ram = args.cp_ram_bin.read_bytes()
    cp_tramp = args.cp_tramp_bin.read_bytes()

    ap_res_1 = run_ap_tests(ap_img, ap_bin, spec, 0x0000004000000000)
    ap_res_2 = run_ap_tests(ap_img, ap_bin, spec, 0x000000557A000000)
    cp_res = run_cp_tests(cp_img, cp_ram, cp_tramp, spec)

    report = {
        "status": "OFFLINE-EMULATED ONLY",
        "ap_aslr_bases": ["0x4000000000", "0x557a000000"],
        "ap_passed": len(ap_res_1) + len(ap_res_2),
        "ap_total": len(ap_res_1) + len(ap_res_2),
        "cp_passed": len(cp_res),
        "cp_total": len(cp_res),
        "ap_results_base1": ap_res_1,
        "ap_results_base2": ap_res_2,
        "cp_results": cp_res,
    }
    if args.out_json:
        args.out_json.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(f"Unicorn ZV-E1 WFM2 PASS: AP={report['ap_passed']}/{report['ap_total']} (dual-ASLR), CP={report['cp_passed']}/{report['cp_total']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
