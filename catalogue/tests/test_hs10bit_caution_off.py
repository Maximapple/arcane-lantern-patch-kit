# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 Maximapple

"""Unit tests for catalogue/features/hs10bit-caution-off/recipe.py (stdlib only).

Verifies every supported getter/constructor anchor kind and confirms that bare,
unanchored `mov wD, #<hs_id>` instructions and mismatched anchor contexts are
refused by both `verify()` and `modules()`.

    python -m unittest discover -s catalogue/tests
"""

import struct
import sys
import unittest
from pathlib import Path

TOOLS = Path(__file__).resolve().parents[1] / "tools"
sys.path.insert(0, str(TOOLS))
import catalib  # noqa: E402
from catalib import Refused  # noqa: E402

HS_ID = 0x3E1
NO_ID = 0x42B
ALT_ID = 0x292

# Common AArch64 encodings used to synthesize tiny flat ELF test images.
LDP_X19_X20_SP10 = 0xA94153F3
LDP_X29_X30_SP30 = 0xA8C37BFD
LDP_X29_X30_SP40 = 0xA8C47BFD
STP_X29_X30_PRE60 = 0xA9BA7BFD
LDR_X21_SP20 = 0xF94013F5
RET = 0xD65F03C0
NOP = 0xD503201F
MOV_X0_X20 = 0xAA1403E0
MOV_X1_X23 = 0xAA1703E1


def _movz(rd, imm):
    return 0x52800000 | (imm << 5) | rd


def _mov_w(rd, rm):
    return 0x2A0003E0 | (rm << 16) | rd


def _cmp_w_imm(rn, imm):
    return 0x7100001F | (imm << 10) | (rn << 5)


def _ccmp_w_imm(rn, imm, nzcv, cond):
    return 0x7A400800 | (imm << 16) | (cond << 12) | (rn << 5) | nzcv


def _csel_w(rd, rn, rm, cond):
    return 0x1A800000 | (rm << 16) | (cond << 12) | (rn << 5) | rd


def _b(pc, target):
    return 0x14000000 | (((target - pc) >> 2) & 0x3FFFFFF)


def _b_cond(pc, target, cond):
    return 0x54000000 | ((((target - pc) >> 2) & 0x7FFFF) << 5) | cond


def _bl(pc, target):
    return 0x94000000 | (((target - pc) >> 2) & 0x3FFFFFF)


def _cbz_x(rt, pc, target):
    return 0xB4000000 | ((((target - pc) >> 2) & 0x7FFFF) << 5) | rt


