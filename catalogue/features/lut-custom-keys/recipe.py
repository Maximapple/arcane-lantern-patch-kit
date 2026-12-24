# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 Maximapple
"""Unlock Display LUT Switch (Movie + Playback) and Select LUT (Movie only) in Custom Key/Dial Set.

Zero code slots and zero flash writes: flips 8 flag bytes inside appFw.so's
Custom Key table column (dcol = ncols - 1). Still-mode flags (mtype 8..13)
stay 0.

    python catalogue/features/lut-custom-keys/recipe.py build MODEL/FIRMWARE --firmware DIR [--inputs inputs.json]
"""

import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))
import catalib
from catalib import Elf, Refused

RECIPE = {
    "feature": "lut-custom-keys",
    "version": 1,
    "build": "a4f9c2e8170b5d369c4e182ab7f03d61",
}

FILES = ["appFw.so"]

COL_LEN = 14
COL_ZERO = bytes(COL_LEN)
MOVIE_14_15 = b"\x01\x01"
MOVIE_19 = b"\x01"
MOVIE_19_PB = b"\x01\x01\x01"

HEX_KEYS = ("select_id_va", "select_col_va", "switch_id_va", "switch_col_va")
INT_KEYS = ("select_id", "switch_id")


def _hex(i, key):
    val = i.get(key)
    if not isinstance(val, str) or not val.startswith("0x"):
        raise Refused("inputs.%s must be a 0x... hex string" % key)
    try:
        return int(val, 16)
    except ValueError as e:
        raise Refused("inputs.%s is not valid hex: %s" % (key, e))


def _non_overlapping(spans):
    ordered = sorted(spans, key=lambda s: s[0])
    for (s0, n0, k0), (s1, n1, k1) in zip(ordered, ordered[1:]):
        if s0 + n0 > s1:
            raise Refused("%s (%#x+%d) overlaps %s (%#x)" % (k0, s0, n0, k1, s1))


def _check_inputs(i):
    if not isinstance(i, dict):
        raise Refused("inputs must be an object")
    design = i.get("design")
    if not isinstance(design, str) or not design:
        raise Refused("inputs.design must be a non-empty string")
    vals = {}
    for k in INT_KEYS:
        v = i.get(k)
        if not isinstance(v, int) or isinstance(v, bool) or not (0 < v <= 0xFFFF):
            raise Refused("inputs.%s must be a positive 16-bit integer" % k)
        vals[k] = v
    for k in HEX_KEYS:
        vals[k] = _hex(i, k)
    return vals


def verify(i, data):
    elf = Elf(data["appFw.so"])
    if not elf.first_is_flat:
        raise Refused("first PT_LOAD does not map the file header at 0")

    v = _check_inputs(i)
    for va, size, label in [
        (v["select_id_va"], 4, "select_id_va"),
        (v["select_col_va"], COL_LEN, "select_col_va"),
        (v["switch_id_va"], 4, "switch_id_va"),
        (v["switch_col_va"], COL_LEN, "switch_col_va"),
    ]:
        if va + size > elf.seg0_end:
            raise Refused("%s (%#x+%d) is outside the first load segment" % (label, va, size))

    got_sel_id = struct.unpack("<I", elf.at(v["select_id_va"], 4))[0]
    if got_sel_id != v["select_id"]:
        raise Refused("select_id at %#x is %#x, expected %#x" % (v["select_id_va"], got_sel_id, v["select_id"]))

    got_sw_id = struct.unpack("<I", elf.at(v["switch_id_va"], 4))[0]
    if got_sw_id != v["switch_id"]:
        raise Refused("switch_id at %#x is %#x, expected %#x" % (v["switch_id_va"], got_sw_id, v["switch_id"]))

    if elf.at(v["select_col_va"], COL_LEN) != COL_ZERO:
        raise Refused("select_col at %#x is not 14 zero bytes" % v["select_col_va"])
    if elf.at(v["switch_col_va"], COL_LEN) != COL_ZERO:
        raise Refused("switch_col at %#x is not 14 zero bytes" % v["switch_col_va"])

    _non_overlapping(
        [
            (0, 16, "elf_header"),
            (v["select_id_va"], 4, "select_id_va"),
            (v["select_col_va"], COL_LEN, "select_col_va"),
            (v["switch_id_va"], 4, "switch_id_va"),
            (v["switch_col_va"], COL_LEN, "switch_col_va"),
        ]
    )


def _guard(read, va, n):
    return {
        "op": "guard",
        "space": "app",
        "file": "appFw.so",
        "addr": hex(va),
        "bytes": read("appFw.so", va, n).hex(),
    }


def _write(read, va, new_bytes):
    return {
        "op": "write",
        "space": "app",
        "file": "appFw.so",
        "addr": hex(va),
        "old": read("appFw.so", va, len(new_bytes)).hex(),
        "new": new_bytes.hex(),
    }


def modules(i, read):
    v = _check_inputs(i)
    sc = v["select_col_va"]
    wc = v["switch_col_va"]

    # Non-overlapping split guards cover every untouched byte of the 14-byte column
    # (Still mtype 8..13 at +0..+5, gap at +8..+10, Playback at +12..+13 for Select LUT),
    # while each write guards its own old bytes (0x00).
    ops = [
        _guard(read, 0, 16),
        _guard(read, v["select_id_va"], 4),
        _guard(read, sc, 6),
        _write(read, sc + 6, MOVIE_14_15),
        _guard(read, sc + 8, 3),
        _write(read, sc + 11, MOVIE_19),
        _guard(read, sc + 12, 2),
        _guard(read, v["switch_id_va"], 4),
        _guard(read, wc, 6),
        _write(read, wc + 6, MOVIE_14_15),
        _guard(read, wc + 8, 3),
        _write(read, wc + 11, MOVIE_19_PB),
    ]
    return [{"name": i["design"], "kind": "app-code", "ops": ops}]


if __name__ == "__main__":
    raise SystemExit(catalib.recipe_main(sys.modules[__name__]))
