# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 Maximapple

"""Structural and Unicorn-emulation tests for poweroff-curtain (ILCE-6700 2.00).

OFFLINE-EMULATED ONLY — not yet tested on physical hardware.
"""

import json
import os
import struct
import tomllib
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
FW_ROOT = os.environ.get("AL_FIRMWARE_ROOT") or os.environ.get("ALPK_FW_ROOT")


def _elf_va_to_off(buf: bytes, va: int) -> int:
    phoff = struct.unpack_from("<Q", buf, 32)[0]
    phentsize, phnum = struct.unpack_from("<HH", buf, 54)
    for i in range(phnum):
        pt, _pf, off, vaddr, _pa, filesz, _memsz, _align = struct.unpack_from("<IIQQQQQQ", buf, phoff + i * phentsize)
        if pt == 1 and vaddr <= va < vaddr + filesz:
            return off + (va - vaddr)
    raise ValueError(f"VA {va:#x} not in any PT_LOAD file-backed segment")


class PoweroffCurtainTest(unittest.TestCase):
    def test_poweroff_curtain_only_targets_a6700(self):
        cams = sorted(
            p.relative_to(ROOT / "catalogue/cameras").as_posix()
            for p in (ROOT / "catalogue/cameras").glob("*/*/poweroff-curtain.json")
        )
        self.assertEqual(cams, ["ILCE-6700/2.00/poweroff-curtain.json"])
        doc = json.loads((ROOT / "catalogue/cameras/ILCE-6700/2.00/poweroff-curtain.json").read_text(encoding="utf-8"))
        writes = [o for m in doc["target"]["modules"] for o in m["ops"] if o["op"] == "write"]
        self.assertEqual(len(writes), 9)
        addrs = {w["addr"] for w in writes}
        self.assertIn("0x3f17334", addrs)
        self.assertIn("0x3f1773c", addrs)
        for w in writes:
            self.assertEqual(w["old"], "00")
            self.assertEqual(w["new"], "01")

    @unittest.skipUnless(FW_ROOT and os.path.isdir(FW_ROOT), "AL_FIRMWARE_ROOT / ALPK_FW_ROOT not set")
    def test_unicorn_emulation_with_firmware(self):
        try:
            from unicorn import UC_ARCH_ARM64, UC_HOOK_CODE, UC_MODE_ARM, Uc
            from unicorn.arm64_const import (
                UC_ARM64_REG_PC,
                UC_ARM64_REG_SP,
                UC_ARM64_REG_W0,
                UC_ARM64_REG_X0,
                UC_ARM64_REG_X2,
                UC_ARM64_REG_X30,
            )
        except ImportError:
            self.skipTest("unicorn not installed")

        fw_toml = ROOT / "catalogue/cameras/ILCE-6700/2.00/firmware.toml"
        extracted = tomllib.loads(fw_toml.read_text(encoding="utf-8"))["extracted_as"]
        a67_appfw = Path(os.path.realpath(Path(FW_ROOT) / extracted / "0700_part_image/dev/nflasha15/lib/appFw.so"))
        d = a67_appfw.read_bytes()

        doc = json.loads((ROOT / "catalogue/cameras/ILCE-6700/2.00/poweroff-curtain.json").read_text(encoding="utf-8"))
        ops = doc["target"]["modules"][0]["ops"]
        for op in ops:
            a = int(op["addr"], 16)
            off = _elf_va_to_off(d, a)
            if op["op"] == "guard":
                want = bytes.fromhex(op["bytes"])
                self.assertEqual(d[off:off + len(want)], want, f"guard mismatch at {op['addr']} (off {off:#x})")
            elif op["op"] == "write":
                old = bytes.fromhex(op["old"])
                self.assertEqual(d[off:off + len(old)], old, f"old-byte mismatch at {op['addr']} (off {off:#x})")

        # ILCE-6700 2.00 is_pid_supported(0x4bb / 0x6b2)
        for pid in (0x4bb, 0x6b2):
            for flag, exp in ((0, 0), (1, 1)):
                mu = Uc(UC_ARCH_ARM64, UC_MODE_ARM)
                code_base, map_base, sp, ret, node, bkt = 0x2fad000, 0x138bd000, 0x70000000, 0xdead0000, 0x138be000, 0x138bf000
                mu.mem_map(code_base, 0x1000)
                mu.mem_write(code_base, d[code_base:code_base + 0x1000])
                mu.mem_map(map_base, 0x3000)
                mu.mem_map(sp - 0x1000, 0x2000)
                mu.mem_map(ret, 0x1000)
                mu.mem_write(map_base + 0x888, struct.pack("<QQ", bkt, 1))
                mu.mem_write(node, struct.pack("<QIB", 0, pid, flag))
                mu.mem_write(bkt, struct.pack("<Q", node))

                def hook(uc, addr, _sz, _data, bkt=bkt):
                    if addr == 0x2fad8b8:
                        uc.reg_write(UC_ARM64_REG_X0, bkt)
                        uc.reg_write(UC_ARM64_REG_PC, uc.reg_read(UC_ARM64_REG_X30))

                mu.hook_add(UC_HOOK_CODE, hook)
                mu.reg_write(UC_ARM64_REG_X0, pid)
                mu.reg_write(UC_ARM64_REG_X2, 0)
                mu.reg_write(UC_ARM64_REG_SP, sp)
                mu.reg_write(UC_ARM64_REG_X30, ret)
                mu.emu_start(0x2fada4c, ret, count=50)
                self.assertEqual(mu.reg_read(UC_ARM64_REG_W0), exp)


if __name__ == "__main__":
    unittest.main()
