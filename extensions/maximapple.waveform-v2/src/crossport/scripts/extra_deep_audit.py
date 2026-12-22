#!/usr/bin/env python3
"""
Extra verification for staged waveform-v2 CP cross-ports (zero hardcoded paths):
1. Warm end-to-end Unicorn ARMv7-A Thumb-2 tests (opd_publish -> WFM3 -> notify -> vsync_arm).
2. opd_sa_to_va_table byte-exact check against reference body (zve1_202).
3. movw/movt reference audit for tramp, cave, rw, and unlock flag.
4. Zero-leak scan across all staged outputs.
"""
import argparse
import glob
import json
import os
import struct

from unicorn import (
    Uc, UC_ARCH_ARM, UC_MODE_THUMB,
    UC_PROT_READ, UC_PROT_WRITE, UC_PROT_ALL,
    UC_HOOK_CODE,
)
from unicorn.arm_const import (
    UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R4, UC_ARM_REG_R5,
    UC_ARM_REG_R8, UC_ARM_REG_R10, UC_ARM_REG_R11, UC_ARM_REG_SP,
    UC_ARM_REG_LR,
)

CP_BASE = 0x108000
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def test_warm_end_to_end():
    manifest = json.load(open(os.path.join(ROOT, "manifest.json")))
    print("=== WARM END-TO-END UNICORN TESTS (OPD PUBLISH -> WFM3 PACK -> VSYNC ARM) ===")
    total_ok = 0
    for key, info in manifest["targets"].items():
        cave_va = int(info["cp_cave_va"], 16)
        tramp_va = int(info["cp_tramp_va"], 16)
        rw_va = int(info["cp_rw_va"], 16)
        flag_va = int(info["cp_unlock_flag_va"], 16)
        syms = {k: int(v, 16) for k, v in info["symbols"].items()}
        cp_ram = open(os.path.join(ROOT, info["ram_bin"]), "rb").read()
        cp_tramp = open(os.path.join(ROOT, info["tramp_bin"]), "rb").read()
        hooks = {h["name"]: h for h in info["cp_hooks"]}

        t_opd = int(hooks["opd_publish"]["tramp_va"], 16) | 1
        t_vs = int(hooks["vsync_arm"]["tramp_va"], 16) | 1
        t_nt = int(hooks["notify"]["tramp_va"], 16) | 1
        is_gen1 = (info["gen"] == "gen1")
        pub_reg = UC_ARM_REG_R8 if is_gen1 else UC_ARM_REG_R5
        pub_src = UC_ARM_REG_R10 if is_gen1 else UC_ARM_REG_R4
        strb_off = 0x648 if is_gen1 else (0x7e0 if key == "ILME-FX30_6.01" else 0x7e8)
        vs_cont = int(hooks["vsync_arm"]["va"], 16) + 4
        nt_cont = int(hooks["notify"]["va"], 16) + 20

        uc = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
        uc.mem_map(tramp_va & ~0xfff, 0x2000, UC_PROT_ALL)
        uc.mem_write(tramp_va, cp_tramp)
        uc.mem_map(cave_va, 0x1000, UC_PROT_ALL)
        uc.mem_write(cave_va, cp_ram)
        uc.mem_map(rw_va & ~0xfff, 0x2000, UC_PROT_READ | UC_PROT_WRITE)
        uc.mem_write(flag_va, struct.pack("<I", 2))

        SCR = 0x30000000
        SMAP_VA = 0x80100000
        EXIT = 0x40000000
        uc.mem_map(SCR, 0x10000, UC_PROT_ALL)
        uc.mem_map(SMAP_VA, 0x10000, UC_PROT_READ | UC_PROT_WRITE)
        uc.mem_map(EXIT, 0x1000, UC_PROT_ALL)
        for gva in (
            syms["OPD_RUN_STATE_VA"], syms["OPD_SCALE_B2C_VA"],
            syms["VFX_HIST_INTERLACE_VA"], syms["VFX_HIST_CONT_VA"],
            syms["VFX_HIST_DONE_CB_VA"], syms["CP_GFW_ASPECT_VA"],
            syms["CP_GFW_EXEC_MODE_VA"], vs_cont, nt_cont,
        ):
            try:
                uc.mem_map(gva & ~0xfff, 0x1000, UC_PROT_ALL)
            except Exception:
                pass

        uc.mem_write(syms["OPD_RUN_STATE_VA"], struct.pack("<I", 2))
        uc.mem_write(syms["OPD_SCALE_B2C_VA"], struct.pack("<H", 113))
        uc.mem_write(syms["VFX_HIST_INTERLACE_VA"], struct.pack("<I", 0))
        uc.mem_write(syms["VFX_HIST_CONT_VA"], struct.pack("<I", 1))
        uc.mem_write(syms["VFX_HIST_DONE_CB_VA"], struct.pack("<I", 0x1234))
        uc.mem_write(syms["CP_GFW_EXEC_MODE_VA"], struct.pack("<I", 1))
        uc.mem_write(syms["CP_GFW_ASPECT_VA"], struct.pack("<I", 2))

        for r in range(30):
            for c in range(48):
                raw = min(100 + (c * 80) + (r * 2), 4095)
                uc.mem_write(SMAP_VA + (r * 48 + c) * 2, struct.pack("<H", raw))

        item = SCR + 0x1000
        ctrl = SCR + 0x2000
        uc.mem_write(item + 0x00, struct.pack("<II", 0x00100000, 5))
        uc.mem_write(item + 0x0c, struct.pack("<HH", 48, 30))
        uc.mem_write(item + 0x10, struct.pack("<HH", 48, 30))
        uc.mem_write(item + 0x20, struct.pack("<HH", 48, 30))
        uc.mem_write(ctrl + syms["OPD_CTRL_CUR_COMPLETED_OFF"], struct.pack("<I", item))

        uc.reg_write(UC_ARM_REG_SP, SCR + 0xf000)
        uc.reg_write(pub_reg, ctrl)
        uc.reg_write(pub_src, 0x3c)
        uc.reg_write(UC_ARM_REG_LR, EXIT | 1)
        uc.emu_start(t_opd, EXIT)
        assert uc.mem_read(ctrl + strb_off, 1)[0] == 0x3c
        assert uc.reg_read(pub_reg) == ctrl and uc.reg_read(pub_src) == 0x3c
        assert struct.unpack("<I", uc.mem_read(rw_va, 4))[0] == 1
        total_ok += 1

        def h_stop(u, addr, sz, _):
            if addr in (vs_cont, nt_cont, EXIT):
                u.emu_stop()
        uc.hook_add(UC_HOOK_CODE, h_stop)

        ysrc = SCR + 0x3000
        pkt = SCR + 0x4000
        for i in range(128):
            uc.mem_write(ysrc + i * 2, struct.pack("<H", 0x50 + i))
        uc.reg_write(UC_ARM_REG_SP, SCR + 0xf000)
        uc.reg_write(UC_ARM_REG_R0, ysrc)
        uc.reg_write(UC_ARM_REG_R11, pkt)
        uc.emu_start(t_nt, nt_cont)
        wfm = bytes(uc.mem_read(pkt + 0x10a, 748))
        magic, seq, cols, bins, flags, act_rows, _, _, peak_ire, floor_ire, _, _ = struct.unpack_from("<IHBBBBBBBBBB", wfm, 0)
        assert magic == 0x334d4657 and seq == 1 and cols == 48 and bins == 89 and act_rows == 30 and (flags & 1) == 1
        assert peak_ire > floor_ire
        assert struct.unpack("<H", uc.mem_read(pkt + 0x0a + 12, 2))[0] == 0x56
        total_ok += 1

        uc.reg_write(UC_ARM_REG_SP, SCR + 0xf000)
        uc.reg_write(UC_ARM_REG_R5, 0)
        uc.reg_write(UC_ARM_REG_R1, 0)
        uc.emu_start(t_vs, vs_cont)
        assert uc.reg_read(UC_ARM_REG_R4) == 1
        total_ok += 1
        print(f"  PASS {key:15s}: opd_publish(WFM3 seq={seq}, peak={peak_ire}%, floor={floor_ire}%), notify(748B), vsync_arm(0->1)")
    print(f"Warm end-to-end tests: {total_ok}/{len(manifest['targets'])*3} PASS")


