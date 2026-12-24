# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 Maximapple

"""Unit tests for the bright-monitoring-movie recipe (standard library only, synthetic ELFs)."""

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
    path = CATALOGUE / "features" / "bright-monitoring-movie" / "recipe.py"
    spec = importlib.util.spec_from_file_location("recipe_bright_monitoring_movie", path)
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


class TestBrightMonitoringMovieRecipe(unittest.TestCase):
    def setUp(self):
        self.mod = _load_recipe()

    def _build_fixture(self, col=0, cols=19, didx=1237):
        buf = _make_elf(0x4000)
        slot = 0x1000
        struct.pack_into("<I", buf, slot, didx)
        col_addr = slot + 4 + col * 14
        buf[col_addr : col_addr + 14] = self.mod.STOCK_COL
        inp = {
            "design": "brightmon_movie_test_v1",
            "slot": hex(slot),
            "data_index": didx,
            "column": col,
            "columns": cols,
        }
        return buf, inp

    def test_first_middle_and_last_column_roundtrip_and_non_overlapping(self):
        for col, cols in ((0, 19), (13, 19), (19, 20)):
            buf, inp = self._build_fixture(col=col, cols=cols)
            self.mod.verify(inp, {"appFw.so": bytes(buf)})
            mods = self.mod.modules(inp, _elf_reader(buf))
            self.assertEqual(len(mods), 1)
            ops = mods[0]["ops"]
            self.assertEqual(mods, self.mod.modules(inp, _recorded_reader(ops)))
            spans = sorted(
                (int(op["addr"], 16), len(bytes.fromhex(op["bytes"] if op["op"] == "guard" else op["new"])))
                for op in ops
            )
            for (a, na), (b, _) in zip(spans, spans[1:]):
                self.assertLessEqual(a + na, b)
            writes = [op for op in ops if op["op"] == "write"]
            col_addr = 0x1000 + 4 + col * 14
            self.assertEqual([w["addr"] for w in writes], [hex(col_addr + 6), hex(col_addr + 7), hex(col_addr + 11)])
            self.assertTrue(all(w["old"] == "00" and w["new"] == "01" for w in writes))

    def test_refuses_bad_didx_stock_col_matrix_byte_and_alignment(self):
        buf, inp = self._build_fixture(col=5, cols=10)
        with self.assertRaises(catalib.Refused):
            self.mod.verify(dict(inp, data_index=999), {"appFw.so": bytes(buf)})

        bad_col = bytearray(buf)
        bad_col[0x1000 + 4 + 5 * 14 + 6] = 1
        with self.assertRaises(catalib.Refused):
            self.mod.verify(inp, {"appFw.so": bytes(bad_col)})

        bad_mat = bytearray(buf)
        bad_mat[0x1000 + 4] = 3
        with self.assertRaises(catalib.Refused):
            self.mod.verify(inp, {"appFw.so": bytes(bad_mat)})

        with self.assertRaises(catalib.Refused):
            self.mod.verify(dict(inp, slot=hex(0x1002)), {"appFw.so": bytes(buf)})


if __name__ == "__main__":
    unittest.main()
