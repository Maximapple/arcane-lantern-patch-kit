# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 Maximapple
"""Enable Tracking + Subject Recog. Off and Subject Recognition Off (Toggle) in Movie custom keys."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))
import catalib
from catalib import Elf, Refused

RECIPE = {
    "feature": "movie-recog-off",
    "version": 1,
    "build": "e8d1060e3616d647b0cccda2fc7dc21a",
}

FILES = ["appFw.so"]

COL_STRIDE = 14
MOVIE_OFFS = (6, 7, 11)
STOCK_COL = bytes([1, 1, 0, 0, 0, 1, 0, 0, 0, 0, 0, 0, 0, 0])
ITEM_SLOTS = (
    ("trk_rec_off_movie", "trk_slot", "trk_data_index"),
    ("rec_off_movie", "rec_slot", "rec_data_index"),
)


def _hex(i, key):
    val = i.get(key)
    if not isinstance(val, str) or not val.startswith("0x"):
        raise Refused("inputs.%s must be a 0x... hex string" % key)
    try:
        return int(val, 16)
    except ValueError as e:
        raise Refused("inputs.%s is not valid hex: %s" % (key, e))


def _check_inputs(i):
    want = {"design", "trk_slot", "trk_data_index", "rec_slot", "rec_data_index", "column", "columns"}
    if not isinstance(i, dict) or set(i) != want:
        raise Refused("inputs keys must be exactly %s" % ", ".join(sorted(want)))
    if not isinstance(i["design"], str) or not i["design"]:
        raise Refused("inputs.design must be a non-empty string")
    for key in ("trk_data_index", "rec_data_index", "column", "columns"):
        if not isinstance(i[key], int) or isinstance(i[key], bool):
            raise Refused("inputs.%s must be an integer" % key)
    for key in ("trk_data_index", "rec_data_index"):
        if i[key] <= 0 or i[key] >= 10000:
            raise Refused("inputs.%s (%d) out of range" % (key, i[key]))
    if not (0 <= i["column"] < i["columns"]):
        raise Refused("inputs.column (%d) out of range for %d columns" % (i["column"], i["columns"]))


def _row_len(columns):
    return 4 + COL_STRIDE * columns


def _slot_size(columns):
    return (_row_len(columns) + 3) & ~3


def _non_overlapping(spans):
    ordered = sorted(spans, key=lambda s: s[0])
    for (s0, n0, k0), (s1, n1, k1) in zip(ordered, ordered[1:]):
        if s0 + n0 > s1:
            raise Refused("%s (%#x+%d) overlaps %s (%#x)" % (k0, s0, n0, k1, s1))


def verify(i, data):
    _check_inputs(i)
    elf = Elf(data["appFw.so"])
    if not elf.first_is_flat:
        raise Refused("first PT_LOAD does not map the file header at 0")

    cols = i["columns"]
    col = i["column"]
    row_len = _row_len(cols)
    slot_sz = _slot_size(cols)
    spans = [(0, 16, "elf_header")]

    for mod_name, slot_key, didx_key in ITEM_SLOTS:
        slot = _hex(i, slot_key)
        if slot % 4 != 0:
            raise Refused("%s (%#x) is not 4-byte aligned" % (slot_key, slot))
        if slot < 16 or slot + slot_sz > elf.seg0_end:
            raise Refused("%s (%#x) is outside the first load segment" % (slot_key, slot))

        didx = elf.u32(slot)
        if didx != i[didx_key]:
            raise Refused("%s (%#x) data_index is %d, expected %d" % (slot_key, slot, didx, i[didx_key]))

        body = elf.at(slot + 4, COL_STRIDE * cols)
        if max(body) > 2:
            raise Refused("%s (%#x) contains byte > 2 outside custom-key matrix" % (slot_key, slot))

        col_off = col * COL_STRIDE
        got_col = body[col_off : col_off + COL_STRIDE]
        if got_col != STOCK_COL:
            raise Refused("%s (%#x) col %d reads %s, expected %s" % (slot_key, slot, col, got_col.hex(), STOCK_COL.hex()))

        if row_len < slot_sz and elf.at(slot + row_len, slot_sz - row_len) != b"\x00" * (slot_sz - row_len):
            raise Refused("%s (%#x) alignment tail is non-zero" % (slot_key, slot))

        spans.append((slot, slot_sz, mod_name))

    _non_overlapping(spans)


def _guard(read, va, n):
    return {
        "op": "guard",
        "space": "app",
        "file": "appFw.so",
        "addr": hex(va),
        "bytes": read("appFw.so", va, n).hex(),
    }


def _write_byte(read, va):
    old = read("appFw.so", va, 1)
    if old != b"\x00":
        raise Refused("expected stock byte 00 at %#x, got %s" % (va, old.hex()))
    return {
        "op": "write",
        "space": "app",
        "file": "appFw.so",
        "addr": hex(va),
        "old": old.hex(),
        "new": "01",
    }


def _slot_module(read, name, slot, col, cols):
    end = slot + _row_len(cols)
    col_addr = slot + 4 + col * COL_STRIDE
    ops = [
        _guard(read, 0, 16),
        _guard(read, slot, (col_addr + 6) - slot),
        _guard(read, col_addr + 8, 3),
    ]
    tail_start = col_addr + 12
    if tail_start < end:
        ops.append(_guard(read, tail_start, end - tail_start))
    for off in MOVIE_OFFS:
        ops.append(_write_byte(read, col_addr + off))
    return {"name": name, "kind": "patchset", "ops": ops}


def modules(i, read):
    _check_inputs(i)
    col = i["column"]
    cols = i["columns"]
    return [
        _slot_module(read, mod_name, _hex(i, slot_key), col, cols)
        for mod_name, slot_key, _ in ITEM_SLOTS
    ]


if __name__ == "__main__":
    raise SystemExit(catalib.recipe_main(sys.modules[__name__]))
