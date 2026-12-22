#!/usr/bin/env python3
"""Generate and Unicorn-verify maximapple.video-nr-off (alext/1) for all 16 BIONZ XR bodies.

Disables both Temporal Video NR (CamNrv D840 store -> zeroed r3) and Spatial Video NR
(CAMNRS CalcParam / IsCamNrsDisabled) in cpapp-b.bin RAM (core API 4, zero code caves,
zero flash writes, zero overlap with Arcane Lantern Patch Kit extensions/catalogue).

Based on Himpq/Pilot modules/video_modes/video_nr.h (ILCE-6700 FW 2.00, MIT).
"""

import glob
import hashlib
import json
import os
import re
import sys

from capstone import Cs, CS_ARCH_ARM, CS_MODE_THUMB
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_HOOK_CODE
from unicorn.arm_const import (
    UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3,
    UC_ARM_REG_R6, UC_ARM_REG_R8, UC_ARM_REG_R9, UC_ARM_REG_R10, UC_ARM_REG_R11,
    UC_ARM_REG_SP, UC_ARM_REG_LR, UC_ARM_REG_PC, UC_ARM_REG_CPSR,
)

CP_BASE = 0x108000
FW_ROOT = os.environ["ALPK_FW_ROOT"]
OUT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TGT_DIR = os.path.join(OUT_DIR, "targets")

BODIES = [
    ("a6700_200",   "ILCE-6700", "2.00", "32001_06.2025052401", "gen2"),
    ("a7c2_201",    "ILCE-7CM2", "2.01", "32014_05.2025101101", "gen2"),
    ("a7cr_201",    "ILCE-7CR",  "2.01", "32013_05.2025101101", "gen2"),
    ("a7r5_400",    "ILCE-7RM5", "4.00", "31180_08.2025103103", "gen2"),
    ("fx30_601",    "ILME-FX30", "6.01", "31182_15.2025122501", "gen2"),
    ("zve1_202",    "ZV-E1",     "2.02", "32000_08.2025101101", "gen2"),
    ("a1m2_400",    "ILCE-1M2",  "4.00", "34023_06.2025100701", "gen3"),
    ("a9m3_400",    "ILCE-9M3",  "4.00", "32005_07.2025101101", "gen3"),
    ("fx2_101",     "ILME-FX2",  "1.01", "45002_02.2025101101", "gen3"),
    ("zve10m2_102", "ZV-E10M2",  "1.02", "33002_03.2025101101", "gen3"),
    ("a1_400",      "ILCE-1",    "4.00", "39185_14.2025110501", "gen1"),
    ("a7iv_602",    "ILCE-7M4",  "6.02", "30181_18.2026041801", "gen1"),
    ("a7s3_501",    "ILCE-7SM3", "5.01", "39183_16.2026041504", "gen1"),
    ("fx3_702",     "ILME-FX3",  "7.02", "39180_21.2025122503", "gen1"),
    ("fx3a_202",    "ILME-FX3A", "2.02", "39181_05.2025122504", "gen1"),
    ("fx6_602",     "ILME-FX6",  "6.02", "49186_18.2026091001", "gen1"),
]

PAT_CAMNRV = bytes([
    0x06, 0xe0, 0x00, 0x23, 0x13, 0x60, 0x4d, 0xf6,
    0x40, 0x02, 0x90, 0xf8, 0x24, 0x00, 0x88, 0x50,
    0x01, 0x20, 0xc1, 0xf8, 0x10, 0x09, 0x70, 0x47,
])
PAT_CAMNRS_G2 = bytes([
    0x39, 0x20, 0x99, 0xf8, 0x8a, 0x01, 0x01, 0x28,
    0x05, 0xd1, 0x00, 0x20, 0x70, 0x82, 0xc6, 0xe9,
    0x00, 0x00, 0xb0, 0x60, 0xf1, 0xe0, 0x99, 0xf8,
])
PAT_ISNRS_G23_PRE = bytes([
    0x1a, 0xf8, 0x00, 0x10, 0x03, 0x29, 0x02, 0xd2,
    0x01, 0xf0, 0x01, 0x00, 0x04, 0xe0,
])
PAT_ISNRS_G1 = bytes([
    0x1b, 0xf8, 0x00, 0x10, 0x03, 0x29, 0x80, 0xf0,
    0x07, 0x81, 0xc8, 0x07, 0x00, 0xf0, 0x08, 0x81,
    0x00, 0x20, 0x54, 0x21,
])

