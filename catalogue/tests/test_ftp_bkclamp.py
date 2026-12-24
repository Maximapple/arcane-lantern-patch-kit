# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 Maximapple

"""Unit tests for the ftp-bkclamp recipe (records.py, synthetic ELF, standard library only)."""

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
    path = CATALOGUE / "features" / "ftp-bkclamp" / "recipe.py"
    spec = importlib.util.spec_from_file_location("recipe_ftp_bkclamp", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _make_elf():
    buf = bytearray(0x3000)
    buf[0:16] = bytes.fromhex("7f454c46020101030000000000000000")
    struct.pack_into("<HHIQQQIHHHHHH", buf, 16, 3, 183, 1, 0, 0x40, 0, 0, 64, 56, 1, 0, 0, 0)
    struct.pack_into("<IIQQQQQQ", buf, 0x40, 1, 5, 0, 0, 0, 0x3000, 0x3000, 0x1000)
    buf[0x1000:0x1010] = bytes.fromhex("e0fc9f040000000001010000d4000000")
    buf[0x2000:0x2004] = bytes.fromhex("a41703a9")
    return buf


class TestFtpBkclampRecipe(unittest.TestCase):
    def setUp(self):
        self.mod = _load_recipe()

    def _inputs(self):
        return {
            "design": "ftpbkclamp_test_v1",
            "design_build": None,
            "from": "synthetic",
            "core_api_min": 1,
            "allocs": [],
            "modules": [
                {
                    "name": "ftpbkclamp_test_v1",
                    "kind": "app-code",
                    "ops": [
                        {"op": "guard", "space": "app", "file": "appFw.so", "addr": "0x0", "len": 16},
                        {"op": "write", "space": "app", "file": "appFw.so", "addr": "0x1000", "new": "0f7c8052ef59a0720e781c12df010f6b"},
                        {"op": "write", "space": "app", "file": "appFw.so", "addr": "0x2000", "new": "77908717"},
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
        self.assertEqual(out[0]["ops"][1]["old"], "e0fc9f040000000001010000d4000000")
        self.assertEqual(out[0]["ops"][2]["old"], "a41703a9")
        self.assertEqual(self.mod.target_extra(inp), {"core_api_min": 1, "allocs": []})

    def test_refuses_already_patched(self):
        buf = _make_elf()
        buf[0x2000:0x2004] = bytes.fromhex("77908717")
        with self.assertRaises(catalib.Refused):
            self.mod.verify(self._inputs(), {"appFw.so": bytes(buf)})


if __name__ == "__main__":
    unittest.main()
