#!/usr/bin/env python3
"""Offline Unicorn ARM64 verifier for maximapple.og-remaintime-300m (all 15 targets).

Usage:
    python3 src/verify_og_remaintime_300m.py --fw-root <unpacked_fw_root> [--out unicorn_results.json]
"""

import argparse
import glob
import hashlib
import json
import os
import struct
import sys

from capstone import Cs, CS_ARCH_ARM64, CS_MODE_ARM
from elftools.elf.elffile import ELFFile
from unicorn import (
    Uc,
    UC_ARCH_ARM64,
    UC_HOOK_CODE,
    UC_MODE_ARM,
    UC_PROT_READ,
    UC_PROT_EXEC,
    UC_PROT_WRITE,
)
from unicorn.arm64_const import (
    UC_ARM64_REG_PC,
    UC_ARM64_REG_SP,
    UC_ARM64_REG_X0,
    UC_ARM64_REG_X1,
    UC_ARM64_REG_X2,
    UC_ARM64_REG_X19,
    UC_ARM64_REG_X20,
    UC_ARM64_REG_X21,
    UC_ARM64_REG_X22,
    UC_ARM64_REG_X23,
    UC_ARM64_REG_X24,
    UC_ARM64_REG_X25,
    UC_ARM64_REG_X26,
    UC_ARM64_REG_X27,
    UC_ARM64_REG_X28,
    UC_ARM64_REG_X29,
    UC_ARM64_REG_X30,
)

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
EXT_DIR = os.path.dirname(SCRIPT_DIR)
TARGETS_DIR = os.path.join(EXT_DIR, "targets")
sys.path.insert(0, SCRIPT_DIR)
import build_og_remaintime_300m as builder

STACK_BASE = 0x70000000
STACK_SIZE = 0x00100000
PARAM_ADDR = 0x71000000
OUT_ADDR = 0x71001000
FAKE_BOARD = 0x71002000
FAKE_SLOTS = 0x71003000
STUB_PAGE = 0x72000000
STOP_ADDR = 0x72000000
FREE_BYTES = 128_000_000_000

NON_BUMPED_TUPLES = [
    (0, 1, 12, "AVC 4:2:0 8b 24.00p 100M"),
    (0, 3, 12, "AVC 4:2:0 8b 29.97p 100M"),
    (0, 4, 12, "AVC 4:2:0 8b 50p 100M"),
    (0, 6, 12, "AVC 4:2:0 8b 59.94p 100M"),
    (0, 0, 37, "AVC 4:2:0 8b 23.98p 140M"),
    (0, 2, 22, "AVC 4:2:0 8b 25p 200M"),
    (2, 2, 12, "AVC 4:2:2 10b 25p 100M"),
    (2, 3, 37, "AVC 4:2:2 10b 29.97p 140M"),
    (2, 6, 22, "AVC 4:2:2 10b 59.94p 200M"),
    (5, 3, 12, "HEVC 4:2:0 10b 29.97p 100M"),
    (5, 6, 12, "HEVC 4:2:0 10b 59.94p 100M"),
    (5, 0, 37, "HEVC 4:2:0 10b 23.98p 140M"),
    (7, 2, 12, "HEVC 4:2:2 10b 25p 100M"),
    (7, 3, 37, "HEVC 4:2:2 10b 29.97p 140M"),
    (1, 0, 12, "HD AVC 4:2:0 23.98p 100M"),
    (3, 2, 12, "HD AVC 4:2:2 25p 100M"),
    (6, 0, 12, "HD HEVC 4:2:0 23.98p 100M"),
    (8, 2, 12, "HD HEVC 4:2:2 25p 100M"),
    (9, 0, 16, "XAVC S-I 4K 23.98p 300M"),
    (0, 8, 12, "S&Q 100p 100M"),
    (0, 9, 12, "S&Q 120p 100M"),
    (0x100000, 0, 12, "wrap comb=0x100000"),
    (0, 0x100000, 12, "wrap fps=0x100000"),
    (0, 0, 0x10000C, "wrap vq=0x10000c"),
    (0, 0, 0xFFFFFFFF, "wrap vq=0xffffffff"),
    (16, 0, 12, "comb=16 > 15"),
    (0, 16, 12, "fps=16 > 15"),
]


