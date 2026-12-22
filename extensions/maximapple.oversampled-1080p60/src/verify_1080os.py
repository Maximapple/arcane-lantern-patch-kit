#!/usr/bin/env python3
"""Reproducible offline verifier for maximapple.oversampled-1080p60 (alext/1).

Checks all 13 cpapp-b.bin guards/writes per APS-C body (ILCE-6700 2.00,
ILME-FX30 6.01, ZV-E10M2 1.02) and runs Unicorn ARM/Thumb-2 emulation on
the SPC width/height clamping stub and PSF slot B selector.
"""
import argparse, json, struct
from pathlib import Path
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_HOOK_CODE
from unicorn import arm_const as A

CP_BASE = 0x108000
ROOT_EXT = Path(__file__).resolve().parents[1]
SPECS = {
    ("ILCE-6700", "2.00"): ("a6700_200",   0x00906D82, 0x009199C8, 0x60, 0x62, 0x00389D10),
    ("ILME-FX30", "6.01"): ("fx30_601",    0x0087DBA0, 0x00890860, 0x40, 0x42, 0x0034CF04),
    ("ZV-E10M2",  "1.02"): ("zve10m2_102", 0x008A8D4A, 0x008BBFC4, 0x60, 0x62, 0x0034C114),
}

def find_cp(fw_root: Path, sub: str) -> Path:
    for rel in ("0700_part_image/dev/nflasha8/cpapp-b.bin", "0700_part_image/dev/nflasha8_unpacked/cpapp-b.bin"):
        p = fw_root / sub / rel
        if p.exists():
            return p
    raise FileNotFoundError(sub)

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--fw-root", type=Path, required=True)
    args = ap.parse_args()

    for (model, fw), (sub, slot_va, spc_va, w_off, h_off, poly_va) in SPECS.items():
        cp = find_cp(args.fw_root, sub).read_bytes()
        tj = json.loads((ROOT_EXT / "targets" / f"{model}_{fw}.json").read_text())
        ops = tj["modules"][0]["ops"]
        patched = bytearray(cp)
        for op in ops:
            addr = int(op["addr"], 16)
            if op["op"] == "guard":
                exp = bytes.fromhex(op["bytes"])
                got = cp[addr - CP_BASE : addr - CP_BASE + len(exp)]
                assert got == exp, f"{model} guard fail at {addr:#x}"
            elif op["op"] == "write":
                old, new = bytes.fromhex(op["old"]), bytes.fromhex(op["new"])
                got = bytes(patched[addr - CP_BASE : addr - CP_BASE + len(old)])
                assert got == old, f"{model} old fail at {addr:#x}"
                patched[addr - CP_BASE : addr - CP_BASE + len(new)] = new

        uc = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
        uc.mem_map(0x100000, 0x1300000)
        uc.mem_map(0x2000000, 0x10000)
        uc.mem_write(CP_BASE, bytes(patched))
        hit = []
        uc.hook_add(UC_HOOK_CODE, lambda u, a, s, _: (
            hit.append((struct.unpack("<H", u.mem_read(0x2000000 + w_off, 2))[0],
                        struct.unpack("<H", u.mem_read(0x2000000 + h_off, 2))[0])),
            u.emu_stop()), begin=poly_va, end=poly_va)
        for iw, ih, ew, eh in [(1984, 1116, 5952, 3348), (1920, 1080, 5952, 3348),
                               (2048, 1152, 5952, 3348), (3840, 2160, 3840, 2160),
                               (6192, 4128, 6192, 4128)]:
            hit.clear()
            uc.mem_write(0x2000000, b"\x00" * 0x100)
            uc.mem_write(0x2000000 + w_off, struct.pack("<H", iw))
            uc.mem_write(0x2000000 + h_off, struct.pack("<H", ih))
            uc.reg_write(A.UC_ARM_REG_R0, 0x2000000)
            uc.reg_write(A.UC_ARM_REG_R1, 0x2000100)
            uc.reg_write(A.UC_ARM_REG_SP, 0x200F000)
            uc.emu_start(spc_va | 1, spc_va + 0x40, count=30)
            assert hit == [(ew, eh)], f"{model} SPC {iw}x{ih} -> {hit}"

        for sel in (0, 1):
            uc.mem_write(0x2001000, b"\x00" * 0x400)
            uc.reg_write(A.UC_ARM_REG_R1, 0x2001000)
            uc.reg_write(A.UC_ARM_REG_R0, sel)
            uc.emu_start((slot_va - 2) | 1, slot_va + 14, count=10)
            assert uc.reg_read(A.UC_ARM_REG_R3) == 0x200137C, f"{model} slot B sel={sel}"
        print(f"PASS {model} {fw}")

if __name__ == "__main__":
    main()
