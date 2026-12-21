# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 Maximapple

"""Cine EI live-view Base ISO readout recipe: clears hide_flag_50 in translator_mp_iso_sensitivity::translate.

On BIONZ XR bodies that omit the Big 6 / Base ISO replacement widgets (update_big6_item_iso_ei, No121_BaseISOButton,
No122_BaseISO, and No1322_BackgroundOfCineEIForMovieModeIcon), setting Log Shooting to CINE_EI_QUICK (2) or CINE_EI (3)
causes translator_mp_iso_sensitivity::translate to set param_t.hide_flag_50 = 1 whenever model + log_movie_off == 1.
view_mp_iso_sensitivity::update_visibility reads that flag and hides the standard live-view ISO slot, leaving the
bottom status bar blank.

Replacing the single 4-byte `cset w1, eq` (0x1a9f17e1) with `mov w1, #0` (0x52800001) keeps hide_flag_50 cleared so the
live Base ISO readout remains visible. `cset` modifies w1 only and touches no flags or branches. It does not synthesize
the missing Big 6 EI / E string overlay widget.

The recipe build id below is a placeholder (all zeros) until the maintainers assign one on merge.

    python catalogue/features/cineei-iso-hud/recipe.py build MODEL/FIRMWARE --firmware DIR [--inputs inputs.json]
"""

import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))
import catalib  # noqa: E402
from catalib import Elf, Refused  # noqa: E402

RECIPE = {"feature": "cineei-iso-hud", "version": 1, "build": "00000000000000000000000000000000"}
FILES = ["appFw.so"]

HEX_ADDR = re.compile(r"^0x[0-9a-f]+$")
HEX_32 = re.compile(r"^[0-9a-f]{32}$")
DESIGN_RE = re.compile(r"^[a-z0-9_]{1,23}$")

CTX_BEFORE = 0x38  # ldr w0, [x3, #log_shooting_off] .. cmp w0, #1
CTX_AFTER = 0x10   # ldr w22/w23, [x19] .. ldr w1, [x19, #imm]

STOCK_WORD = 0x1A9F17E1  # cset w1, eq
PATCH_WORD = 0x52800001  # mov  w1, #0
STOCK_HEX = "e1179f1a"
PATCH_HEX = "01008052"

# Exact instruction words verified relative to `site` (the `cset w1, eq` address).
INSN_MOV_X20_X1 = 0xAA0103F4   # site - 0x30
INSN_SUB_W0_2 = 0x51000800     # site - 0x2c: sub w0, w0, #2
INSN_CMP_W0_1 = 0x7100041F     # site - 0x24 and site - 0x04: cmp w0, #1
INSN_MOV_X19_X3 = 0xAA0303F3   # site - 0x18
INSN_MOV_W1_0 = 0x52800001     # site - 0x10: mov w1, #0
INSN_B_HI_10 = 0x54000088      # site - 0x0c: b.hi site + 0x04
INSN_STRB_W1_50 = 0x39014281   # site + 0x0c: strb w1, [x20, #0x50]

INPUTS = [
    "design",
    "design_build",
    "site",
    "fn_start",
    "log_shooting_off",
    "log_movie_off",
    "note",
]


def need(ok, msg):
    if not ok:
        raise Refused(msg)


def hx(s, what):
    need(isinstance(s, str) and HEX_ADDR.match(s), "%s must be a lower-case 0x... address" % what)
    return int(s, 16)