def fmt_hms(sec: int) -> str:
    h = sec // 3600
    m = (sec % 3600) // 60
    s = sec % 60
    return f"{h}h{m:02d}m{s:02d}s"


def apply_ops(raw: bytes, ops: list) -> bytes:
    buf = bytearray(raw)
    for op in ops:
        addr = int(op["addr"], 16)
        if op["op"] == "guard":
            exp = bytes.fromhex(op["bytes"])
            assert bytes(buf[addr : addr + len(exp)]) == exp, f"guard mismatch @ 0x{addr:x}"
        elif op["op"] == "write":
            old = bytes.fromhex(op["old"])
            new = bytes.fromhex(op["new"])
            assert bytes(buf[addr : addr + len(old)]) == old, f"write old mismatch @ 0x{addr:x}"
            buf[addr : addr + len(new)] = new
        else:
            raise ValueError(f"unexpected op {op['op']}")
    return bytes(buf)


def putback_ops(patched: bytes, ops: list) -> bytes:
    buf = bytearray(patched)
    for op in reversed(ops):
        if op["op"] == "write":
            addr = int(op["addr"], 16)
            old = bytes.fromhex(op["old"])
            new = bytes.fromhex(op["new"])
            assert bytes(buf[addr : addr + len(new)]) == new
            buf[addr : addr + len(old)] = old
    return bytes(buf)


def resolve_plt_syms(mpr_path: str, mpr_bytes: bytes) -> dict:
    md = Cs(CS_ARCH_ARM64, CS_MODE_ARM)
    res = {}
    with open(mpr_path, "rb") as f:
        elf = ELFFile(f)
        symtab = elf.get_section_by_name(".dynsym")
        rela_plt = elf.get_section_by_name(".rela.plt")
        got_map = {}
        for rel in rela_plt.iter_relocations():
            sym = symtab.get_symbol(rel["r_info_sym"])
            got_map[rel["r_offset"]] = (sym.name, sym["st_value"])
        plt_sec = elf.get_section_by_name(".plt")
        p_va, p_off, p_sz = plt_sec["sh_addr"], plt_sec["sh_offset"], plt_sec["sh_size"]
        for o in range(0, p_sz - 12, 4):
            ins = list(md.disasm(mpr_bytes[p_off + o : p_off + o + 8], p_va + o))
            if len(ins) == 2 and ins[0].mnemonic == "adrp" and ins[1].mnemonic == "ldr" and "#" in ins[1].op_str:
                pg = int(ins[0].op_str.split("#")[1], 16)
                lo = int(ins[1].op_str.split("#")[1].rstrip("]"), 16)
                info = got_map.get(pg + lo)
                if info:
                    res[p_va + o] = (pg + lo, info[0], info[1])
    return res