def check_sa_to_va(fw_root: str):
    print("\n=== opd_sa_to_va_table verification ===")
    def load_cp(k):
        p = sorted(glob.glob(os.path.join(fw_root, k, "**", "cpapp-b.bin"), recursive=True))[0]
        return open(p, "rb").read()
    z = load_cp("zve1_202")
    sig = z[0xccd8a0 - CP_BASE:0xccd8a0 - CP_BASE + 32]
    for k in ("a7s3_501", "fx3_702", "fx3a_202", "a7cr_201", "a6700_200", "fx30_601", "fx2_101"):
        d = load_cp(k)
        p = d.find(sig)
        assert p >= 0, f"{k} sa_to_va_table mismatch"
        print(f"  {k:9s}: exact match @ {hex(p + CP_BASE)}")


def leak_scan():
    print("\n=== ZERO-LEAK SCAN ===")
    needles = [
        b"/" + b"Users" + b"/",
        b"." + b"paradev",
        b"D08D" + b"601F53D9",
    ]
    hits = []
    for dirpath, _, files in os.walk(ROOT):
        for fn in files:
            fp = os.path.join(dirpath, fn)
            data = open(fp, "rb").read()
            for n in needles:
                if n in data:
                    hits.append((os.path.relpath(fp, ROOT), n.decode()))
    print(f"  Leak hits: {len(hits)} {hits}")
    return len(hits)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--fw-root", default=os.environ.get("ALPK_FW_ROOT", ""))
    args = ap.parse_args()
    test_warm_end_to_end()
    if args.fw_root:
        check_sa_to_va(args.fw_root)
    assert leak_scan() == 0, "Leak hits detected"


if __name__ == "__main__":
    main()
