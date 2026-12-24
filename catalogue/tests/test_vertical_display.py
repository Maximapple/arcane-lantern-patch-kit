# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 Maximapple

"""Unit tests for the vertical-display recipe (standard library only, synthetic ELFs)."""

import importlib.util
import struct
import sys
import unittest
from pathlib import Path

sys.dont_write_bytecode = True

CATALOGUE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(CATALOGUE / "tools"))

import catalib  # noqa: E402


def _load_recipe():
    path = CATALOGUE / "features" / "vertical-display" / "recipe.py"
    spec = importlib.util.spec_from_file_location("recipe_vertical_display", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _make_elf_with_bss(text_size=0x4000, bss_vaddr=0x4000, bss_filesz=0x100, bss_memsz=0x2000):
    buf = bytearray(text_size + bss_filesz)
    buf[0:16] = bytes.fromhex("7f454c46020101030000000000000000")
    struct.pack_into("<HHIQQQIHHHHHH", buf, 16, 3, 183, 1, 0, 0x40, 0, 0, 64, 56, 2, 0, 0, 0)
    struct.pack_into("<IIQQQQQQ", buf, 0x40, 1, 5, 0, 0, 0, text_size, text_size, 0x1000)
    struct.pack_into("<IIQQQQQQ", buf, 0x40 + 56, 1, 6, text_size, bss_vaddr, bss_vaddr, bss_filesz, bss_memsz, 0x1000)
    return buf


def _enc_adrp(rd, pc, target_page):
    imm = (target_page - (pc & ~0xFFF)) >> 12
    immlo = imm & 0x3
    immhi = (imm >> 2) & 0x7FFFF
    return 0x90000000 | (immlo << 29) | (immhi << 5) | rd


def _enc_add_imm(rd, rn, imm, shift12=False):
    return 0x91000000 | ((1 if shift12 else 0) << 22) | ((imm & 0xFFF) << 10) | (rn << 5) | rd


class TestVerticalDisplayRecipe(unittest.TestCase):
    def setUp(self):
        self.mod = _load_recipe()

    def test_refuses_bad_getter_and_non_bss(self):
        buf = _make_elf_with_bss(text_size=0x4000, bss_vaddr=0x4000, bss_filesz=0x100, bss_memsz=0x2000)
        getter = 0x1000
        buf[getter : getter + 40] = self.mod.GETTER_BYTES
        # Real GETTER_BYTES resolves to 0x56232b8 (outside synthetic BSS), so verify refuses it.
        inp = {"design": "vertical_disp_test", "getter": hex(getter), "bss_addr": "0x5000"}
        with self.assertRaises(catalib.Refused):
            self.mod.verify(inp, {"appFw.so": bytes(buf)})

        bad = bytearray(buf)
        bad[getter] ^= 0xFF
        with self.assertRaises(catalib.Refused):
            self.mod.verify(inp, {"appFw.so": bytes(bad)})

    def test_valid_modules_shape_and_real_targets(self):
        mod = self.mod
        for model, fw, getter, bss in [
            ("ILCE-7CM2", "2.01", 0x286CAA0, 0x7E732B8),
            ("ILCE-7CR", "2.01", 0x286CE64, 0x7E732B8),
        ]:
            path = CATALOGUE / "cameras" / model / fw / "vertical-display.json"
            self.assertTrue(path.is_file(), str(path))
            doc = catalib.load_json(path)
            target = doc["target"]
            self.assertEqual(target.get("core_api_min", 1), 1)
            self.assertEqual(target.get("allocs", []), [])
            ops = target["modules"][0]["ops"]
            self.assertEqual(len(ops), 3)
            self.assertEqual(ops[1]["addr"], hex(getter))
            self.assertEqual(ops[2]["addr"], hex(bss))
            self.assertEqual(ops[2]["old"], "01000000")
            self.assertEqual(ops[2]["new"], "00000000")
            # Round-trip through recorded_reader matches modules()
            known = {
                (o["file"], int(o["addr"], 16), len(bytes.fromhex(o["bytes"] if o["op"] == "guard" else o["old"]))):
                    bytes.fromhex(o["bytes"] if o["op"] == "guard" else o["old"])
                for o in ops
            }
            reader = lambda name, va, n, k=known: k[(name, va, n)]
            self.assertEqual(mod.modules(doc["inputs"], reader), target["modules"])


if __name__ == "__main__":
    unittest.main()
