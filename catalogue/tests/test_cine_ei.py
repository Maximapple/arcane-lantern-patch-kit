# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 Maximapple

"""Unit tests for the cine-ei recipe (records.py, synthetic ELF, standard library only)."""

import importlib.util
import struct
import sys
import unittest
from pathlib import Path

sys.dont_write_bytecode = True

CATALOGUE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(CATALOGUE / "tools"))

import catalib  # noqa: E402
import records  # noqa: E402


def _load_recipe():
    path = CATALOGUE / "features" / "cine-ei" / "recipe.py"
    spec = importlib.util.spec_from_file_location("recipe_cine_ei", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _make_elf(rel_addr=0x2100, rel_addend=0x1040):
    size = 0x4000
    buf = bytearray(size)
    buf[0:16] = bytes.fromhex("7f454c46020101030000000000000000")
    struct.pack_into("<HHIQQQIHHHHHH", buf, 16, 3, 183, 1, 0, 0x40, 0, 0, 64, 56, 3, 0, 0, 0)
    struct.pack_into("<IIQQQQQQ", buf, 0x40, 1, 5, 0, 0, 0, 0x2000, 0x2000, 0x1000)
    struct.pack_into("<IIQQQQQQ", buf, 0x78, 1, 6, 0x2000, 0x2000, 0x2000, 0x2000, 0x2000, 0x1000)
    dyn_off = 0x2500
    rela_off = 0x2400
    struct.pack_into("<IIQQQQQQ", buf, 0xB0, 2, 6, dyn_off, dyn_off, dyn_off, 0x40, 0x40, 8)
    struct.pack_into("<qQ", buf, dyn_off + 0, 7, rela_off)
    struct.pack_into("<qQ", buf, dyn_off + 16, 8, 24)
    struct.pack_into("<qQ", buf, dyn_off + 32, 9, 24)
    struct.pack_into("<qQ", buf, dyn_off + 48, 0, 0)
    struct.pack_into("<QQq", buf, rela_off, rel_addr, 0x403, rel_addend)
    buf[0x1000:0x1010] = bytes.fromhex("1f2003d5" * 4)
    buf[0x2200:0x2201] = b"\x00"
    return buf

class TestCineEiRecipe(unittest.TestCase):
    def setUp(self):
        self.mod = _load_recipe()

    def _inputs(self):
        return {
            "design": "cine_ei_test_v1",
            "design_build": None,
            "from": "synthetic",
            "core_api_min": 1,
            "allocs": [
                {"name": "init-code", "slot": "code", "bytes": 4096, "align": 4096},
                {"name": "state", "slot": "data", "bytes": 64, "align": 64},
            ],
            "modules": [
                {
                    "name": "cineei2_test_v1",
                    "kind": "app-code",
                    "ops": [
                        {"op": "guard", "space": "app", "file": "appFw.so", "addr": "0x0", "len": 16},
                        {"op": "write", "space": "app", "file": "appFw.so", "addr": "0x2200", "new": "01"},
                        {"op": "write", "space": "app", "alloc": "init-code", "addr": "0x0", "new": "1f2003d5" * 8},
                        {"op": "ptr", "space": "app", "alloc": "init-code", "addr": "0x8", "old": {"off": "0x0"}, "new": {"alloc": "state", "off": "0x0"}},
                        {"op": "ptr", "space": "app", "file": "appFw.so", "addr": "0x2100", "old": {"file": "appFw.so", "off": "0x1040"}, "new": {"alloc": "init-code", "off": "0x20"}},
                    ],
                }
            ],
            "note": "synthetic test",
        }

    def test_verify_and_roundtrip(self):
        buf = bytes(_make_elf())
        inp = self._inputs()
        self.mod.verify(inp, {"appFw.so": buf})
        out = self.mod.modules(inp, records.reader({"appFw.so": buf}))
        self.assertEqual(out[0]["ops"][2]["old"], "00" * 32)
        self.assertEqual(out[0]["ops"][1]["old"], "00")
        self.assertEqual(out[0]["ops"][1]["new"], "01")
        self.assertEqual(self.mod.target_extra(inp)["core_api_min"], 1)

    def test_refuses_bad_reloc_and_check_false(self):
        buf = bytes(_make_elf(rel_addend=0x1080))
        inp = self._inputs()
        with self.assertRaises(catalib.Refused):
            self.mod.verify(inp, {"appFw.so": buf})

        bad = self._inputs()
        bad["modules"][0]["ops"][3]["check"] = False
        with self.assertRaises(catalib.Refused):
            self.mod.verify(bad, {"appFw.so": bytes(_make_elf())})


if __name__ == "__main__":
    unittest.main()