def ldr_w0_x3_imm(off, what):
    need(isinstance(off, int) and not isinstance(off, bool) and 0 <= off <= 0x3FFC and off % 4 == 0,
         "%s must be a 4-byte-aligned offset in 0..0x3ffc" % what)
    return 0xB9400060 | ((off // 4) << 10)


def check_inputs(i):
    need(isinstance(i, dict) and list(i) == INPUTS,
         "inputs: keys must be exactly %s, in that order" % ", ".join(INPUTS))
    need(isinstance(i["design"], str) and DESIGN_RE.match(i["design"]),
         "inputs.design: 1 to 23 of a-z 0-9 _")
    need(i["design_build"] is None or (isinstance(i["design_build"], str) and HEX_32.match(i["design_build"])),
         "inputs.design_build: 32 lower-case hex digits, or null")
    site = hx(i["site"], "inputs.site")
    fn_start = hx(i["fn_start"], "inputs.fn_start")
    need(site % 4 == 0, "inputs.site must be 4-byte aligned")
    need(fn_start % 4 == 0, "inputs.fn_start must be 4-byte aligned")
    need(fn_start < site - CTX_BEFORE and site - CTX_BEFORE - fn_start <= 0x40,
         "inputs.fn_start (%#x) must precede inputs.site - %#x (%#x) closely" % (fn_start, CTX_BEFORE, site - CTX_BEFORE))
    ldr_w0_x3_imm(i["log_shooting_off"], "inputs.log_shooting_off")
    ldr_w0_x3_imm(i["log_movie_off"], "inputs.log_movie_off")
    need(i["log_shooting_off"] != i["log_movie_off"],
         "inputs.log_shooting_off and inputs.log_movie_off must differ")
    need(isinstance(i["note"], str) and bool(i["note"]), "inputs.note must be non-empty text")


def guard_places(i):
    site = hx(i["site"], "inputs.site")
    return [
        (0, 16),
        (site - CTX_BEFORE, CTX_BEFORE),
        (site + 4, CTX_AFTER),
    ]


def verify(i, data):
    check_inputs(i)
    e = Elf(data["appFw.so"])
    need(e.first_is_flat, "appFw.so: its first loaded segment is not at file offset 0, address 0")
    site = hx(i["site"], "inputs.site")
    fn_start = hx(i["fn_start"], "inputs.fn_start")
    need(site + 4 + CTX_AFTER <= e.seg0_end, "site %#x is outside the first loaded segment" % site)
    need(fn_start >= 16, "fn_start %#x overlaps ELF header guard" % fn_start)

    want_ldr_log = ldr_w0_x3_imm(i["log_shooting_off"], "inputs.log_shooting_off")
    want_ldr_mov = ldr_w0_x3_imm(i["log_movie_off"], "inputs.log_movie_off")
    checks = [
        (-0x38, want_ldr_log, "ldr w0, [x3, #%#x] (setting_log_shooting)" % i["log_shooting_off"]),
        (-0x30, INSN_MOV_X20_X1, "mov x20, x1"),
        (-0x2C, INSN_SUB_W0_2, "sub w0, w0, #2"),
        (-0x24, INSN_CMP_W0_1, "cmp w0, #1"),
        (-0x18, INSN_MOV_X19_X3, "mov x19, x3"),
        (-0x10, INSN_MOV_W1_0, "mov w1, #0"),
        (-0x0C, INSN_B_HI_10, "b.hi +0x10"),
        (-0x08, want_ldr_mov, "ldr w0, [x3, #%#x] (is_log_movie)" % i["log_movie_off"]),
        (-0x04, INSN_CMP_W0_1, "cmp w0, #1"),
        (0x00, STOCK_WORD, "cset w1, eq"),
        (0x0C, INSN_STRB_W1_50, "strb w1, [x20, #0x50]"),
    ]
    for delta, want, desc in checks:
        got = e.u32(site + delta)
        need(got == want, "at %#x: expected %s (%#010x), got %#010x" % (site + delta, desc, want, got))

    # Ensure the guard ranges and the 4-byte write do not overlap.
    places = sorted([(site, 4)] + guard_places(i))
    need(all(a + n <= b for (a, n), (b, _) in zip(places, places[1:])), "guards and write site overlap")


def modules(i, read):
    """The card records (alext/1 target modules). read(file, address, length) gives the stock bytes."""
    check_inputs(i)
    site = hx(i["site"], "inputs.site")
    place = lambda va: {"space": "app", "file": "appFw.so", "addr": hex(va)}  # noqa: E731
    ops = [{"op": "guard", **place(va), "bytes": read("appFw.so", va, n).hex()} for va, n in guard_places(i)]
    ops.append({"op": "write", **place(site), "old": STOCK_HEX, "new": PATCH_HEX})
    return [{"name": i["design"], "kind": "patchset", "ops": ops}]


if __name__ == "__main__":
    sys.exit(catalib.recipe_main(sys.modules[__name__]))