md = Cs(CS_ARCH_ARM, CS_MODE_THUMB)


def find_unique(data: bytes, pat: bytes, label: str) -> int:
    hits = [m.start() for m in re.finditer(re.escape(pat), data)]
    if len(hits) != 1:
        raise RuntimeError(f"{label}: expected 1 hit, got {len(hits)}: {[hex(h + CP_BASE) for h in hits]}")
    return hits[0]


def make_uc(code_va: int, code: bytes, data_pages=()):
    uc = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
    pg = code_va & ~0xFFF
    sz = ((code_va - pg + len(code) + 0xFFF) & ~0xFFF) + 0x1000
    uc.mem_map(pg, sz)
    uc.mem_write(code_va, code)
    for dva in data_pages:
        dpg = dva & ~0xFFF
        try:
            uc.mem_map(dpg, 0x10000)
        except Exception:
            pass
    uc.mem_map(0x40000000, 0x10000)
    uc.reg_write(UC_ARM_REG_SP, 0x40008000)
    return uc


def verify_camnrv_unicorn(code_va: int, raw: bytes, patched: bool) -> int:
    # Run from offset +2 (skip initial b #exit) with r0=src_struct, r1=dst_obj, r2=flag_ptr
    # dst_obj+0xD840 should receive r0->+0x24 (0x5a) in stock, 0 in patched.
    uc = make_uc(code_va, raw, data_pages=(0x20000000, 0x20010000, 0x20020000))
    uc.mem_write(0x20000024, b"\x5a")  # CamNrv value = 0x5a (non-zero!)
    uc.mem_write(0x2001d840, b"\xee\xee\xee\xee")
    uc.mem_write(0x20020000, b"\xff\xff\xff\xff")
    uc.reg_write(UC_ARM_REG_R0, 0x20000000)
    uc.reg_write(UC_ARM_REG_R1, 0x20010000)
    uc.reg_write(UC_ARM_REG_R2, 0x20020000)
    uc.reg_write(UC_ARM_REG_LR, 0xdead0001)
    uc.emu_start((code_va + 2) | 1, 0xdead0000)
    d840 = int.from_bytes(uc.mem_read(0x2001d840, 4), "little")
    flag = int.from_bytes(uc.mem_read(0x20010910, 4), "little")
    assert flag == 1, f"flag={flag}"
    return d840


def verify_isnrs_g23_unicorn(code_va: int, raw: bytes, val: int) -> int:
    # Input: r10=table, r0=0 -> table[0]=val.
    # +0 ldrb.w r1,[sl,r0]; +4 cmp r1,#3; +6 bhs +14; +8 and/orr r0,r1,#1; +12 b +24; +14 err_log; +24 ret
    uc = make_uc(code_va, raw + b"\x00\x00", data_pages=(0x20000000,))
    uc.mem_write(0x20000000, bytes([val]))
    uc.reg_write(UC_ARM_REG_R10, 0x20000000)
    uc.reg_write(UC_ARM_REG_R0, 0)
    uc.reg_write(UC_ARM_REG_R1, 0)
    reached = []
    def hk(u, addr, size, user_data):
        if addr == code_va + 24:
            reached.append("ret")
            u.emu_stop()
        elif addr == code_va + 14:
            reached.append("err_log")
            u.emu_stop()
    uc.hook_add(UC_HOOK_CODE, hk)
    uc.emu_start(code_va | 1, code_va + 0x100, count=20)
    return uc.reg_read(UC_ARM_REG_R0) if "ret" in reached else -1


def verify_camnrs_calc_g2_unicorn(code_va: int, raw: bytes, flag_val: int) -> tuple:
    # Run from +0 (or +2) until reaching clear path end (+16/+20) or bne target (+22).
    uc = make_uc(code_va, raw, data_pages=(0x20000000, 0x20010000))
    uc.mem_write(0x2000018a, bytes([flag_val]))
    uc.mem_write(0x20010000, b"\xaa" * 0x20)
    uc.reg_write(UC_ARM_REG_R9, 0x20000000)
    uc.reg_write(UC_ARM_REG_R6, 0x20010000)
    outcome = []
    def hk(u, addr, size, user_data):
        if addr == code_va + 20:
            outcome.append("cleared")
            u.emu_stop()
        elif addr == code_va + 22:
            outcome.append("normal_calc")
            u.emu_stop()
    uc.hook_add(UC_HOOK_CODE, hk)
    uc.emu_start(code_va | 1, code_va + 0x40, count=20)
    return (outcome[0] if outcome else "none", bytes(uc.mem_read(0x20010000, 0x14)))


