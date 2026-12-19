# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 Arcane Lantern <https://github.com/ArcaneLantern>

"""Structural and Unicorn-emulation tests for poweroff-curtain and maximapple.wifi-5ghz-unlock."""

import json
import os
import struct
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
FW_ROOT = os.environ.get("ALPK_FW_ROOT")


class WildcardUnlocksTest(unittest.TestCase):
    def test_poweroff_curtain_only_targets_a6700(self):
        cams = sorted(p.relative_to(ROOT / "catalogue/cameras").as_posix()
                      for p in (ROOT / "catalogue/cameras").glob("*/*/poweroff-curtain.json"))
        self.assertEqual(cams, ["ILCE-6700/2.00/poweroff-curtain.json"])
        doc = json.loads((ROOT / "catalogue/cameras/ILCE-6700/2.00/poweroff-curtain.json").read_text())
        writes = [o for m in doc["target"]["modules"] for o in m["ops"] if o["op"] == "write"]
        self.assertEqual(len(writes), 9)
        addrs = {w["addr"] for w in writes}
        self.assertIn("0x3f17334", addrs)
        self.assertIn("0x3f1773c", addrs)
        for w in writes:
            self.assertEqual(w["old"], "00")
            self.assertEqual(w["new"], "01")

    def test_wifi_5ghz_extension_covers_all_16_bodies(self):
        ext = ROOT / "extensions/maximapple.wifi-5ghz-unlock"
        manifest = json.loads((ext / "extension.json").read_text())
        self.assertEqual(manifest["format"], "alext/1")
        self.assertEqual(manifest["id"], "maximapple.wifi-5ghz-unlock")
        self.assertEqual(len(manifest["targets"]), 16)
        bcm_count = 0
        qca_count = 0
        for t in manifest["targets"]:
            self.assertEqual(t["status"], "emulated")
            tdoc = json.loads((ext / t["file"]).read_text())
            writes = [o for m in tdoc["modules"] for o in m["ops"] if o["op"] == "write"]
            self.assertEqual(len(writes), 2)
            by_file = {w["file"]: w for w in writes}
            self.assertEqual(set(by_file), {"libWlanResource.so", "libNetService.so"})
            self.assertEqual(by_file["libNetService.so"]["new"], "20008052c0035fd6")
            if by_file["libWlanResource.so"]["new"] == "63008052a33f0139":
                bcm_count += 1
            elif by_file["libWlanResource.so"]["new"] == "63008052a30f0139":
                qca_count += 1
            else:
                self.fail(f"unexpected wlan patch bytes in {t['file']}: {by_file['libWlanResource.so']['new']}")
        self.assertEqual((bcm_count, qca_count), (6, 10))

    @unittest.skipUnless(FW_ROOT and os.path.isdir(FW_ROOT), "ALPK_FW_ROOT not set")
    def test_unicorn_emulation_with_firmware(self):
        try:
            from unicorn import UC_ARCH_ARM64, UC_HOOK_CODE, UC_MODE_ARM, Uc
            from unicorn.arm64_const import (
                UC_ARM64_REG_PC,
                UC_ARM64_REG_SP,
                UC_ARM64_REG_W0,
                UC_ARM64_REG_W3,
                UC_ARM64_REG_X0,
                UC_ARM64_REG_X1,
                UC_ARM64_REG_X2,
                UC_ARM64_REG_X29,
                UC_ARM64_REG_X30,
            )
        except ImportError:
            self.skipTest("unicorn not installed")

        # 1. Power-off shutter: ILCE-6700 2.00 is_pid_supported(0x4bb / 0x6b2)
        a67_appfw = Path(FW_ROOT) / "a6700_200/0700_part_image/dev/nflasha15/lib/appFw.so"
        d = a67_appfw.read_bytes()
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

                def hook(uc, addr, _sz, _data):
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

        # 2. Wi-Fi 5GHz: all 16 bodies
        import tomllib
        ext = ROOT / "extensions/maximapple.wifi-5ghz-unlock"
        manifest = json.loads((ext / "extension.json").read_text())
        for t in manifest["targets"]:
            fw_toml = ROOT / "catalogue/cameras" / t["model"] / t["firmware"] / "firmware.toml"
            extracted = tomllib.loads(fw_toml.read_text())["extracted_as"]
            lib_dir = Path(os.path.realpath(Path(FW_ROOT) / extracted / "0700_part_image/dev/nflasha15/lib/appFw.so")).parent
            tdoc = json.loads((ext / t["file"]).read_text())
            ops = tdoc["modules"][0]["ops"]
            wb = (lib_dir / "libWlanResource.so").read_bytes()
            nb = (lib_dir / "libNetService.so").read_bytes()
            # Verify every guard byte against actual firmware binary
            for op in ops:
                if op["op"] == "guard":
                    buf = wb if op["file"] == "libWlanResource.so" else nb
                    a = int(op["addr"], 16)
                    want = bytes.fromhex(op["bytes"])
                    self.assertEqual(buf[a:a + len(want)], want, f"guard mismatch {t['model']} {op['file']} {op['addr']}")
            # Emulate patched libNetService.so isValidWifi5GHz and patched libWlanResource.so snippet
            w_op = next(o for o in ops if o["op"] == "write" and o["file"] == "libWlanResource.so")
            n_op = next(o for o in ops if o["op"] == "write" and o["file"] == "libNetService.so")
            w_off = int(w_op["addr"], 16)
            n_off = int(n_op["addr"], 16)
            self.assertEqual(wb[w_off:w_off + 8].hex(), w_op["old"])
            self.assertEqual(nb[n_off:n_off + 8].hex(), n_op["old"])
            stk = 0x4f if w_op["new"] == "63008052a33f0139" else 0x43

            # Emulate wlan patch
            wbuf = bytearray(wb)
            wbuf[w_off:w_off + 8] = bytes.fromhex(w_op["new"])
            wlen = (len(wbuf) + 0xfff) & ~0xfff
            mu = Uc(UC_ARCH_ARM64, UC_MODE_ARM)
            mu.mem_map(0x400000, wlen)
            mu.mem_write(0x400000, bytes(wbuf))
            mu.mem_map(0x7ff000, 0x2000)
            mu.reg_write(UC_ARM64_REG_X29, 0x800000)
            mu.reg_write(UC_ARM64_REG_SP, 0x800000)
            mu.mem_write(0x800000 + stk, b"\x01")
            mu.emu_start(0x400000 + w_off, 0x400000 + w_off + 12, count=10)
            self.assertEqual(mu.reg_read(UC_ARM64_REG_W3), 3)

            # Emulate nets patch
            nbuf = bytearray(nb)
            nbuf[n_off:n_off + 8] = bytes.fromhex(n_op["new"])
            nlen = (len(nbuf) + 0xfff) & ~0xfff
            mu2 = Uc(UC_ARCH_ARM64, UC_MODE_ARM)
            mu2.mem_map(0x400000, nlen)
            mu2.mem_write(0x400000, bytes(nbuf))
            mu2.mem_map(0xdead0000, 0x1000)
            mu2.reg_write(UC_ARM64_REG_X30, 0xdead0000)
            mu2.emu_start(0x400000 + n_off, 0xdead0000, count=10)
            self.assertEqual(mu2.reg_read(UC_ARM64_REG_W0), 1)

            # Verify region 03 data files exist on firmware partition
            part_root = lib_dir.parent
            if w_op["new"] == "63008052a33f0139":
                bcm_files = sorted(part_root.rglob("bcm4339_*_03.txt"))
                self.assertEqual(len(bcm_files), 3, f"expected 3 bcm4339_*_03.txt on {t['model']}")
                for p in bcm_files:
                    txt = p.read_text("ascii", "ignore")
                    self.assertIn("ccode=XR", txt)
                    self.assertIn("regrev=77", txt)
            else:
                cc_files = sorted(part_root.rglob("ccodeno.txt"))
                db_files = sorted(part_root.rglob("db.txt"))
                self.assertTrue(cc_files and db_files, f"missing ccodeno/db on {t['model']}")
                self.assertIn("3,BA", [l.strip() for l in cc_files[0].read_text("ascii", "ignore").splitlines()])
                db_txt = db_files[0].read_text("ascii", "ignore")
                self.assertIn("country BA: DFS-ETSI", db_txt)
                self.assertIn("(5170 - 5250 @ 80), (20), AUTO-BW", db_txt)


if __name__ == "__main__":
    unittest.main()