def find_calc_refs(mpr_bytes: bytes, calc_va: int, rtmeta_va: int) -> dict:
    md = Cs(CS_ARCH_ARM64, CS_MODE_ARM)
    ins_calc = list(md.disasm(mpr_bytes[calc_va : calc_va + 0x260], calc_va))
    ins_meta = list(md.disasm(mpr_bytes[rtmeta_va : rtmeta_va + 0x114], rtmeta_va))
    board_got = []
    slots_got = []
    for ins_list, dest in [(ins_calc, board_got), (ins_meta, slots_got)]:
        for i, ins in enumerate(ins_list):
            if ins.mnemonic == "adrp":
                base_reg = ins.op_str.split(",")[0].strip()
                pg = int(ins.op_str.split("#")[1], 16)
                for k in range(1, 5):
                    if i + k >= len(ins_list):
                        break
                    nxt = ins_list[i + k]
                    if nxt.mnemonic == "ldr" and f"[{base_reg}," in nxt.op_str and "#" in nxt.op_str:
                        lo = int(nxt.op_str.split("#")[1].rstrip("]"), 16)
                        dest.append(pg + lo)
                        break
    if len(slots_got) >= 2:
        board_got.append(slots_got[0])
        slots_got = [slots_got[1]]
    log_vas = set()
    free_vas = set()
    for i, ins in enumerate(ins_calc):
        if ins.mnemonic == "bl":
            tgt = int(ins.op_str.split("#")[1], 16)
            if tgt >= 0x90000:
                prev = ins_calc[i - 1].op_str if i > 0 else ""
                if "w1, #1" in prev:
                    free_vas.add(tgt)
                else:
                    log_vas.add(tgt)
    return {
        "board_got": sorted(set(board_got)),
        "slots_got": sorted(set(slots_got)),
        "log_vas": sorted(log_vas),
        "free_vas": sorted(free_vas),
    }


def setup_emu(mpr_path: str, mpr_bytes: bytes, plt_map: dict, data_refs: dict):
    with open(mpr_path, "rb") as f:
        elf = ELFFile(f)
        loads = [s for s in elf.iter_segments() if s["p_type"] == "PT_LOAD"]
        pt0, pt1 = loads[0], loads[1]
        seg0_end = (pt0["p_filesz"] + 0xFFF) & ~0xFFF
        seg1_start = pt1["p_vaddr"] & ~0xFFF
        seg1_end = (pt1["p_vaddr"] + pt1["p_memsz"] + 0xFFF) & ~0xFFF

    uc = Uc(UC_ARCH_ARM64, UC_MODE_ARM)
    uc.mem_map(0, seg0_end, UC_PROT_READ | UC_PROT_EXEC)
    seg0_bytes = bytearray(mpr_bytes[: min(len(mpr_bytes), seg0_end)])
    if len(seg0_bytes) < seg0_end:
        seg0_bytes.extend(b"\x00" * (seg0_end - len(seg0_bytes)))
    uc.mem_write(0, bytes(seg0_bytes))

    uc.mem_map(seg1_start, seg1_end - seg1_start, UC_PROT_READ | UC_PROT_WRITE)
    uc.mem_map(STACK_BASE, STACK_SIZE, UC_PROT_READ | UC_PROT_WRITE)
    uc.mem_map(PARAM_ADDR, 0x10000, UC_PROT_READ | UC_PROT_WRITE)
    uc.mem_map(STUB_PAGE, 0x1000, UC_PROT_READ | UC_PROT_EXEC)
    uc.mem_write(STUB_PAGE, b"\x00\x00\x00\xd4" * 256)

    stub_hooks = {}
    slot_idx = 1
    for plt_va, (got_va, name, st_val) in plt_map.items():
        if st_val != 0 and any(
            k in name
            for k in (
                "GetVideoBitrate",
                "ConvertFrameRateToNumer",
                "GetRtMetaSize",
                "GetAudioBitrate",
            )
        ):
            uc.mem_write(got_va, struct.pack("<Q", st_val))
        elif name == "memcpy" or "GetSlotID" in name or "GetRemain" in name:
            hook_va = STUB_PAGE + slot_idx * 4
            slot_idx += 1
            uc.mem_write(got_va, struct.pack("<Q", hook_va))
            stub_hooks[hook_va] = name

    for g_va in data_refs.get("board_got", []):
        uc.mem_write(g_va, struct.pack("<Q", FAKE_BOARD))
    for g_va in data_refs.get("slots_got", []):
        uc.mem_write(g_va, struct.pack("<Q", FAKE_SLOTS + 0x100))
    uc.mem_write(FAKE_SLOTS + 0x100, struct.pack("<Q", FAKE_SLOTS))
    uc.mem_write(FAKE_BOARD + 0x7C, struct.pack("<I", 1))

    skip_addrs = set(data_refs.get("log_vas", []))
    free_addrs = set(data_refs.get("free_vas", []))

    def hook_code(uc_inst, address, size, user_data):
        if address in stub_hooks:
            name = stub_hooks[address]
            lr = uc_inst.reg_read(UC_ARM64_REG_X30)
            if name == "memcpy":
                dst = uc_inst.reg_read(UC_ARM64_REG_X0)
                src = uc_inst.reg_read(UC_ARM64_REG_X1)
                ln = uc_inst.reg_read(UC_ARM64_REG_X2)
                uc_inst.mem_write(dst, bytes(uc_inst.mem_read(src, ln)))
                uc_inst.reg_write(UC_ARM64_REG_X0, dst)
            elif "GetSlotID" in name:
                uc_inst.reg_write(UC_ARM64_REG_X0, 0)
            uc_inst.reg_write(UC_ARM64_REG_X30, lr)
            uc_inst.reg_write(UC_ARM64_REG_PC, lr)
        elif address in free_addrs:
            out_p = uc_inst.reg_read(UC_ARM64_REG_X2)
            uc_inst.mem_write(out_p, struct.pack("<Q", FREE_BYTES))
            uc_inst.reg_write(UC_ARM64_REG_X0, 0)
            uc_inst.reg_write(UC_ARM64_REG_PC, uc_inst.reg_read(UC_ARM64_REG_X30))
        elif address in skip_addrs:
            uc_inst.reg_write(UC_ARM64_REG_X0, 0)
            uc_inst.reg_write(UC_ARM64_REG_PC, uc_inst.reg_read(UC_ARM64_REG_X30))

    uc.hook_add(UC_HOOK_CODE, hook_code, begin=STUB_PAGE, end=STUB_PAGE + 0x1000)
    for addr in skip_addrs | free_addrs:
        uc.hook_add(UC_HOOK_CODE, hook_code, begin=addr, end=addr + 4)
    return uc


