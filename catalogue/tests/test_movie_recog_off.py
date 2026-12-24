# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 Maximapple

"""Unit tests for the movie-recog-off recipe (standard library only, synthetic ELFs)."""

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
    path = CATALOGUE / "features" / "movie-recog-off" / "recipe.py"
    spec = importlib.util.spec_from_file_location("recipe_movie_recog_off", path)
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


def _recorded_reader(mods):
    known = {}
    for m in mods:
        for op in m["ops"]:
            addr = int(op["addr"], 16)
            raw = bytes.fromhex(op["bytes"] if op["op"] == "guard" else op["old"])
            known[(op["file"], addr, len(raw))] = raw
    return lambda name, va, n: known[(name, va, n)]


class TestMovieRecogOffRecipe(unittest.TestCase):
    def setUp(self):
        self.mod = _load_recipe()

    def _build_fixture(self, col=0, cols=19):
        buf = _make_elf(0x4000)
        trk_slot, rec_slot = 0x1000, 0x2000
        for slot, didx in ((trk_slot, 1286), (rec_slot, 1295)):
            struct.pack_into("<I", buf, slot, didx)
            col_addr = slot + 4 + col * 14
            buf[col_addr : col_addr + 14] = self.mod.STOCK_COL
        inp = {
            "design": "movierecog_off_test_v1",
            "trk_slot": hex(trk_slot),
            "trk_data_index": 1286,
            "rec_slot": hex(rec_slot),
            "rec_data_index": 1295,
            "column": col,
            "columns": cols,
        }
        return buf, inp

    def test_first_middle_and_last_column_roundtrip_and_non_overlapping(self):
        for col, cols in ((0, 19), (13, 19), (19, 20)):
            buf, inp = self._build_fixture(col=col, cols=cols)
            self.mod.verify(inp, {"appFw.so": bytes(buf)})
            mods = self.mod.modules(inp, _elf_reader(buf))
            self.assertEqual([m["name"] for m in mods], ["trk_rec_off_movie", "rec_off_movie"])
            self.assertEqual(mods, self.mod.modules(inp, _recorded_reader(mods)))
            for m, slot in zip(mods, (0x1000, 0x2000)):
                spans = sorted(
                    (int(op["addr"], 16), len(bytes.fromhex(op["bytes"] if op["op"] == "guard" else op["new"])))
                    for op in m["ops"]
                )
                for (a, na), (b, _) in zip(spans, spans[1:]):
                    self.assertLessEqual(a + na, b)
                writes = [op for op in m["ops"] if op["op"] == "write"]
                col_addr = slot + 4 + col * 14
                self.assertEqual([w["addr"] for w in writes], [hex(col_addr + 6), hex(col_addr + 7), hex(col_addr + 11)])
                self.assertTrue(all(w["old"] == "00" and w["new"] == "01" for w in writes))

    def test_refuses_bad_didx_stock_col_overlap_and_alignment(self):
        buf, inp = self._build_fixture(col=3, cols=10)
        with self.assertRaises(catalib.Refused):
            self.mod.verify(dict(inp, rec_data_index=999), {"appFw.so": bytes(buf)})

        bad_col = bytearray(buf)
        bad_col[0x2000 + 4 + 3 * 14 + 11] = 1
        with self.assertRaises(catalib.Refused):
            self.mod.verify(inp, {"appFw.so": bytes(bad_col)})

        with self.assertRaises(catalib.Refused):
            self.mod.verify(dict(inp, rec_slot=hex(0x1020)), {"appFw.so": bytes(buf)})

        with self.assertRaises(catalib.Refused):
            self.mod.verify(dict(inp, trk_slot=hex(0x1002)), {"appFw.so": bytes(buf)})


if __name__ == "__main__":
    unittest.main()
