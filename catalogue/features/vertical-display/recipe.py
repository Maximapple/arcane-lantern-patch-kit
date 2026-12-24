# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 Maximapple
"""Volatile RAM-only toggle for PID 0x02cf1906 (Vertical Shooting Display) in appFw.so BSS.

Zero flash writes, zero /usr remounts, zero UXC symlinks. Verifies the 40-byte
getter sequence, decodes its ADRP+ADD chain to confirm it targets `bss_addr`,
and confirms `bss_addr..bss_addr+4` lies strictly in a PT_LOAD BSS range.

    python catalogue/features/vertical-display/recipe.py build MODEL/FIRMWARE --firmware DIR [--inputs inputs.json]
"""

import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))
import catalib
from catalib import Elf, Refused, a64_adrp

RECIPE = {
    "feature": "vertical-display",
    "version": 1,
    "build": "e9c47f128b063d5a21ef940c7b38a6d2",
}

FILES = ["appFw.so"]

GETTER_BYTES = bytes.fromhex(
    "20af0290006013910088409100803791c0035fd6"
    "20af0290006013910088409100a03791c0035fd6"
)
FLAG_OLD = bytes.fromhex("01000000")
FLAG_NEW = bytes.fromhex("00000000")
ARM64_RET = 0xD65F03C0


def _hex(i, key):
    val = i.get(key)
    if not isinstance(val, str) or not val.startswith("0x"):
        raise Refused("inputs.%s must be a 0x... hex string" % key)
    try:
        return int(val, 16)
    except ValueError as e:
        raise Refused("inputs.%s is not valid hex: %s" % (key, e))


def _a64_add_imm_any(word):
    if (word & 0xFF800000) == 0x91000000:
        shift = 12 if ((word >> 22) & 1) else 0
        imm = ((word >> 10) & 0xFFF) << shift
        return (word & 0x1F, (word >> 5) & 0x1F, imm)
    return None


def _in_bss(elf, va, n):
    return any(
        vaddr + filesz <= va and va + n <= vaddr + memsz
        for (_t, _f, _off, vaddr, _p, filesz, memsz, _a) in elf.loads
    )


def verify(i, data):
    elf = Elf(data["appFw.so"])
    if not elf.first_is_flat:
        raise Refused("first PT_LOAD does not map the file header at 0")

    if not isinstance(i, dict) or not isinstance(i.get("design"), str) or not i["design"]:
        raise Refused("inputs.design must be a non-empty string")

    getter = _hex(i, "getter")
    bss_addr = _hex(i, "bss_addr")

    if getter + len(GETTER_BYTES) > elf.seg0_end:
        raise Refused("getter (%#x+%d) is outside the first load segment" % (getter, len(GETTER_BYTES)))
    if elf.at(getter, len(GETTER_BYTES)) != GETTER_BYTES:
        raise Refused("getter bytes at %#x do not match expected 40-byte sequence" % getter)

    w0, w1, w2, w3, w4 = struct.unpack_from("<5I", elf.at(getter, 20))
    adrp = a64_adrp(w0, getter)
    a1 = _a64_add_imm_any(w1)
    a2 = _a64_add_imm_any(w2)
    a3 = _a64_add_imm_any(w3)
    if (
        adrp is None or adrp[0] != 0
        or a1 is None or a1[:2] != (0, 0)
        or a2 is None or a2[:2] != (0, 0)
        or a3 is None or a3[:2] != (0, 0)
        or w4 != ARM64_RET
    ):
        raise Refused("getter instructions at %#x did not decode as expected adrp/add/add/add/ret" % getter)

    resolved = adrp[1] + a1[2] + a2[2] + a3[2]
    if resolved != bss_addr:
        raise Refused("getter at %#x resolves to %#x, expected %#x" % (getter, resolved, bss_addr))

    if not _in_bss(elf, bss_addr, 4):
        raise Refused("bss_addr (%#x+4) is not inside a PT_LOAD BSS region" % bss_addr)


def modules(i, read):
    getter = _hex(i, "getter")
    bss_addr = _hex(i, "bss_addr")
    ops = [
        {
            "op": "guard",
            "space": "app",
            "file": "appFw.so",
            "addr": "0x0",
            "bytes": read("appFw.so", 0, 16).hex(),
        },
        {
            "op": "guard",
            "space": "app",
            "file": "appFw.so",
            "addr": hex(getter),
            "bytes": read("appFw.so", getter, len(GETTER_BYTES)).hex(),
        },
        {
            "op": "write",
            "space": "app",
            "file": "appFw.so",
            "addr": hex(bss_addr),
            "old": FLAG_OLD.hex(),
            "new": FLAG_NEW.hex(),
        },
    ]
    return [{"name": i["design"], "kind": "patchset", "ops": ops}]


if __name__ == "__main__":
    raise SystemExit(catalib.recipe_main(sys.modules[__name__]))
