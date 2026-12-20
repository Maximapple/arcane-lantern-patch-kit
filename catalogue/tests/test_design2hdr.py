# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 Arcane Lantern <https://github.com/ArcaneLantern>

"""Unit tests for catalogue/features/open-gate-menu/src/design2hdr.py."""

import json
import struct
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OG_SRC = ROOT / "catalogue" / "features" / "open-gate-menu" / "src"
sys.path.insert(0, str(OG_SRC))

import design2hdr as D  # noqa: E402
import ogmenu as O  # noqa: E402


def _make_dmmcfg():
    """Minimal synthetic DmmCfg.bin: one head/region, two groups (parent 0x6fa), and terminator."""
    buf = bytearray()
    # Section A: head (0x50) + one region (0x14) + end (0x14) + end head (0x50)
    buf += struct.pack("<IIII", 0, 0, 1, 0) + bytes(0x40)
    buf += struct.pack("<IIIII", 0, 0, 0x10, 0x10000000, 0)
    buf += struct.pack("<IIIII", 0, 0, 0xFFFFFFFF, 0, 0)
    buf += struct.pack("<IIII", 0, 0, 0xFFFFFFFF, 0) + bytes(0x40)
    # Section B: group 0x01 holding parent key 0x6fa
    buf += struct.pack("<IIII", 0, 0, 0x10, 0x01) + bytes(0x40)
    p_at = len(buf)
    buf += struct.pack("<IIIII", 0, 0x14, 0x6FA, 73400320, 0x10F)
    buf += struct.pack("<IIIII", 0, 0, 0xFFFFFFFF, 0, 0)
    # Group 0x89 (steer) holding 0x57f + sibling 0x634
    buf += struct.pack("<IIII", 0, 0, 0x6FA, 0x89) + bytes(0x40)
    steer_at = len(buf)
    buf += struct.pack("<IIIII", 0, 0x07, 0x57F, 27864320, 0x10F)
    buf += struct.pack("<IIIII", 0, 0x07, 0x634, 3317760, 0x10F)
    buf += struct.pack("<IIIII", 0, 0, 0xFFFFFFFF, 0, 0)
    # Group 0x8a (grow) holding 0x57f
    buf += struct.pack("<IIII", 0, 0, 0x6FA, 0x8A) + bytes(0x40)
    grow_at = len(buf)
    buf += struct.pack("<IIIII", 0, 0x07, 0x57F, 27864320, 0x10F)
    buf += struct.pack("<IIIII", 0, 0, 0xFFFFFFFF, 0, 0)
    # End group
    buf += struct.pack("<IIII", 0, 0, 0xFFFFFFFF, 0) + bytes(0x40)
    return bytes(buf), p_at, steer_at, grow_at


def _make_elf(size=0x1000):
    buf = bytearray(size)
    buf[0:4] = b"\x7fELF"
    struct.pack_into("<Q", buf, 0x20, 0x40)
    struct.pack_into("<HH", buf, 0x36, 56, 1)
    # PT_LOAD at offset 0, vaddr 0, filesz size
    struct.pack_into("<IIQQQQQQ", buf, 0x40, 1, 5, 0, 0, 0, size, size, 0x1000)
    return bytes(buf)