def _str_w(rt, rn, imm):
    return 0xB9000000 | ((imm // 4) << 10) | (rn << 5) | rt


def _make_flat_elf(size=0x4000):
    """Build a minimal 64-bit little-endian flat ELF with one PT_LOAD at va=0, off=0."""
    buf = bytearray(size)
    buf[0:16] = b"\x7fELF\x02\x01\x01\x03" + b"\x00" * 8
    struct.pack_into("<HHIQQQIHHHHHH", buf, 16,
                     3, 183, 1, 0, 0x40, 0, 0, 64, 56, 1, 0, 0, 0)
    struct.pack_into("<IIQQQQQQ", buf, 0x40,
                     1, 5, 0, 0, 0, size, size, 0x1000)
    return buf


def _put(buf, va, words):
    for k, w in enumerate(words):
        struct.pack_into("<I", buf, va + 4 * k, w)


class Hs10bitAnchorsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.mod = catalib.load_recipe("hs10bit-caution-off")

    def _base_image(self):
        buf = _make_flat_elf()
        # Valid branch at 0x200 -> 0x220 with mov w0, #HS_ID at 0x204.
        _put(buf, 0x200, [_b_cond(0x200, 0x220, 1), _movz(0, HS_ID)])
        # Valid option row at 0x300c with -1, ..., -1, HS_ID.
        _put(buf, 0x3000, [0xFFFFFFFF, 0x12345678, 0xFFFFFFFF, HS_ID])
        # Valid bare mov w0, #HS_ID (no anchor) at 0x1800.
        _put(buf, 0x1800, [NOP, NOP, _movz(0, HS_ID), NOP, NOP, NOP])
        # Valid constructor storing w3 at 0x2000.
        _put(buf, 0x2000, [STP_X29_X30_PRE60, _mov_w(22, 3), _str_w(22, 19, 0x108), RET])
        # Valid container constructor saving w5 at 0x2100 (stp w5, w4, [x29, #0xb8]).
        _put(buf, 0x2100, [STP_X29_X30_PRE60, 0x29000000 | (0x2E << 15) | (4 << 10) | (29 << 5) | 5, RET])
        return buf

    def _inputs(self, getters):
        return {
            "design": "hs10bit_test_v1",
            "hs_id": hex(HS_ID),
            "no_caution_id": hex(NO_ID),
            "branches": [{"at": "0x200", "target": "0x220"}],
            "getters": getters,
            "option_rows": ["0x300c"],
        }

    def _read(self, buf):
        return lambda _name, va, n: bytes(buf[va:va + n])

    def _check_accepts_both(self, buf, getters):
        inp = self._inputs(getters)
        self.mod.verify(inp, {"appFw.so": bytes(buf)})
        mods = self.mod.modules(inp, self._read(buf))
        self.assertEqual(len(mods), 1)
        ops = mods[0]["ops"]
        # Ensure modules() also accepts recorded_reader (no firmware).
        known = {}
        for op in ops:
            if op["op"] == "guard":
                known[(op["file"], op["addr"], len(op["bytes"]) // 2)] = bytes.fromhex(op["bytes"])
            elif op["op"] == "write":
                known.setdefault((op["file"], op["addr"], len(op["old"]) // 2), bytes.fromhex(op["old"]))
        mods2 = self.mod.modules(inp, lambda f, va, n: known[(f, hex(va), n)])
        self.assertEqual(mods, mods2)
        return ops

    def test_all_twelve_anchor_kinds_accepted(self):
        buf = self._base_image()
        getters = []

        # 1. epilogue_ret at 0x400
        _put(buf, 0x3F8, [_movz(0, NO_ID), _b_cond(0x3FC, 0x404, 1), _movz(0, HS_ID),
                          LDP_X19_X20_SP10, LDP_X29_X30_SP30, RET])
        getters.append({"at": "0x400", "kind": "epilogue_ret"})

        # 2. csel_no_id at 0x480
        _put(buf, 0x47C, [_cmp_w_imm(20, 4), _movz(1, HS_ID), _movz(0, NO_ID),
                          LDP_X19_X20_SP10, _csel_w(0, 1, 0, 0), LDP_X29_X30_SP30, RET])
        getters.append({"at": "0x480", "kind": "csel_no_id"})

        # 3. csel_alt_pair at 0x500
        _put(buf, 0x4FC, [_movz(1, ALT_ID), _movz(0, HS_ID), LDP_X19_X20_SP10,
                          _csel_w(0, 1, 0, 8), LDP_X29_X30_SP30, RET])
        getters.append({"at": "0x500", "kind": "csel_alt_pair"})

        # 4. csel_alt_cmp at 0x580
        _put(buf, 0x57C, [_cmp_w_imm(20, 1), _movz(1, HS_ID), _movz(0, ALT_ID),
                          _csel_w(0, 0, 1, 8), LDP_X19_X20_SP10, LDP_X29_X30_SP30, RET])
        getters.append({"at": "0x580", "kind": "csel_alt_cmp"})

        # 5. csel_alt_eq_w0 at 0x600
        _put(buf, 0x5F8, [_cmp_w_imm(20, 4), _movz(1, ALT_ID), _movz(0, HS_ID),
                          _csel_w(0, 0, 1, 0), LDP_X19_X20_SP10, LDP_X29_X30_SP30, RET])
        getters.append({"at": "0x600", "kind": "csel_alt_eq_w0"})

        # 6. csel_alt_w20 at 0x680 (with epilogue at 0x688 reused by branch_to_epilogue)
        _put(buf, 0x678, [_cmp_w_imm(20, 4), _movz(0, ALT_ID), _movz(20, HS_ID),
                          _csel_w(20, 20, 0, 0), _mov_w(0, 20), LDR_X21_SP20,
                          LDP_X19_X20_SP10, LDP_X29_X30_SP40, RET])
        getters.append({"at": "0x680", "kind": "csel_alt_w20"})

        # 7. branch_to_epilogue (w20) at 0x700 -> epilogue 0x688
        _put(buf, 0x6FC, [_b_cond(0x6FC, 0x688, 1), _movz(20, HS_ID), _b(0x704, 0x688)])
        getters.append({"at": "0x700", "kind": "branch_to_epilogue", "epilogue": "0x688"})

        # 8. csel_alt_branch_epi at 0x780 -> epilogue 0x7C0
        _put(buf, 0x77C, [_cmp_w_imm(19, 0), _movz(0, HS_ID), _movz(19, ALT_ID),
                          _csel_w(19, 19, 0, 0), _b(0x78C, 0x7C0)])
        _put(buf, 0x7C0, [MOV_X0_X20, _bl(0x7C4, 0x2000), LDR_X21_SP20,
                          _mov_w(0, 19), LDP_X19_X20_SP10, LDP_X29_X30_SP40, RET])
        getters.append({"at": "0x780", "kind": "csel_alt_branch_epi", "epilogue": "0x7c0"})

        # 9. csel_alt_ccmp at 0x800
        _put(buf, 0x7FC, [_cmp_w_imm(0, 0), _movz(0, HS_ID), _ccmp_w_imm(19, 0, 4, 1),
                          _movz(19, ALT_ID), _csel_w(19, 19, 0, 0), MOV_X0_X20,
                          _bl(0x814, 0x2000), _mov_w(0, 19),
                          LDP_X19_X20_SP10, LDP_X29_X30_SP30, RET])
        getters.append({"at": "0x800", "kind": "csel_alt_ccmp"})

        # 10. ctor_bl_w3 at 0x900 -> 0x2000
        _put(buf, 0x900, [_movz(3, HS_ID), _bl(0x904, 0x2000)])
        getters.append({"at": "0x900", "kind": "ctor_bl_w3", "bl_at": "0x904", "target": "0x2000"})

        # 11. ctor_bl_w3_gap1 at 0x940 -> 0x2000 (safe non-w3 mov x1, x23 gap)
        _put(buf, 0x940, [_movz(3, HS_ID), MOV_X1_X23, _bl(0x948, 0x2000)])
        getters.append({"at": "0x940", "kind": "ctor_bl_w3_gap1", "bl_at": "0x948", "target": "0x2000"})

        # 12. ctor_bl_w5 at 0x980 -> 0x2100
        _put(buf, 0x97C, [_cbz_x(0, 0x97C, 0x988), _movz(5, HS_ID), _bl(0x984, 0x2100)])
        getters.append({"at": "0x980", "kind": "ctor_bl_w5", "bl_at": "0x984", "target": "0x2100"})

        ops = self._check_accepts_both(buf, getters)
        # Constructor target prologues are deduplicated (0x2000 guarded once, 0x2100 once).
        tgt_guards = [o for o in ops if o["op"] == "guard" and o["addr"] in ("0x2000", "0x2100")]
        self.assertEqual(sorted(o["addr"] for o in tgt_guards), ["0x2000", "0x2100"])

    def test_bare_hex_string_getter_refused(self):
        buf = self._base_image()
        with self.assertRaises(Refused):
            self.mod.verify(self._inputs(["0x1800"]), {"appFw.so": bytes(buf)})
        with self.assertRaises(Refused):
            self.mod.modules(self._inputs(["0x1800"]), self._read(buf))

    def test_unanchored_mov_refused_for_every_kind(self):
        buf = self._base_image()
        for kind in self.mod.GETTER_KINDS:
            entry = {"at": "0x1800", "kind": kind}
            if kind in self.mod.CTOR_KINDS:
                entry["bl_at"] = "0x1808" if kind == "ctor_bl_w3_gap1" else "0x1804"
                entry["target"] = "0x2000"
            elif kind in self.mod.EPILOGUE_REF_KINDS:
                entry["epilogue"] = "0x1900"
            with self.subTest(kind=kind):
                with self.assertRaises(Refused):
                    self.mod.verify(self._inputs([entry]), {"appFw.so": bytes(buf)})
                with self.assertRaises(Refused):
                    self.mod.modules(self._inputs([entry]), self._read(buf))

    def test_ctor_bl_target_not_storing_w3_refused(self):
        buf = self._base_image()
        # Fake function with valid prologue that never stores w3.
        _put(buf, 0x2200, [STP_X29_X30_PRE60, NOP, LDP_X29_X30_SP30, RET])
        _put(buf, 0xA00, [_movz(3, HS_ID), _bl(0xA04, 0x2200)])
        entry = {"at": "0xa00", "kind": "ctor_bl_w3", "bl_at": "0xa04", "target": "0x2200"}
        with self.assertRaises(Refused):
            self.mod.verify(self._inputs([entry]), {"appFw.so": bytes(buf)})

    def test_ctor_bl_gap_clobbering_w3_refused(self):
        buf = self._base_image()
        # Gap instruction writes w3 (mov w3, #1) before bl.
        _put(buf, 0xA40, [_movz(3, HS_ID), _movz(3, 1), _bl(0xA48, 0x2000)])
        entry = {"at": "0xa40", "kind": "ctor_bl_w3_gap1", "bl_at": "0xa48", "target": "0x2000"}
        with self.assertRaises(Refused):
            self.mod.verify(self._inputs([entry]), {"appFw.so": bytes(buf)})
        with self.assertRaises(Refused):
            self.mod.modules(self._inputs([entry]), self._read(buf))

    def test_ctor_bl_w5_target_not_saving_w5_refused(self):
        buf = self._base_image()
        _put(buf, 0x2300, [STP_X29_X30_PRE60, NOP, LDP_X29_X30_SP30, RET])
        _put(buf, 0xA7C, [_cbz_x(0, 0xA7C, 0xA88), _movz(5, HS_ID), _bl(0xA84, 0x2300)])
        entry = {"at": "0xa80", "kind": "ctor_bl_w5", "bl_at": "0xa84", "target": "0x2300"}
        with self.assertRaises(Refused):
            self.mod.verify(self._inputs([entry]), {"appFw.so": bytes(buf)})

    def test_epilogue_ret_wrong_no_id_refused(self):
        buf = self._base_image()
        _put(buf, 0xB00, [_movz(0, ALT_ID), _b_cond(0xB04, 0xB0C, 1), _movz(0, HS_ID),
                          LDP_X19_X20_SP10, LDP_X29_X30_SP30, RET])
        entry = {"at": "0xb08", "kind": "epilogue_ret"}
        with self.assertRaises(Refused):
            self.mod.verify(self._inputs([entry]), {"appFw.so": bytes(buf)})
        with self.assertRaises(Refused):
            self.mod.modules(self._inputs([entry]), self._read(buf))


if __name__ == "__main__":
    unittest.main()