def call_func(uc: Uc, fn_va: int, x0: int, x1: int = 0, x26: int = 0):
    sp = STACK_BASE + STACK_SIZE - 0x1000
    uc.reg_write(UC_ARM64_REG_SP, sp)
    uc.reg_write(UC_ARM64_REG_X0, x0)
    uc.reg_write(UC_ARM64_REG_X1, x1)
    uc.reg_write(UC_ARM64_REG_X26, x26)
    uc.reg_write(UC_ARM64_REG_X30, STOP_ADDR)
    sentinels = {
        UC_ARM64_REG_X19: 0x1919191919191919,
        UC_ARM64_REG_X20: 0x2020202020202020,
        UC_ARM64_REG_X21: 0x2121212121212121,
        UC_ARM64_REG_X22: 0x2222222222222222,
        UC_ARM64_REG_X23: 0x2323232323232323,
        UC_ARM64_REG_X24: 0x2424242424242424,
        UC_ARM64_REG_X25: 0x2525252525252525,
        UC_ARM64_REG_X27: 0x2727272727272727,
        UC_ARM64_REG_X28: 0x2828282828282828,
        UC_ARM64_REG_X29: 0x2929292929292929,
    }
    for r, v in sentinels.items():
        uc.reg_write(r, v)
    uc.emu_start(fn_va, STOP_ADDR, count=50000)
    ret = uc.reg_read(UC_ARM64_REG_X0) & 0xFFFFFFFF
    for r, v in sentinels.items():
        assert uc.reg_read(r) == v, f"callee-saved reg {r} clobbered!"
    assert uc.reg_read(UC_ARM64_REG_SP) == sp, "SP clobbered!"
    return ret