class TestDesign2Hdr(unittest.TestCase):
    def test_dmm_roundtrip(self):
        cfg, _p_at, steer_at, grow_at = _make_dmmcfg()
        base = 0x1F70000
        # seq numbers: p=0, end=1, steer0=2, steer1=3, end=4, grow0=5, end=6
        design = {
            "design": "dmm_test_v1",
            "summary": {"unit_size": 33003520, "parent_key": "0x6fa"},
            "sites": [
                {
                    "ram_address": hex(base + 5 * 0x14 + 12),
                    "file_offset_of_the_same_field": hex(grow_at + 12),
                    "old": struct.pack("<I", 27864320).hex(),
                    "new": struct.pack("<I", 33003520).hex(),
                },
                {
                    "ram_address": hex(base + 2 * 0x14 + 8),
                    "file_offset_of_the_same_field": hex(steer_at + 8),
                    "old": struct.pack("<I", 0x57F).hex(),
                    "new": struct.pack("<I", 0x8FE).hex(),
                },
            ],
        }
        hdr = D.render_dmm(design, cfg)
        self.assertIn('#define DMM_DESIGN "dmm_test_v1"', hdr)
        self.assertIn("static const u32 dmm_fit[2] = { 33003520U, 1U };", hdr)
        self.assertIn("static const u32 dmm_busy_keys[] = { 0x57f, 0x634, 0x8fe };", hdr)
        with tempfile.TemporaryDirectory() as td:
            (Path(td) / "expected_dmm_dmm_test_v1.h").write_text(hdr, encoding="utf8")
            parsed = O.Tables([td]).dmm("dmm_test_v1")
            self.assertEqual(len(parsed), 2)
            self.assertEqual(parsed[0][1], struct.pack("<I", 33003520))

    def test_words_roundtrip_and_overlap_refused(self):
        cp = bytearray(0x2000)
        cp[0x100:0x108] = bytes.fromhex("000f70083e040000")
        cp[0x108:0x10C] = bytes.fromhex("000f7008")
        cp[0x10C:0x110] = bytes.fromhex("d9020000")
        design = {
            "design": "outsz_test_v1",
            "sites": [{"ram_address": "0x108108", "old": "000f7008", "new": "000f000a"}],
            "guards": [
                {"ram_address": "0x108100", "bytes": "000f70083e040000"},
                {"ram_address": "0x10810c", "bytes": "d9020000"},
            ],
        }
        hdr = D.render_words(design, cpapp=bytes(cp), cp_base=0x108000)
        with tempfile.TemporaryDirectory() as td:
            (Path(td) / "expected_words_outsz_test_v1.h").write_text(hdr, encoding="utf8")
            words, guards = O.Tables([td]).words16("outsz_test_v1")
            self.assertEqual(words, [(0x108108, bytes.fromhex("000f7008"), bytes.fromhex("000f000a"))])
            self.assertEqual(len(guards), 2)

        bad = dict(design, guards=[{"ram_address": "0x108106", "bytes": "00000000"}])
        with self.assertRaises(D.Refused):
            D.render_words(bad, cpapp=bytes(cp), cp_base=0x108000)

        mismatch = bytearray(cp)
        mismatch[0x108] ^= 0xFF
        with self.assertRaises(D.Refused):
            D.render_words(design, cpapp=bytes(mismatch), cp_base=0x108000)

    def test_sites_inline_and_sidecar(self):
        cp = bytearray(0x2000)
        cp[0x400:0x404] = bytes.fromhex("6e01aabb")
        design = {
            "design": "ogsq_test_v1",
            "mode_id": "0x8c0",
            "patches": [{"addr": "0x108400", "old": "6e01", "new": "0000"}],
            "stored_record": {
                "stock": "00000000000001010000",
                "design": "0000000000001b200000",
            },
        }
        hdr = D.render_sites(design, cpapp=bytes(cp), cp_base=0x108000)
        with tempfile.TemporaryDirectory() as td:
            (Path(td) / "expected_sites_ogsq_test_v1.h").write_text(hdr, encoding="utf8")
            sites, recs = O.Tables([td]).sites5("ogsq_test_v1", "ntsc")
            self.assertEqual(sites, [(0x108400, bytes.fromhex("6e01"), bytes.fromhex("0000"))])
            self.assertEqual(recs, {0x8C0: {6: (0x01, 0x1B), 7: (0x01, 0x20)}})

        minimal = {"design": "ogsq_test_v1", "patches": design["patches"]}
        sidecar = {"mode_id": "0x880", "rec_offs": [6, 7], "rec_stock": "0101", "rec_new": "1b20"}
        hdr2 = D.render_sites(minimal, cpapp=bytes(cp), cp_base=0x108000, record_override=sidecar)
        with tempfile.TemporaryDirectory() as td:
            (Path(td) / "expected_sites_ogsq_test_v1.h").write_text(hdr2, encoding="utf8")
            _, recs2 = O.Tables([td]).sites5("ogsq_test_v1", "pal")
            self.assertEqual(recs2, {0x880: {6: (0x01, 0x1B), 7: (0x01, 0x20)}})

    def test_mp_roundtrip_preceding_and_table_guards(self):
        av = bytearray(0x4000)
        av[0x1200:0x1204] = bytes.fromhex("000f7008")
        av[0x1208:0x1210] = bytes.fromhex("1122334455667788")
        lm = bytearray(_make_elf(0x2000))
        lm[0x400:0x404] = bytes.fromhex("70080000")
        design = {
            "design": "ogfile_test_v1",
            "patches": [
                {"binary": "av-cam.bin", "file_off": "0x1200", "old": "000f7008", "new": "001b400b"},
                {"binary": "libmpr.so", "file_off": "0x400", "old": "7008", "new": "400b"},
            ],
        }
        hdr = D.render_mp(design, bytes(av), bytes(lm))
        with tempfile.TemporaryDirectory() as td:
            (Path(td) / "expected_mp_ogfile_test_v1.h").write_text(hdr, encoding="utf8")
            mp, (first, nbytes) = O.Tables([td]).mp19("ogfile_test_v1")
            self.assertEqual((first, nbytes), (0x1000, 0x1000))
            self.assertEqual(mp[O.A_AV][-1], (0x1200, 1, bytes.fromhex("000f7008"), bytes.fromhex("001b400b")))
            self.assertEqual(mp[O.A_LM][-1], (0x400, 1, bytes.fromhex("7008"), bytes.fromhex("400b")))

        # With --av-tables and large entry count -> MP_MAX emitted
        av_many = bytearray(0x8000)
        patches = []
        for i in range(100):
            off = 0x2000 + i * 0x20
            av_many[off:off + 4] = struct.pack("<I", 0x08700F00)
            patches.append({"binary": "av-cam.bin", "file_off": hex(off), "old": "000f7008", "new": "001b400b"})
        patches.append({"binary": "libmpr.so", "file_off": "0x400", "old": "7008", "new": "400b"})
        hdr_big = D.render_mp({"design": "big_mp_v1", "patches": patches}, bytes(av_many), bytes(lm))
        self.assertIn("#define MP_MAX ", hdr_big)

    def test_cli_end_to_end(self):
        cfg, _p_at, steer_at, grow_at = _make_dmmcfg()
        base = 0x1F70000
        with tempfile.TemporaryDirectory() as td:
            td = Path(td)
            cfg_p = td / "DmmCfg.bin"
            cfg_p.write_bytes(cfg)
            des_p = td / "dmm_cli_v1.json"
            des_p.write_text(json.dumps({
                "design": "dmm_cli_v1",
                "summary": {"unit_size": 33003520, "parent_key": "0x6fa"},
                "sites": [
                    {
                        "ram_address": hex(base + 5 * 0x14 + 12),
                        "file_offset_of_the_same_field": hex(grow_at + 12),
                        "old": struct.pack("<I", 27864320).hex(),
                        "new": struct.pack("<I", 33003520).hex(),
                    },
                    {
                        "ram_address": hex(base + 2 * 0x14 + 8),
                        "file_offset_of_the_same_field": hex(steer_at + 8),
                        "old": struct.pack("<I", 0x57F).hex(),
                        "new": struct.pack("<I", 0x8FE).hex(),
                    },
                ],
            }), encoding="utf8")
            out_p = td / "expected_dmm_dmm_cli_v1.h"
            rc = D.main(["dmm", str(des_p), "--dmmcfg", str(cfg_p), "--out", str(out_p)])
            self.assertEqual(rc, 0)
            self.assertTrue(out_p.is_file())


if __name__ == "__main__":
    unittest.main()
