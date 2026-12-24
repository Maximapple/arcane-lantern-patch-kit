# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 Maximapple

"""Unit tests for the hdmi-raw-unlock recipe (records.py with PT_LOAD[0] tail cave)."""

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
    path = CATALOGUE / "features" / "hdmi-raw-unlock" / "recipe.py"
    spec = importlib.util.spec_from_file_location("recipe_hdmi_raw_unlock", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _make_elf():
    # PT_LOAD[0] filesz=0x1800, mapped tail up to 0x2000; PT_LOAD[1] starts at file off 0x1900, va 0x11900.
    buf = bytearray(0x3000)
    buf[0:16] = bytes.fromhex("7f454c46020101030000000000000000")
    struct.pack_into("<HHIQQQIHHHHHH", buf, 16, 3, 183, 1, 0, 0x40, 0, 0, 64, 56, 2, 0, 0, 0)
    struct.pack_into("<IIQQQQQQ", buf, 0x40, 1, 5, 0, 0, 0, 0x1800, 0x1800, 0x1000)
    struct.pack_into("<IIQQQQQQ", buf, 0x78, 1, 6, 0x1900, 0x11900, 0x11900, 0x1000, 0x1000, 0x1000)
    buf[0x1000:0x100c] = bytes.fromhex("207c105311968d97daffff17")
    return buf


class TestHdmiRawUnlockRecipe(unittest.TestCase):
    def setUp(self):
        self.mod = _load_recipe()

    def _inputs(self, cave="0x1810"):
        return {
            "design": "hdmiraw_clamp_test_v1",
            "design_build": None,
            "from": "synthetic",
            "core_api_min": 1,
            "allocs": [],
            "modules": [
                {
                    "name": "hdmiraw_clamp_test_v1",
                    "kind": "app-code",
                    "ops": [
                        {"op": "guard", "space": "app", "file": "appFw.so", "addr": "0x0", "len": 16},
                        {"op": "guard", "space": "app", "file": "appFw.so", "addr": hex(int(cave, 16) + 0x20), "len": 16},
                        {"op": "guard", "space": "app", "file": "appFw.so", "addr": "0x1000", "len": 4},
                        {"op": "guard", "space": "app", "file": "appFw.so", "addr": "0x1008", "len": 4},
                        {"op": "write", "space": "app", "file": "appFw.so", "addr": cave, "new": "90928052f059a0723000104b1f0a0071"},
                        {"op": "write", "space": "app", "file": "appFw.so", "addr": hex(int(cave, 16) + 0x10), "new": "6800005400008052c0035fd685903317"},
                        {"op": "write", "space": "app", "file": "appFw.so", "addr": "0x1004", "new": "85055a94"},
                    ],
                }
            ],
            "note": "synthetic test",
        }

    def test_tail_cave_verify_and_roundtrip(self):
        buf = bytes(_make_elf())
        inp = self._inputs("0x1810")
        self.mod.verify(inp, {"appFw.so": buf})
        out = self.mod.modules(inp, records.reader({"appFw.so": buf}))
        self.assertEqual(out[0]["ops"][4]["old"], "00" * 16)
        self.assertEqual(out[0]["ops"][6]["old"], "11968d97")

    def test_refuses_cave_past_tail(self):
        with self.assertRaises(catalib.Refused):
            self.mod.verify(self._inputs("0x2000"), {"appFw.so": bytes(_make_elf())})


if __name__ == "__main__":
    unittest.main()