def verify_camnrs_calc_g3_unicorn(code_va: int, raw: bytes, flag_val: int, dst_reg_idx: int, stock_tgt: int, clear_end: int) -> tuple:
    # raw starts at `ldrb.w r1, [r1, #0x1a2]` (offset 0)
    # Preload r0=0 (verified by static disassembly of preceding `movs r0, #0`), r1=0x20000000
    uc = make_uc(code_va, raw, data_pages=(0x20000000, 0x20010000))
    uc.mem_write(0x200001a2, bytes([flag_val]))
    uc.mem_write(0x20010000, b"\xaa" * 0x20)
    uc.reg_write(UC_ARM_REG_R0, 0)
    uc.reg_write(UC_ARM_REG_R1, 0x20000000)
    uc.reg_write(dst_reg_idx, 0x20010000)
    outcome = []
    def hk(u, addr, size, user_data):
        if addr == clear_end:
            outcome.append("cleared")
            u.emu_stop()
        elif addr == stock_tgt:
            outcome.append("normal_calc")
            u.emu_stop()
    uc.hook_add(UC_HOOK_CODE, hk)
    uc.emu_start(code_va | 1, code_va + 0x40, count=20)
    return (outcome[0] if outcome else "none", bytes(uc.mem_read(0x20010000, 0x14)))


def verify_isnrs_g1_unicorn(code_va: int, raw: bytes, val: int) -> str:
    # raw starts at `ldrb.w r1, [fp, r0]` (0x00), +10 is `lsls r0, r1, #0x1f` (or `movs r0, #1`)
    # +12 is `beq.w #enabled_path`, +16 is `movs r0, #0` (disabled clear path!)
    uc = make_uc(code_va, raw, data_pages=(0x20000000,))
    uc.mem_write(0x20000000, bytes([val]))
    uc.reg_write(UC_ARM_REG_R11, 0x20000000)
    uc.reg_write(UC_ARM_REG_R0, 0)
    insns = list(md.disasm(raw, code_va))
    bhs_tgt = int(insns[2].op_str.lstrip("#"), 16)
    beq_tgt = int(insns[4].op_str.lstrip("#"), 16)
    disabled_pc = insns[5].address
    outcome = []
    def hk(u, addr, size, user_data):
        if addr == disabled_pc:
            outcome.append("disabled")
            u.emu_stop()
        elif addr == beq_tgt:
            outcome.append("enabled")
            u.emu_stop()
        elif addr == bhs_tgt:
            outcome.append("invalid")
            u.emu_stop()
    uc.hook_add(UC_HOOK_CODE, hk)
    uc.emu_start(code_va | 1, code_va + 0x20, count=10)
    return outcome[0] if outcome else "none"