def make_param(comb: int, fps: int, vq: int, acomb: int = 0, ach: int = 0, proxy: int = 0, pfps: int = 0, pvq: int = 0) -> bytes:
    buf = bytearray(0x3C)
    struct.pack_into("<I", buf, 0x00, 0x0C)
    struct.pack_into("<I", buf, 0x04, 1)
    struct.pack_into("<I", buf, 0x08, 4)
    struct.pack_into("<I", buf, 0x0C, comb)
    struct.pack_into("<I", buf, 0x10, fps)
    struct.pack_into("<I", buf, 0x14, vq)
    struct.pack_into("<I", buf, 0x18, acomb)
    struct.pack_into("<I", buf, 0x1C, ach)
    struct.pack_into("<B", buf, 0x20, proxy)
    struct.pack_into("<I", buf, 0x2C, pfps)
    struct.pack_into("<I", buf, 0x30, pvq)
    return bytes(buf)


def verify_target(t: dict, fw_root: str) -> dict:
    mpr_path = glob.glob(os.path.join(fw_root, t["dir"], "**", "libmpr.so"), recursive=True)[0]
    raw = open(mpr_path, "rb").read()
    raw_sha = hashlib.sha256(raw).hexdigest()

    tjson_path = os.path.join(TARGETS_DIR, f"{t['model']}_{t['firmware']}.json")
    tjson = json.load(open(tjson_path))
    ops = tjson["modules"][0]["ops"]

    patched = apply_ops(raw, ops)
    assert hashlib.sha256(patched).hexdigest() != raw_sha
    reverted = putback_ops(patched, ops)
    assert hashlib.sha256(reverted).hexdigest() == raw_sha, f"{t['dir']} putback SHA-256 mismatch!"

    diff_offs = [i for i in range(len(raw)) if raw[i] != patched[i]]
    hook_va, cave_va = t["hook_va"], t["cave_va"]
    for o in diff_offs:
        assert (hook_va <= o < hook_va + 4) or (cave_va <= o < cave_va + 100), f"unexpected diff @ 0x{o:x}"

    rela_hits = 0
    with open(mpr_path, "rb") as f:
        elf = ELFFile(f)
        for sname in (".rela.dyn", ".rela.plt"):
            sec = elf.get_section_by_name(sname)
            if not sec:
                continue
            for r in sec.iter_relocations():
                ro = r["r_offset"]
                if (cave_va <= ro < cave_va + 100) or (hook_va <= ro < hook_va + 4):
                    rela_hits += 1
    assert rela_hits == 0, f"{t['dir']} has {rela_hits} relocation overlaps!"

    md = Cs(CS_ARCH_ARM64, CS_MODE_ARM)
    cave_ins = list(md.disasm(patched[cave_va : cave_va + 76], cave_va))
    assert len(cave_ins) == 19
    assert cave_ins[3].mnemonic == "tst" and "0xfffffff0" in cave_ins[3].op_str
    assert cave_ins[15].mnemonic == "b" and int(cave_ins[15].op_str.split("#")[1], 16) == t["gvb_plt"]
    assert cave_ins[18].mnemonic == "ret"

    plt_map = resolve_plt_syms(mpr_path, raw)
    rtmeta_va = next(v for _, (_, n, v) in plt_map.items() if "GetRtMetaSize" in n)
    data_refs = find_calc_refs(raw, t["calc_va"], rtmeta_va)
    uc_stock = setup_emu(mpr_path, raw, plt_map, data_refs)
    uc_patch = setup_emu(mpr_path, patched, plt_map, data_refs)

    tests_passed = 0

    for vq in range(56):
        s_ret = call_func(uc_stock, t["gvb_va"], vq)
        p_ret = call_func(uc_patch, t["gvb_va"], vq)
        assert s_ret == p_ret, f"GetVideoBitrate({vq}) changed: {s_ret} != {p_ret}"
        tests_passed += 1

    for comb, fps, vq, key, label in builder.BUMPED_300M_TUPLES:
        p = make_param(comb, fps, vq)
        uc_patch.mem_write(PARAM_ADDR, p)
        got = call_func(uc_patch, cave_va, vq, 0, PARAM_ADDR)
        assert got == 300000, f"{t['dir']} cave({comb},{fps},{vq}) got {got} != 300000"
        tests_passed += 1

    for comb, fps, vq, desc in NON_BUMPED_TUPLES:
        p = make_param(comb, fps, vq)
        uc_patch.mem_write(PARAM_ADDR, p)
        got = call_func(uc_patch, cave_va, vq, 0, PARAM_ADDR)
        exp = call_func(uc_stock, t["gvb_va"], vq)
        assert got == exp, f"{t['dir']} cave({desc}) got {got} != stock {exp}"
        tests_passed += 1

    res_ins = list(md.disasm(raw[t["calc_va"] + 0x230 : t["calc_va"] + 0x240], t["calc_va"] + 0x230))
    reserve_single = int(res_ins[2].op_str.split("#")[1], 16)
    reserve_proxy = (1 << 32) | int(res_ins[0].op_str.split("#")[1], 16)

    sample_times = {}
    for comb, fps, vq, key, label in builder.BUMPED_300M_TUPLES:
        p = make_param(comb, fps, vq, acomb=0, ach=1, proxy=0)
        uc_stock.mem_write(PARAM_ADDR, p)
        uc_stock.mem_write(OUT_ADDR, b"\x00" * 4)
        uc_patch.mem_write(PARAM_ADDR, p)
        uc_patch.mem_write(OUT_ADDR, b"\x00" * 4)
        call_func(uc_stock, t["calc_va"], PARAM_ADDR, OUT_ADDR)
        call_func(uc_patch, t["calc_va"], PARAM_ADDR, OUT_ADDR)
        s_sec = struct.unpack("<I", uc_stock.mem_read(OUT_ADDR, 4))[0]
        p_sec = struct.unpack("<I", uc_patch.mem_read(OUT_ADDR, 4))[0]
        fps_num = 24 if fps == 0 else 25
        stock_kbps = call_func(uc_stock, t["gvb_va"], vq)
        usable = FREE_BYTES - reserve_single
        exp_s = usable // ((stock_kbps * 1000) // 8 + 192000 + 0x1067B + fps_num * 0x2C00)
        exp_p = usable // ((300000 * 1000) // 8 + 192000 + 0x1067B + fps_num * 0x2C00)
        assert s_sec == exp_s, f"{t['dir']} key={key} stock sec={s_sec} != exp {exp_s}"
        assert p_sec == exp_p, f"{t['dir']} key={key} patched sec={p_sec} != exp {exp_p}"
        if fps == 0:
            sample_times[f"vq{vq}"] = [s_sec, p_sec, fmt_hms(s_sec), fmt_hms(p_sec), round(s_sec / p_sec, 3)]
        tests_passed += 1

    p = make_param(5, 0, 12, acomb=0, ach=1, proxy=1, pfps=0, pvq=2)
    uc_stock.mem_write(PARAM_ADDR, p)
    uc_stock.mem_write(OUT_ADDR, b"\x00" * 4)
    uc_patch.mem_write(PARAM_ADDR, p)
    uc_patch.mem_write(OUT_ADDR, b"\x00" * 4)
    call_func(uc_stock, t["calc_va"], PARAM_ADDR, OUT_ADDR)
    call_func(uc_patch, t["calc_va"], PARAM_ADDR, OUT_ADDR)
    ps_sec = struct.unpack("<I", uc_stock.mem_read(OUT_ADDR, 4))[0]
    pp_sec = struct.unpack("<I", uc_patch.mem_read(OUT_ADDR, 4))[0]
    usable_p = FREE_BYTES - reserve_proxy
    exp_ps = usable_p // ((100000 * 1000) // 8 + 192000 + 0x1067B + 0x144FB + 24 * 0x2C00 + (12000 * 1000) // 8 + 24 * 0xA00)
    exp_pp = usable_p // ((300000 * 1000) // 8 + 192000 + 0x1067B + 0x144FB + 24 * 0x2C00 + (12000 * 1000) // 8 + 24 * 0xA00)
    assert ps_sec == exp_ps and pp_sec == exp_pp, f"proxy mismatch: {ps_sec}/{pp_sec} vs {exp_ps}/{exp_pp}"
    sample_times["vq12_proxy"] = [ps_sec, pp_sec, fmt_hms(ps_sec), fmt_hms(pp_sec), round(ps_sec / pp_sec, 3)]
    tests_passed += 1

    for comb, fps, vq, desc in NON_BUMPED_TUPLES[:21]:
        p = make_param(comb, fps, vq, acomb=0, ach=1, proxy=0)
        uc_stock.mem_write(PARAM_ADDR, p)
        uc_stock.mem_write(OUT_ADDR, b"\x00" * 4)
        uc_patch.mem_write(PARAM_ADDR, p)
        uc_patch.mem_write(OUT_ADDR, b"\x00" * 4)
        call_func(uc_stock, t["calc_va"], PARAM_ADDR, OUT_ADDR)
        call_func(uc_patch, t["calc_va"], PARAM_ADDR, OUT_ADDR)
        s_sec = struct.unpack("<I", uc_stock.mem_read(OUT_ADDR, 4))[0]
        p_sec = struct.unpack("<I", uc_patch.mem_read(OUT_ADDR, 4))[0]
        assert s_sec == p_sec, f"{t['dir']} CalcRecordableTime({desc}) delta: {s_sec} != {p_sec}"
        tests_passed += 1

    return {
        "model": t["model"],
        "firmware": t["firmware"],
        "wave": t["wave"],
        "version_txt": t["version_txt"],
        "sha256": raw_sha,
        "hook_va": hex(hook_va),
        "cave_va": hex(cave_va),
        "cave_len": 100,
        "gvb_plt": hex(t["gvb_plt"]),
        "reserve_single": hex(reserve_single),
        "reserve_proxy": hex(reserve_proxy),
        "diff_bytes": len(diff_offs),
        "rela_overlaps": rela_hits,
        "putback_exact": True,
        "tests_passed": tests_passed,
        "sample_times": sample_times,
    }


