# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 Maximapple
"""Enable Bright Monitoring in Movie custom-key slots (+6, +7, +11) in appFw.so."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))
import catalib
from catalib import Elf, Refused

RECIPE = {
    "feature": "bright-monitoring-movie",
    "version": 1,
    "build": "1d7860b7f8c74b7b9d1f320fae202988",
}

FILES = ["appFw.so"]

COL_STRIDE = 14
MOVIE_OFFS = (6, 7, 11)
STOCK_COL = bytes([1, 1, 0, 0, 0, 1, 0, 0, 0, 0, 0, 0, 0, 0])


def _hex(i, key):
    val = i.get(key)
    if not isinstance(val, str) or not val.startswith("0x"):
        raise Refused("inputs.%s must be a 0x... hex string" % key)
    try:
        return int(val, 16)
    except ValueError as e:
        raise Refused("inputs.%s is not valid hex: %s" % (key, e))


def _check_inputs(i):
    want = {"design", "slot", "data_index", "column", "columns"}
    if not isinstance(i, dict) or set(i) != want:
        raise Refused("inputs keys must be exactly %s" % ", ".join(sorted(want)))
    if not isinstance(i["design"], str) or not i["design"]:
        raise Refused("inputs.design must be a non-empty string")
    for key in ("data_index", "column", "columns"):
        if not isinstance(i[key], int) or isinstance(i[key], bool):
            raise Refused("inputs.%s must be an integer" % key)
    if i["data_index"] <= 0 or i["data_index"] >= 10000:
        raise Refused("inputs.data_index (%d) out of range" % i["data_index"])
    if not (0 <= i["column"] < i["columns"]):
        raise Refused("inputs.column (%d) out of range for %d columns" % (i["column"], i["columns"]))


def _row_len(columns):
    return 4 + COL_STRIDE * columns


def _slot_size(columns):
    return (_row_len(columns) + 3) & ~3


def verify(i, data):
    _check_inputs(i)
    elf = Elf(data["appFw.so"])
    if not elf.first_is_flat:
        raise Refused("first PT_LOAD does not map the file header at 0")

    slot = _hex(i, "slot")
    cols = i["columns"]
    col = i["column"]
    row_len = _row_len(cols)
    slot_sz = _slot_size(cols)

    if slot % 4 != 0:
        raise Refused("slot (%#x) is not 4-byte aligned" % slot)
    if slot < 16 or slot + slot_sz > elf.seg0_end:
        raise Refused("slot (%#x) is outside the first load segment" % slot)

    didx = elf.u32(slot)
    if didx != i["data_index"]:
        raise Refused("slot (%#x) data_index is %d, expected %d" % (slot, didx, i["data_index"]))

    body = elf.at(slot + 4, COL_STRIDE * cols)
    if max(body) > 2:
        raise Refused("slot (%#x) contains byte > 2 outside custom-key matrix" % slot)

    col_off = col * COL_STRIDE
    got_col = body[col_off : col_off + COL_STRIDE]
    if got_col != STOCK_COL:
        raise Refused("slot (%#x) col %d reads %s, expected %s" % (slot, col, got_col.hex(), STOCK_COL.hex()))

    if row_len < slot_sz and elf.at(slot + row_len, slot_sz - row_len) != b"\x00" * (slot_sz - row_len):
        raise Refused("slot (%#x) alignment tail is non-zero" % slot)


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


def modules(i, read):
    _check_inputs(i)
    slot = _hex(i, "slot")
    cols = i["columns"]
    col = i["column"]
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

    return [{"name": i["design"], "kind": "patchset", "ops": ops}]


if __name__ == "__main__":
    raise SystemExit(catalib.recipe_main(sys.modules[__name__]))
