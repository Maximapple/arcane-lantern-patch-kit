# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 Maximapple

"""Unit tests for the lut-custom-keys recipe (standard library only, synthetic ELFs)."""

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
    path = CATALOGUE / "features" / "lut-custom-keys" / "recipe.py"
    spec = importlib.util.spec_from_file_location("recipe_lut_custom_keys", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _make_elf(size=0x4000):
    buf = bytearray(size)
    buf[0:16] = bytes.fromhex("7f454c46020101030000000000000000")
    struct.pack_into("<HHIQQQIHHHHHH", buf, 16, 3, 183, 1, 0, 0x40, 0, 0, 64, 56, 1, 0, 0, 0)
    struct.pack_into("<IIQQQQQQ", buf, 0x40, 1, 5, 0, 0, 0, size, size, 0x1000)
    return buf


def _elf_reader(buf):
    elf = catalib.Elf(bytes(buf))
    return lambda name, va, n: elf.at(va, n)


def _recorded_reader(ops):
    known = {}
    for op in ops:
        addr = int(op["addr"], 16)
        raw = bytes.fromhex(op["bytes"] if op["op"] == "guard" else op["old"])
        known[(op["file"], addr, len(raw))] = raw
    return lambda name, va, n: known[(name, va, n)]


class TestLutCustomKeysRecipe(unittest.TestCase):
    def setUp(self):
        self.mod = _load_recipe()

    def _fixture(self):
        buf = _make_elf(0x4000)
        sel_id_va, sel_col_va, sel_id = 0x1000, 0x1100, 0x1F5
        sw_id_va, sw_col_va, sw_id = 0x2000, 0x2100, 0x59C
        struct.pack_into("<I", buf, sel_id_va, sel_id)
        struct.pack_into("<I", buf, sw_id_va, sw_id)
        inp = {
            "design": "lut_custom_keys_test_v1",
            "select_id": sel_id,
            "select_id_va": hex(sel_id_va),
            "select_col_va": hex(sel_col_va),
            "switch_id": sw_id,
            "switch_id_va": hex(sw_id_va),
            "switch_col_va": hex(sw_col_va),
        }
        return buf, inp

    def test_valid_verify_roundtrip_and_still_stays_zero(self):
        buf, inp = self._fixture()
        self.mod.verify(inp, {"appFw.so": bytes(buf)})
        mods = self.mod.modules(inp, _elf_reader(buf))
        self.assertEqual(len(mods), 1)
        self.assertEqual(mods[0]["kind"], "app-code")
        self.assertEqual(mods, self.mod.modules(inp, _recorded_reader(mods[0]["ops"])))

        # Still flags (+0..+5) remain untouched in guarded bytes, and total written bytes == 8.
        writes = [op for op in mods[0]["ops"] if op["op"] == "write"]
        self.assertEqual(sum(len(bytes.fromhex(op["new"])) for op in writes), 8)
        for op in writes:
            a = int(op["addr"], 16)
            self.assertFalse(0x1100 <= a < 0x1106)
            self.assertFalse(0x2100 <= a < 0x2106)

    def test_refuses_bad_id_nonzero_flag_and_overlap(self):
        buf, inp = self._fixture()

        bad_id = bytearray(buf)
        struct.pack_into("<I", bad_id, 0x1000, 0x1F6)
        with self.assertRaises(catalib.Refused):
            self.mod.verify(inp, {"appFw.so": bytes(bad_id)})

        bad_flag = bytearray(buf)
        bad_flag[0x2100] = 1
        with self.assertRaises(catalib.Refused):
            self.mod.verify(inp, {"appFw.so": bytes(bad_flag)})

        with self.assertRaises(catalib.Refused):
            self.mod.verify(dict(inp, switch_col_va=hex(0x1108)), {"appFw.so": bytes(buf)})


if __name__ == "__main__":
    unittest.main()