def main():
    ap = argparse.ArgumentParser(description="Unicorn ARM64 verifier for maximapple.og-remaintime-300m")
    ap.add_argument("--fw-root", required=True, help="Root dir of unpacked firmwares")
    ap.add_argument("--out", default="", help="Optional path to write JSON summary")
    ap.add_argument("--only-wave", default="", help="Optional filter (e.g. '28b')")
    args = ap.parse_args()

    all_res = []
    total_tests = 0
    for t in builder.TARGETS:
        if args.only_wave and t["wave"] != args.only_wave:
            continue
        r = verify_target(t, args.fw_root)
        all_res.append(r)
        total_tests += r["tests_passed"]
        st = r["sample_times"]
        print(
            f"PASS [{r['wave']}] {r['model']:9s} {r['firmware']}: {r['tests_passed']}/127 | "
            f"diff={r['diff_bytes']}B | rela=0 | putback=EXACT | "
            f"VQ12 {st['vq12'][2]}->{st['vq12'][3]} ({st['vq12'][4]}x) | "
            f"VQ37 {st['vq37'][2]}->{st['vq37'][3]} | "
            f"VQ22 {st['vq22'][2]}->{st['vq22'][3]} | "
            f"proxy {st['vq12_proxy'][2]}->{st['vq12_proxy'][3]}"
        )
    print(f"\nTOTAL: {len(all_res)}/{len(all_res)} targets PASS, {total_tests}/{total_tests} Unicorn ARM64 checks PASS (OFFLINE-EMULATED ONLY)")
    if args.out:
        os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
        with open(args.out, "w", encoding="utf-8") as f:
            json.dump({"status": "OFFLINE-EMULATED ONLY", "total_targets": len(all_res), "total_tests": total_tests, "results": all_res}, f, indent=2)
            f.write("\n")


if __name__ == "__main__":
    main()