def main():
    os.makedirs(TGT_DIR, exist_ok=True)
    targets_manifest = []
    summary_rows = []

    for slug, model, fw, ver_txt, gen in BODIES:
        cp_path = glob.glob(os.path.join(FW_ROOT, slug, "**", "cpapp-b.bin"), recursive=True)[0]
        data = open(cp_path, "rb").read()
        cp_sha16 = hashlib.sha256(data).hexdigest()[:16]

        ops = []
        notes = []

        # 1) CamNrv_D840 (all 16 bodies, identical 24 B pattern)
        off1 = find_unique(data, PAT_CAMNRV, f"{slug}:CamNrv_D840")
        va1 = off1 + CP_BASE
        s1_stock = data[off1:off1 + 24]
        s1_patch = bytearray(s1_stock)
        s1_patch[14] = 0x8B  # str r0, [r1, r2] -> str r3, [r1, r2] (r3==0)
        assert verify_camnrv_unicorn(va1, s1_stock, False) == 0x5A
        assert verify_camnrv_unicorn(va1, bytes(s1_patch), True) == 0x00
        ops.append({"op": "guard", "space": "cp", "addr": hex(va1), "bytes": s1_stock.hex()})
        ops.append({"op": "write", "space": "cp", "addr": hex(va1 + 14), "old": "88", "new": "8b"})
        notes.append(f"CamNrv={hex(va1)}")

        if gen == "gen2":
            off2 = find_unique(data, PAT_CAMNRS_G2, f"{slug}:CAMNRS_CalcParam")
            va2 = off2 + CP_BASE
            s2_stock = data[off2:off2 + 24]
            s2_patch = bytearray(s2_stock)
            s2_patch[8] = 0xFF  # bne +0xc -> bne -0x2 (clear path @ +10)
            st0, _ = verify_camnrs_calc_g2_unicorn(va2, s2_stock, 0)
            st1, b1 = verify_camnrs_calc_g2_unicorn(va2, s2_stock, 1)
            pt0, pb0 = verify_camnrs_calc_g2_unicorn(va2, bytes(s2_patch), 0)
            pt1, pb1 = verify_camnrs_calc_g2_unicorn(va2, bytes(s2_patch), 1)
            assert st0 == "normal_calc" and st1 == "cleared" and b1[:12] == b"\x00" * 12 and b1[18:20] == b"\x00\x00"
            assert pt0 == "cleared" and pt1 == "cleared" and pb0[:12] == b"\x00" * 12 and pb0[18:20] == b"\x00\x00"
            ops.append({"op": "guard", "space": "cp", "addr": hex(va2), "bytes": s2_stock.hex()})
            ops.append({"op": "write", "space": "cp", "addr": hex(va2 + 8), "old": f"{s2_stock[8]:02x}", "new": "ff"})
            notes.append(f"CAMNRS={hex(va2)}")

            off3 = find_unique(data, PAT_ISNRS_G23_PRE, f"{slug}:IsCamNrsDisabled")
            va3 = off3 + CP_BASE
            s3_stock = data[off3:off3 + 24]
            assert s3_stock[8] == 0x01
            s3_patch = bytearray(s3_stock)
            s3_patch[8] = 0x41  # and r0, r1, #1 -> orr r0, r1, #1
            assert [verify_isnrs_g23_unicorn(va3, s3_stock, v) for v in (0, 1, 2)] == [0, 1, 0]
            assert [verify_isnrs_g23_unicorn(va3, bytes(s3_patch), v) for v in (0, 1, 2)] == [1, 1, 3]  # all non-zero (disabled)
            assert verify_isnrs_g23_unicorn(va3, s3_stock, 3) == -1
            assert verify_isnrs_g23_unicorn(va3, bytes(s3_patch), 3) == -1
            ops.append({"op": "guard", "space": "cp", "addr": hex(va3), "bytes": s3_stock.hex()})
            ops.append({"op": "write", "space": "cp", "addr": hex(va3 + 8), "old": "01", "new": "41"})
            notes.append(f"IsCamNrsDisabled={hex(va3)}")

        elif gen == "gen3":
            # Locate IsCamNrsDisabled first, then find CAMNRS_CalcParam right before it
            off3 = find_unique(data, PAT_ISNRS_G23_PRE, f"{slug}:IsCamNrsDisabled")
            va3 = off3 + CP_BASE
            s3_stock = data[off3:off3 + 24]
            assert s3_stock[8] == 0x01
            s3_patch = bytearray(s3_stock)
            s3_patch[8] = 0x41
            assert [verify_isnrs_g23_unicorn(va3, s3_stock, v) for v in (0, 1, 2)] == [0, 1, 0]
            assert [verify_isnrs_g23_unicorn(va3, bytes(s3_patch), v) for v in (0, 1, 2)] == [1, 1, 3]  # all non-zero (disabled)
            assert verify_isnrs_g23_unicorn(va3, s3_stock, 3) == -1
            assert verify_isnrs_g23_unicorn(va3, bytes(s3_patch), 3) == -1

            win = data[off3 - 0x4000:off3]
            # Pattern: ldrb.w r1, [r1, #0x1a2]; cmp r1, #1; bne #imm; (strh/strd/str clear with r0==0)
            m2 = list(re.finditer(rb'\x91\xf8\xa2\x11\x01\x29.\xd1', win, re.DOTALL))
            assert len(m2) == 1, f"{slug}: expected 1 gen3 CAMNRS hit, got {len(m2)}"
            off2 = (off3 - 0x4000) + m2[0].start()
            va2 = off2 + CP_BASE
            # Verify preceding `movs r0, #0` exists and r0 is never written before off2
            pre_insns = list(md.disasm(data[off2 - 0x40:off2], va2 - 0x40))
            mov0 = [i for i in pre_insns if i.mnemonic == "movs" and i.op_str == "r0, #0"]
            assert mov0, f"{slug}: missing movs r0, #0 before CAMNRS"
            last_mov0 = mov0[-1]
            after_mov0 = [i for i in pre_insns if i.address > last_mov0.address]
            for i in after_mov0:
                ops_str = i.op_str.split(",")[0].strip() if i.op_str else ""
                if ops_str == "r0" and i.mnemonic not in ("cmp", "tst", "str", "strb", "strh"):
                    raise RuntimeError(f"{slug}: r0 modified at {hex(i.address)}: {i.mnemonic} {i.op_str}")
            s2_stock = data[off2:off2 + 24]
            dst_reg = UC_ARM_REG_R9 if slug == "a9m3_400" else UC_ARM_REG_R6
            s2_patch = bytearray(s2_stock)
            old_b = s2_stock[6]
            s2_patch[6] = 0xFF  # bne #next -> bne #clear_path (pc+4-2 = va2+8!)
            s2_insns = list(md.disasm(s2_stock, va2))
            stock_tgt = int(s2_insns[2].op_str.lstrip("#"), 16)
            clear_end = s2_insns[6].address
            st0, _ = verify_camnrs_calc_g3_unicorn(va2, s2_stock, 0, dst_reg, stock_tgt, clear_end)
            st1, b1 = verify_camnrs_calc_g3_unicorn(va2, s2_stock, 1, dst_reg, stock_tgt, clear_end)
            pt0, pb0 = verify_camnrs_calc_g3_unicorn(va2, bytes(s2_patch), 0, dst_reg, stock_tgt, clear_end)
            pt1, pb1 = verify_camnrs_calc_g3_unicorn(va2, bytes(s2_patch), 1, dst_reg, stock_tgt, clear_end)
            assert st0 == "normal_calc" and st1 == "cleared" and b1[:12] == b"\x00" * 12 and b1[18:20] == b"\x00\x00"
            assert pt0 == "cleared" and pt1 == "cleared" and pb0[:12] == b"\x00" * 12 and pb0[18:20] == b"\x00\x00"
            ops.append({"op": "guard", "space": "cp", "addr": hex(va2), "bytes": s2_stock.hex()})
            ops.append({"op": "write", "space": "cp", "addr": hex(va2 + 6), "old": f"{old_b:02x}", "new": "ff"})
            notes.append(f"CAMNRS={hex(va2)}")
            ops.append({"op": "guard", "space": "cp", "addr": hex(va3), "bytes": s3_stock.hex()})
            ops.append({"op": "write", "space": "cp", "addr": hex(va3 + 8), "old": "01", "new": "41"})
            notes.append(f"IsCamNrsDisabled={hex(va3)}")

        elif gen == "gen1":
            # Inlined IsCamNrsDisabled inside CAMNRS_CalcParam:
            #   ldrb.w r1, [fp, r0]; cmp r1, #3; bhs.w #log; lsls r0, r1, #31 (c8 07); beq.w #enabled
            # Replace `lsls r0, r1, #31` (c8 07) with `movs r0, #1` (01 20) -> Z=0 always -> disabled clear path!
            off3 = find_unique(data, PAT_ISNRS_G1, f"{slug}:IsCamNrsDisabled_g1")
            va3 = off3 + CP_BASE
            s3_stock = data[off3:off3 + 20]
            s3_patch = bytearray(s3_stock)
            s3_patch[10] = 0x01
            s3_patch[11] = 0x20
            assert [verify_isnrs_g1_unicorn(va3, s3_stock, v) for v in (0, 1, 2, 3)] == ["enabled", "disabled", "enabled", "invalid"]
            assert [verify_isnrs_g1_unicorn(va3, bytes(s3_patch), v) for v in (0, 1, 2, 3)] == ["disabled", "disabled", "disabled", "invalid"]
            ops.append({"op": "guard", "space": "cp", "addr": hex(va3), "bytes": s3_stock.hex()})
            ops.append({"op": "write", "space": "cp", "addr": hex(va3 + 10), "old": "c807", "new": "0120"})
            notes.append(f"IsCamNrsDisabled_inline={hex(va3)}")

        # Exact putback check on in-memory copy of cpapp-b.bin
        buf = bytearray(data)
        for op in ops:
            if op["op"] == "write":
                off = int(op["addr"], 16) - CP_BASE
                old = bytes.fromhex(op["old"])
                new = bytes.fromhex(op["new"])
                assert buf[off:off + len(old)] == old
                buf[off:off + len(old)] = new
        for op in reversed(ops):
            if op["op"] == "write":
                off = int(op["addr"], 16) - CP_BASE
                old = bytes.fromhex(op["old"])
                new = bytes.fromhex(op["new"])
                assert buf[off:off + len(new)] == new
                buf[off:off + len(new)] = old
        assert hashlib.sha256(buf).hexdigest() == hashlib.sha256(data).hexdigest()

        tfile = f"{model}_{fw}.json"
        target_obj = {
            "$schema": "../../../schemas/alext-target.schema.json",
            "model": model,
            "firmware": fw,
            "version_txt": ver_txt,
            "core_api_min": 4,
            "modules": [
                {
                    "name": "video_nr_off",
                    "kind": "patchset",
                    "ops": ops,
                }
            ],
        }
        with open(os.path.join(TGT_DIR, tfile), "w") as f:
            json.dump(target_obj, f, indent=2)
            f.write("\n")

        n_writes = sum(1 for o in ops if o["op"] == "write")
        n_bytes = sum(len(o["old"]) // 2 for o in ops if o["op"] == "write")
        evidence = (
            f"OFFLINE-EMULATED ONLY — not yet tested on physical hardware. "
            f"cpapp-b.bin sha256={cp_sha16} ({gen}; {n_writes} writes / {n_bytes} B; "
            f"{', '.join(notes)}); Unicorn Thumb-2 stock vs patched verified; putback SHA-256 exact."
        )
        targets_manifest.append({
            "model": model,
            "firmware": fw,
            "file": f"targets/{tfile}",
            "status": "emulated",
            "evidence": evidence,
        })
        summary_rows.append((model, fw, gen, n_writes, n_bytes, cp_sha16, notes))
        print(f"OK {model:10s} {fw:5s} ({gen}) writes={n_writes} bytes={n_bytes} {', '.join(notes)}")

    manifest = {
        "$schema": "../../schemas/alext-manifest.schema.json",
        "format": "alext/1",
        "id": "maximapple.video-nr-off",
        "name": "Video NR Off (Temporal + Spatial)",
        "version": "1.0.0",
        "category": "recording",
        "summary": "Disables Temporal (CamNrv D840) and Spatial (CAMNRS/IsCamNrsDisabled) video NR in cpapp-b.bin RAM across all 16 BIONZ XR bodies (core API 4, 0 caves, 3 B).",
        "authors": [{"name": "Maximapple"}],
        "licence": "GPL-3.0-only",
        "based_on": [
            {
                "what": "ILCE-6700 2.00 video_nr.h (CamNrv D840, CAMNRS CalcParam, IsCamNrsDisabled)",
                "by": "Himpq and Pilot contributors",
                "url": "https://github.com/Himpq/Pilot",
                "licence": "MIT",
                "changes": "Converted to RAM-only alext/1 cp patchset with full guards and ported/Unicorn-verified across all 15 additional BIONZ XR firmwares (Gen-1 inline lsls->movs, Gen-2 exact, Gen-3 hoisted movs r0,#0)."
            }
        ],
        "class": "code",
        "when": ["session", "wake"],
        "routes": ["card", "ram"],
        "requires": {"core_api": 4},
        "targets": targets_manifest,
    }
    with open(os.path.join(OUT_DIR, "extension.json"), "w") as f:
        json.dump(manifest, f, indent=2)
        f.write("\n")

    print(f"\nGenerated {len(targets_manifest)} targets in {OUT_DIR}")


if __name__ == "__main__":
    main()
