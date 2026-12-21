# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 Maximapple

"""Unit tests for the cineei-iso-hud recipe (stdlib only, no firmware or unicorn required).

Builds a minimal flat 64-bit little-endian AArch64 ELF holding the translator_mp_iso_sensitivity::translate
hide-flag sequence, tests valid verify()/make_file() roundtrips for both model-offset layouts (0x388/0x3d0 and
0x218/0x234), and confirms that wrong instructions, altered context, and malformed inputs are refused.

    python -m unittest discover -s catalogue/tests
"""

import struct
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "tools"), str(ROOT / "features" / "cineei-iso-hud")]
import catalib as C  # noqa: E402
import catalogue as CAT  # noqa: E402
import recipe as R  # noqa: E402

SITE = 0x200
FN_START = 0x1BC
FILE_SIZE = 0x400


def make_elf(log_shooting_off=0x388, log_movie_off=0x3D0, overrides=None, first_vaddr=0):
    """Build a minimal 64-bit little-endian AArch64 ELF with one PT_LOAD segment."""
    buf = bytearray(FILE_SIZE)
    # ELF64 header
    buf[0:16] = b"\x7fELF\x02\x01\x01\x03" + b"\x00" * 8
    struct.pack_into("<HHIQQQIHHHHHH", buf, 16, 3, 183, 1, 0, 64, 0, 0, 64, 56, 1, 0, 0, 0)
    # PT_LOAD: offset=0, vaddr=first_vaddr, paddr=0, filesz=FILE_SIZE, memsz=FILE_SIZE, align=0x1000
    struct.pack_into("<IIQQQQQQ", buf, 64, 1, 5, 0, first_vaddr, 0, FILE_SIZE, FILE_SIZE, 0x1000)

    ldr_log = 0xB9400060 | ((log_shooting_off // 4) << 10)
    ldr_mov = 0xB9400060 | ((log_movie_off // 4) << 10)
    words = {
        FN_START: 0xD101C3FF,   # sub sp, sp, #0x70
        SITE - 0x38: ldr_log,   # ldr w0, [x3, #log_shooting_off]
        SITE - 0x34: 0xA90253F3,  # stp x19, x20, [sp, #0x20]
        SITE - 0x30: 0xAA0103F4,  # mov x20, x1
        SITE - 0x2C: 0x51000800,  # sub w0, w0, #2
        SITE - 0x28: 0xA9035BF5,  # stp x21, x22, [sp, #0x30]
        SITE - 0x24: 0x7100041F,  # cmp w0, #1
        SITE - 0x20: 0xA90463F7,  # stp x23, x24, [sp, #0x40]
        SITE - 0x1C: 0xA9056BF9,  # stp x25, x26, [sp, #0x50]
        SITE - 0x18: 0xAA0303F3,  # mov x19, x3
        SITE - 0x14: 0xA90673FB,  # stp x27, x28, [sp, #0x60]
        SITE - 0x10: 0x52800001,  # mov w1, #0
        SITE - 0x0C: 0x54000088,  # b.hi +0x10
        SITE - 0x08: ldr_mov,     # ldr w0, [x3, #log_movie_off]
        SITE - 0x04: 0x7100041F,  # cmp w0, #1
        SITE + 0x00: 0x1A9F17E1,  # cset w1, eq
        SITE + 0x04: 0xB9400276,  # ldr w22, [x19]
        SITE + 0x08: 0x52800017,  # mov w23, #0
        SITE + 0x0C: 0x39014281,  # strb w1, [x20, #0x50]
        SITE + 0x10: 0xB9408A61,  # ldr w1, [x19, #0x88]
    }
    if overrides:
        words.update(overrides)
    for addr, word in words.items():
        struct.pack_into("<I", buf, addr, word)
    return bytes(buf)


def make_inputs(**changes):
    i = {
        "design": "cineei_iso_hud_t",
        "design_build": None,
        "site": hex(SITE),
        "fn_start": hex(FN_START),
        "log_shooting_off": 0x388,
        "log_movie_off": 0x3D0,
        "note": "Synthetic test input.",
    }
    i.update(changes)
    return i


def make_fw():
    return {
        "version_txt": "00000_00.2026010101",
        "files": {"appFw.so": {"sha256": "a" * 64}},
    }


class TestCineEiIsoHudRecipe(unittest.TestCase):
    def test_valid_verify_and_roundtrip_default_layout(self):
        data = {"appFw.so": make_elf()}
        inputs = make_inputs()
        doc = C.make_file(R, "ZV-E1", "2.02", make_fw(), inputs, data=data)
        self.assertEqual(doc["format"], C.FORMAT)
        self.assertEqual(doc["credit"], C.CREDIT)
        self.assertEqual(doc["feature"], "cineei-iso-hud")
        ops = doc["target"]["modules"][0]["ops"]
        self.assertEqual(len(ops), 4)
        self.assertEqual([op["op"] for op in ops], ["guard", "guard", "guard", "write"])
        self.assertEqual(ops[0]["addr"], "0x0")
        self.assertEqual(ops[1]["addr"], hex(SITE - 0x38))
        self.assertEqual(len(bytes.fromhex(ops[1]["bytes"])), 0x38)
        self.assertEqual(ops[2]["addr"], hex(SITE + 4))
        self.assertEqual(len(bytes.fromhex(ops[2]["bytes"])), 0x10)
        self.assertEqual(ops[3]["addr"], hex(SITE))
        self.assertEqual(ops[3]["old"], "e1179f1a")
        self.assertEqual(ops[3]["new"], "01008052")

        # Checking without firmware via catalogue.py's recorded_reader must reproduce identical JSON.
        rebuilt = C.make_file(R, "ZV-E1", "2.02", make_fw(), inputs, data=None, read=CAT.recorded_reader(doc))
        self.assertEqual(C.dumps(rebuilt), C.dumps(doc))

    def test_valid_a6700_model_offsets(self):
        data = {"appFw.so": make_elf(log_shooting_off=0x218, log_movie_off=0x234)}
        inputs = make_inputs(log_shooting_off=0x218, log_movie_off=0x234)
        R.verify(inputs, data)

    def test_rejects_wrong_target_instruction(self):
        cases = {
            "already patched mov w1, #0": 0x52800001,
            "nop": 0xD503201F,
            "cset w1, ne": 0x1A9F07E1,
        }
        for label, word in cases.items():
            with self.subTest(label):
                data = {"appFw.so": make_elf(overrides={SITE: word})}
                with self.assertRaises(C.Refused):
                    R.verify(make_inputs(), data)

    def test_rejects_bad_context_instructions(self):
        cases = {
            "wrong sub #2": (SITE - 0x2C, 0x51000C00),
            "wrong first cmp #1": (SITE - 0x24, 0x7100081F),
            "wrong mov w1, #0": (SITE - 0x10, 0x52800021),
            "wrong b.hi offset": (SITE - 0x0C, 0x54000068),
            "wrong second cmp #1": (SITE - 0x04, 0x7100081F),
            "wrong ldr log_shooting": (SITE - 0x38, 0xB9400060 | ((0x38C // 4) << 10)),
            "wrong ldr log_movie": (SITE - 0x08, 0xB9400060 | ((0x3D4 // 4) << 10)),
            "wrong strb [x20, #0x50]": (SITE + 0x0C, 0x39014681),
            "wrong mov x20, x1": (SITE - 0x30, 0xAA0203F4),
            "wrong mov x19, x3": (SITE - 0x18, 0xAA0403F3),
        }
        for label, (addr, word) in cases.items():
            with self.subTest(label):
                data = {"appFw.so": make_elf(overrides={addr: word})}
                with self.assertRaises(C.Refused):
                    R.verify(make_inputs(), data)

    def test_rejects_invalid_inputs_and_elf(self):
        good = {"appFw.so": make_elf()}
        bad_inputs = {
            "missing key": {k: v for k, v in make_inputs().items() if k != "note"},
            "extra key": dict(make_inputs(), extra=1),
            "unaligned site": make_inputs(site=hex(SITE + 2)),
            "fn_start after ctx_before": make_inputs(fn_start=hex(SITE - 0x38)),
            "same offsets": make_inputs(log_movie_off=0x388),
            "bad design_build": make_inputs(design_build="XYZ"),
            "upper-case hex": make_inputs(site="0x200".upper()),
        }
        for label, inp in bad_inputs.items():
            with self.subTest(label):
                with self.assertRaises(C.Refused):
                    R.verify(inp, good)
        with self.assertRaises(C.Refused):
            R.verify(make_inputs(), {"appFw.so": make_elf(first_vaddr=0x1000)})


if __name__ == "__main__":
    unittest.main()
