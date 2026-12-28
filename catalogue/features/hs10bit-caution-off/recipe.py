# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 Maximapple
"""Suppress the XAVC HS 4:2:2 10-bit playback-environment caution popup.

Every patch site is structurally anchored so unanchored `mov wD, #<hs_id>`
instructions are refused by both `verify()` (with firmware) and `modules()`
(with or without firmware, via the recorded guard bytes).

Based on community `suppress_popups` / `hs10bit` research from
Erlla/sony-a7m4-custom-firmware (https://github.com/Erlla/sony-a7m4-custom-firmware,
GPL-3.0, methods/13-suppress-ntsc-pal-popup/).
"""

import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))
import catalib
from catalib import Elf, Refused

RECIPE = {
    "feature": "hs10bit-caution-off",
    "version": 1,
    # Placeholder build ID; maintainers replace this when merging (CONTRIBUTING.md rule 3).
    "build": "9e42b701d83c485ba1f37709226b5c10",
}

FILES = ["appFw.so"]

GETTER_KINDS = (
    "epilogue_ret",
    "csel_no_id",
    "csel_alt_pair",
    "csel_alt_cmp",
    "csel_alt_eq_w0",
    "csel_alt_w20",
    "csel_alt_branch_epi",
    "csel_alt_ccmp",
    "branch_to_epilogue",
    "ctor_bl_w3",
    "ctor_bl_w3_gap1",
    "ctor_bl_w5",
)

# Relative (offset_from_at, byte_length) anchor guards adjacent to each getter/ctor mov site.
ANCHOR_SPANS = {
    "epilogue_ret": ((-8, 8), (4, 12)),
    "csel_no_id": ((-4, 4), (4, 20)),
    "csel_alt_pair": ((-4, 4), (4, 16)),
    "csel_alt_cmp": ((-4, 4), (4, 20)),
    "csel_alt_eq_w0": ((-8, 8), (4, 16)),
    "csel_alt_w20": ((-8, 8), (4, 24)),
    "csel_alt_branch_epi": ((-4, 4), (4, 12)),
    "csel_alt_ccmp": ((-4, 4), (4, 36)),
    "branch_to_epilogue": ((-4, 4), (4, 4)),
    "ctor_bl_w3": ((4, 4),),
    "ctor_bl_w3_gap1": ((4, 8),),
    "ctor_bl_w5": ((-4, 4), (4, 4)),
}

CTOR_KINDS = ("ctor_bl_w3", "ctor_bl_w3_gap1", "ctor_bl_w5")
EPILOGUE_REF_KINDS = ("branch_to_epilogue", "csel_alt_branch_epi")


def _sext(v, bits):
    return v - (1 << bits) if v & (1 << (bits - 1)) else v


def _hex_val(val, label):
    if not isinstance(val, str) or not val.startswith("0x"):
        raise Refused("%s must be a 0x... hex string" % label)
    try:
        v = int(val, 16)
    except ValueError as e:
        raise Refused("%s is not valid hex: %s" % (label, e))
    if v < 0:
        raise Refused("%s must be non-negative" % label)
    return v


def _hex_list(i, key):
    items = i.get(key)
    if not isinstance(items, list) or not items:
        raise Refused("inputs.%s must be a non-empty list" % key)
    return [_hex_val(x, "%s[%d]" % (key, idx)) for idx, x in enumerate(items)]


def _non_overlapping(spans):
    ordered = sorted(spans, key=lambda s: s[0])
    for (s0, n0, k0), (s1, n1, k1) in zip(ordered, ordered[1:]):
        if s0 + n0 > s1:
            raise Refused("%s (%#x+%d) overlaps %s (%#x)" % (k0, s0, n0, k1, s1))


def _u32_bytes(b, off=0):
    return struct.unpack_from("<I", b, off)[0]


def _branch_target(word, pc):
    if (word & 0xFF000000) == 0x37000000:  # tbnz
        return pc + (_sext((word >> 5) & 0x3FFF, 14) << 2)
    if (word & 0xFF00001F) == 0x54000001:  # b.ne
        return pc + (_sext((word >> 5) & 0x7FFFF, 19) << 2)
    return None


def _encode_b(pc, target):
    delta = (target - pc) >> 2
    if (target - pc) & 3 or not (-(1 << 25) <= delta < (1 << 25)):
        raise Refused("branch %#x -> %#x out of A64 B range" % (pc, target))
    return struct.pack("<I", 0x14000000 | (delta & 0x3FFFFFF))


# ---------------------------------------------------------------- A64 matchers

def _movz_w(word, imm=None):
    """(rd, imm16) for MOVZ wD, #imm16 (no shift), excluding wzr; or None."""
    if (word & 0xFFE00000) != 0x52800000 or (word & 0x1F) == 31:
        return None
    val = (word >> 5) & 0xFFFF
    if imm is not None and val != imm:
        return None
    return (word & 0x1F, val)


def _alt_movz_w(word, reg, hs_id, no_id):
    m = _movz_w(word)
    return m is not None and m[0] == reg and 0 < m[1] and m[1] not in (hs_id, no_id)


def _csel_w(word):
    """(rd, rn, rm, cond) for CSEL wD, wN, wM, cond; or None."""
    if (word & 0xFFE00C00) == 0x1A800000:
        return (word & 0x1F, (word >> 5) & 0x1F, (word >> 16) & 0x1F, (word >> 12) & 0xF)
    return None


def _b_uncond(word, pc):
    if (word & 0xFC000000) == 0x14000000:
        return pc + (_sext(word & 0x3FFFFFF, 26) << 2)
    return None


def _b_cond(word, pc):
    if (word & 0xFF000010) == 0x54000000:
        return (word & 0xF, pc + (_sext((word >> 5) & 0x7FFFF, 19) << 2))
    return None


def _cbz_x(word, pc):
    if (word & 0xFF000000) == 0xB4000000:
        return (word & 0x1F, pc + (_sext((word >> 5) & 0x7FFFF, 19) << 2))
    return None


def _is_ldp_x19_x20(word):
    return word == 0xA94153F3  # ldp x19, x20, [sp, #0x10]


def _is_ldp_x29_x30_post(word):
    return (word & 0xFFC07FFF) == 0xA8C07BFD  # ldp x29, x30, [sp], #imm


def _is_stp_fp_lr_pre(word):
    return (word & 0xFFC07FFF) == 0xA9807BFD  # stp x29, x30, [sp, #-imm]!


def _is_ret(word):
    return word == 0xD65F03C0


def _is_cmp_w_imm(word):
    return (word & 0xFFC0001F) == 0x7100001F


def _is_ccmp_w_imm(word):
    return (word & 0xFFE00C10) == 0x7A400800


def _is_mov_w0_w(word, rd):
    return word == (0x2A0003E0 | (rd << 16))


def _is_ldr_x21_sp20(word):
    return word == 0xF94013F5  # ldr x21, [sp, #0x20]


def _is_mov_x0_x20(word):
    return word == 0xAA1403E0  # mov x0, x20


def _is_gap_safe_for_w3(word):
    """Conservative check for the single setup instruction between mov w3, #hs_id and bl <ctor>."""
    if (word & 0x7F800000) == 0x11000000:  # add imm (32/64)
        return (word & 0x1F) != 3
    if (word & 0x7FE00000) == 0x0B000000:  # add shifted reg (32/64)
        return (word & 0x1F) != 3
    if (word & 0x7F800000) == 0x52800000:  # movz (32/64)
        return (word & 0x1F) != 3
    if (word & 0x7F20FC00) == 0x2A000000:  # orr/mov reg (32/64)
        return (word & 0x1F) != 3
    return False


def _is_epi_w0_words(words):
    return len(words) == 3 and _is_ldp_x19_x20(words[0]) and _is_ldp_x29_x30_post(words[1]) and _is_ret(words[2])


def _is_epi_w20_words(words):
    return (len(words) == 5
            and _is_mov_w0_w(words[0], 20)
            and _is_ldr_x21_sp20(words[1])
            and _is_ldp_x19_x20(words[2])
            and _is_ldp_x29_x30_post(words[3])
            and _is_ret(words[4]))


def _parse_getter(entry, idx):
    if not isinstance(entry, dict):
        raise Refused("getters[%d] must be an object with 'at' and 'kind'" % idx)
    kind = entry.get("kind")
    if kind not in GETTER_KINDS:
        raise Refused("getters[%d].kind (%r) must be one of %s" % (idx, kind, ", ".join(GETTER_KINDS)))
    at = _hex_val(entry.get("at"), "getters[%d].at" % idx)
    if at & 3:
        raise Refused("getters[%d].at (%#x) is not 4-byte aligned" % (idx, at))
    out = {"at": at, "kind": kind}
    if kind in CTOR_KINDS:
        bl_at = _hex_val(entry.get("bl_at"), "getters[%d].bl_at" % idx)
        target = _hex_val(entry.get("target"), "getters[%d].target" % idx)
        want_bl_at = at + (8 if kind == "ctor_bl_w3_gap1" else 4)
        if bl_at != want_bl_at:
            raise Refused("getters[%d].bl_at (%#x) must be %#x for %s" % (idx, bl_at, want_bl_at, kind))
        if target & 3:
            raise Refused("getters[%d].target (%#x) is not 4-byte aligned" % (idx, target))
        if set(entry) != {"at", "kind", "bl_at", "target"}:
            raise Refused("getters[%d]: keys for %s must be at, kind, bl_at, target" % (idx, kind))
        out["bl_at"] = bl_at
        out["target"] = target
    elif kind in EPILOGUE_REF_KINDS:
        epi = _hex_val(entry.get("epilogue"), "getters[%d].epilogue" % idx)
        if epi & 3:
            raise Refused("getters[%d].epilogue (%#x) is not 4-byte aligned" % (idx, epi))
        if set(entry) != {"at", "kind", "epilogue"}:
            raise Refused("getters[%d]: keys for %s must be at, kind, epilogue" % (idx, kind))
        out["epilogue"] = epi
    else:
        if set(entry) != {"at", "kind"}:
            raise Refused("getters[%d]: keys for %s must be at, kind" % (idx, kind))
    return out


def _check_anchor_bytes(g, mov_word, anchor_blobs, hs_id, no_id, idx):
    """Validate the mov instruction and its adjacent anchor guard blobs against g['kind']."""
    at = g["at"]
    kind = g["kind"]
    m = _movz_w(mov_word, hs_id)
    if not m:
        raise Refused("getters[%d] (%#x): expected mov wD, #%#x, got %#x" % (idx, at, hs_id, mov_word))
    rd = m[0]
    words = [[_u32_bytes(blob, o) for o in range(0, len(blob), 4)] for blob in anchor_blobs]

    def fail(msg):
        raise Refused("getters[%d] (%#x, %s): %s" % (idx, at, kind, msg))

    if kind == "epilogue_ret":
        pre, post = words
        if rd != 0:
            fail("expected w0, got w%d" % rd)
        if _movz_w(pre[0], no_id) != (0, no_id) or _b_cond(pre[1], at - 4) != (1, at + 4):
            fail("prefix is not mov w0, #%#x; b.ne %#x" % (no_id, at + 4))
        if not _is_epi_w0_words(post):
            fail("suffix is not ldp x19,x20; ldp x29,x30; ret")

    elif kind == "csel_no_id":
        pre, post = words
        if rd != 1:
            fail("expected w1, got w%d" % rd)
        if not _is_cmp_w_imm(pre[0]):
            fail("prefix is not cmp wN, #imm")
        if (_movz_w(post[0], no_id) != (0, no_id)
                or not _is_ldp_x19_x20(post[1])
                or _csel_w(post[2]) != (0, 1, 0, 0)
                or not _is_ldp_x29_x30_post(post[3])
                or not _is_ret(post[4])):
            fail("suffix is not mov w0, #%#x; ldp; csel w0, w1, w0, eq; ldp; ret" % no_id)

    elif kind == "csel_alt_pair":
        pre, post = words
        if rd != 0:
            fail("expected w0, got w%d" % rd)
        if not _alt_movz_w(pre[0], 1, hs_id, no_id):
            fail("prefix is not mov w1, #<alt_id>")
        cs = _csel_w(post[1])
        if (not _is_ldp_x19_x20(post[0])
                or cs is None or cs[:3] != (0, 1, 0) or cs[3] not in (0, 8)
                or not _is_ldp_x29_x30_post(post[2])
                or not _is_ret(post[3])):
            fail("suffix is not ldp; csel w0, w1, w0, eq|hi; ldp; ret")

    elif kind == "csel_alt_cmp":
        pre, post = words
        if rd != 1:
            fail("expected w1, got w%d" % rd)
        if not _is_cmp_w_imm(pre[0]):
            fail("prefix is not cmp wN, #imm")
        if (not _alt_movz_w(post[0], 0, hs_id, no_id)
                or _csel_w(post[1]) != (0, 0, 1, 8)
                or not _is_epi_w0_words(post[2:])):
            fail("suffix is not mov w0, #<alt_id>; csel w0, w0, w1, hi; ldp; ldp; ret")

    elif kind == "csel_alt_eq_w0":
        pre, post = words
        if rd != 0:
            fail("expected w0, got w%d" % rd)
        if not _is_cmp_w_imm(pre[0]) or not _alt_movz_w(pre[1], 1, hs_id, no_id):
            fail("prefix is not cmp wN, #imm; mov w1, #<alt_id>")
        if _csel_w(post[0]) != (0, 0, 1, 0) or not _is_epi_w0_words(post[1:]):
            fail("suffix is not csel w0, w0, w1, eq; ldp; ldp; ret")

    elif kind == "csel_alt_w20":
        pre, post = words
        if rd != 20:
            fail("expected w20, got w%d" % rd)
        if not _is_cmp_w_imm(pre[0]) or not _alt_movz_w(pre[1], 0, hs_id, no_id):
            fail("prefix is not cmp wN, #imm; mov w0, #<alt_id>")
        if _csel_w(post[0]) != (20, 20, 0, 0) or not _is_epi_w20_words(post[1:]):
            fail("suffix is not csel w20, w20, w0, eq; mov w0, w20; ldr x21; ldp; ldp; ret")

    elif kind == "csel_alt_branch_epi":
        pre, post = words
        if rd != 0:
            fail("expected w0, got w%d" % rd)
        if not _is_cmp_w_imm(pre[0]):
            fail("prefix is not cmp wN, #imm")
        if (not _alt_movz_w(post[0], 19, hs_id, no_id)
                or _csel_w(post[1]) != (19, 19, 0, 0)
                or _b_uncond(post[2], at + 12) != g["epilogue"]):
            fail("suffix is not mov w19, #<alt_id>; csel w19, w19, w0, eq; b %#x" % g["epilogue"])

    elif kind == "csel_alt_ccmp":
        pre, post = words
        if rd != 0:
            fail("expected w0, got w%d" % rd)
        if not _is_cmp_w_imm(pre[0]):
            fail("prefix is not cmp wN, #imm")
        if (not _is_ccmp_w_imm(post[0])
                or not _alt_movz_w(post[1], 19, hs_id, no_id)
                or _csel_w(post[2]) != (19, 19, 0, 0)
                or not _is_mov_x0_x20(post[3])
                or catalib.a64_bl(post[4], at + 20) is None
                or not _is_mov_w0_w(post[5], 19)
                or not _is_epi_w0_words(post[6:])):
            fail("suffix is not ccmp; mov w19, #<alt_id>; csel; mov x0, x20; bl; mov w0, w19; ldp; ldp; ret")

    elif kind == "branch_to_epilogue":
        pre, post = words
        epi = g["epilogue"]
        if _b_uncond(post[0], at + 4) != epi:
            fail("suffix is not b %#x" % epi)
        if rd == 20:
            if _b_cond(pre[0], at - 4) != (1, epi):
                fail("prefix is not b.ne %#x" % epi)
        elif rd == 0:
            if _b_uncond(pre[0], at - 4) is None:
                fail("prefix is not unconditional b")
        else:
            fail("expected w0 or w20, got w%d" % rd)

    elif kind == "ctor_bl_w3":
        if rd != 3:
            fail("expected w3, got w%d" % rd)
        if catalib.a64_bl(words[0][0], at + 4) != g["target"]:
            fail("at+4 is not bl %#x" % g["target"])

    elif kind == "ctor_bl_w3_gap1":
        if rd != 3:
            fail("expected w3, got w%d" % rd)
        if not _is_gap_safe_for_w3(words[0][0]):
            fail("gap instruction at+4 (%#x) is not a safe non-w3 setup instruction" % words[0][0])
        if catalib.a64_bl(words[0][1], at + 8) != g["target"]:
            fail("at+8 is not bl %#x" % g["target"])

    elif kind == "ctor_bl_w5":
        pre, post = words
        if rd != 5:
            fail("expected w5, got w%d" % rd)
        if _cbz_x(pre[0], at - 4) != (0, at + 8):
            fail("prefix is not cbz x0, %#x" % (at + 8))
        if catalib.a64_bl(post[0], at + 4) != g["target"]:
            fail("at+4 is not bl %#x" % g["target"])


def _check_ctor_stores_w3(elf, tgt):
    if tgt + 160 > elf.seg0_end or not _is_stp_fp_lr_pre(elf.u32(tgt)):
        return False
    reg = 3
    bases = {19}
    for k in range(1, 40):
        w = elf.u32(tgt + 4 * k)
        if (w & 0xFFFFFFE0) == (0x2A0003E0 | (reg << 16)) and (w & 0x1F) != 31:
            reg = w & 0x1F
            continue
        if (w & 0xFF800000) == 0x91000000 and ((w >> 5) & 0x1F) in bases:
            bases.add(w & 0x1F)
            continue
        if (w & 0xFFC00000) == 0xB9000000 and (w & 0x1F) == reg and ((w >> 5) & 0x1F) in bases:
            return True
    return False


def _check_container_ctor_stores_w5(elf, tgt):
    if tgt + 200 > elf.seg0_end or not _is_stp_fp_lr_pre(elf.u32(tgt)):
        return False
    for k in range(1, 48):
        w = elf.u32(tgt + 4 * k)
        if (w & 0xFFC003FF) == 0x290003A5:  # stp w5, wN, [x29, #imm]
            return True
    return False


def _check_targets_in_elf(elf, g, idx):
    kind = g["kind"]
    if kind in ("ctor_bl_w3", "ctor_bl_w3_gap1"):
        tgt = g["target"]
        if not _check_ctor_stores_w3(elf, tgt):
            raise Refused("getters[%d] (%#x, %s): target %#x is not a constructor storing w3 into [x19+...]"
                          % (idx, g["at"], kind, tgt))
    elif kind == "ctor_bl_w5":
        tgt = g["target"]
        if not _check_container_ctor_stores_w5(elf, tgt):
            raise Refused("getters[%d] (%#x, %s): target %#x is not a container constructor saving w5"
                          % (idx, g["at"], kind, tgt))
    elif kind == "branch_to_epilogue":
        epi = g["epilogue"]
        rd = elf.u32(g["at"]) & 0x1F
        if rd == 20:
            if epi + 20 > elf.seg0_end or not _is_epi_w20_words([elf.u32(epi + 4 * k) for k in range(5)]):
                raise Refused("getters[%d] (%#x): epilogue %#x is not w20 getter epilogue" % (idx, g["at"], epi))
        else:
            if epi + 12 > elf.seg0_end or not _is_epi_w0_words([elf.u32(epi + 4 * k) for k in range(3)]):
                raise Refused("getters[%d] (%#x): epilogue %#x is not w0 getter epilogue" % (idx, g["at"], epi))
    elif kind == "csel_alt_branch_epi":
        epi = g["epilogue"]
        if (epi + 28 > elf.seg0_end
                or not _is_mov_x0_x20(elf.u32(epi))
                or catalib.a64_bl(elf.u32(epi + 4), epi + 4) is None
                or not _is_ldr_x21_sp20(elf.u32(epi + 8))
                or not _is_mov_w0_w(elf.u32(epi + 12), 19)
                or not _is_epi_w0_words([elf.u32(epi + 16 + 4 * k) for k in range(3)])):
            raise Refused("getters[%d] (%#x): epilogue %#x is not w19 branch epilogue" % (idx, g["at"], epi))


def _check_ids(i):
    hs_id = _hex_val(i.get("hs_id"), "inputs.hs_id")
    no_id = _hex_val(i.get("no_caution_id"), "inputs.no_caution_id")
    if not (0 < hs_id < 0x10000 and 0 < no_id < 0x10000 and hs_id != no_id):
        raise Refused("invalid hs_id / no_caution_id: %#x / %#x" % (hs_id, no_id))
    return hs_id, no_id


def _parse_inputs(i):
    if not isinstance(i, dict):
        raise Refused("inputs must be an object")
    hs_id, no_id = _check_ids(i)
    branches = i.get("branches")
    if not isinstance(branches, list) or not branches:
        raise Refused("inputs.branches must be a non-empty list")
    parsed_branches = []
    for idx, br in enumerate(branches):
        if not isinstance(br, dict):
            raise Refused("branches[%d] must be a dict" % idx)
        at = _hex_val(br.get("at"), "branches[%d].at" % idx)
        target = _hex_val(br.get("target"), "branches[%d].target" % idx)
        if at & 3 or target & 3:
            raise Refused("branches[%d] addresses must be 4-byte aligned" % idx)
        _encode_b(at, target)
        parsed_branches.append((at, target))
    raw_getters = i.get("getters")
    if not isinstance(raw_getters, list) or not raw_getters:
        raise Refused("inputs.getters must be a non-empty list")
    parsed_getters = [_parse_getter(entry, idx) for idx, entry in enumerate(raw_getters)]
    option_rows = _hex_list(i, "option_rows")
    return hs_id, no_id, parsed_branches, parsed_getters, option_rows


def _all_spans(parsed_branches, parsed_getters, option_rows):
    spans = [(0, 16, "elf_header")]
    for idx, (at, _target) in enumerate(parsed_branches):
        spans.append((at, 4, "branch_%d" % idx))
        spans.append((at + 4, 4, "branch_post_%d" % idx))
    seen_targets = set()
    for idx, g in enumerate(parsed_getters):
        at = g["at"]
        spans.append((at, 4, "getter_%d" % idx))
        for j, (off, length) in enumerate(ANCHOR_SPANS[g["kind"]]):
            spans.append((at + off, length, "getter_%d_anchor_%d" % (idx, j)))
        if g["kind"] in CTOR_KINDS and g["target"] not in seen_targets:
            seen_targets.add(g["target"])
            spans.append((g["target"], 4, "ctor_target_%#x" % g["target"]))
    for idx, va in enumerate(option_rows):
        spans.append((va - 12, 12, "opt_guard_%d" % idx))
        spans.append((va, 4, "opt_%d" % idx))
    _non_overlapping(spans)


def verify(i, data):
    elf = Elf(data["appFw.so"])
    if not elf.first_is_flat:
        raise Refused("first PT_LOAD does not map the file header at 0")

    hs_id, no_id, branches, getters, option_rows = _parse_inputs(i)
    _all_spans(branches, getters, option_rows)

    mov_w0_hs = 0x52800000 | (hs_id << 5)

    for idx, (at, target) in enumerate(branches):
        if at + 8 > elf.seg0_end:
            raise Refused("branches[%d] (%#x) outside first load segment" % (idx, at))
        if _branch_target(elf.u32(at), at) != target:
            raise Refused("branches[%d] (%#x) is not tbnz/b.ne to %#x" % (idx, at, target))
        if elf.u32(at + 4) != mov_w0_hs:
            raise Refused("branches[%d] + 4 (%#x) is not mov w0, #%#x" % (idx, at + 4, hs_id))

    for idx, g in enumerate(getters):
        at = g["at"]
        anchor_defs = ANCHOR_SPANS[g["kind"]]
        lo = min([at] + [at + off for off, _ in anchor_defs])
        hi = max([at + 4] + [at + off + length for off, length in anchor_defs])
        if lo < 0 or hi > elf.seg0_end:
            raise Refused("getters[%d] (%#x, %s) anchor window outside first load segment" % (idx, at, g["kind"]))
        blobs = [elf.at(at + off, length) for off, length in anchor_defs]
        _check_anchor_bytes(g, elf.u32(at), blobs, hs_id, no_id, idx)
        _check_targets_in_elf(elf, g, idx)

    for idx, va in enumerate(option_rows):
        if elf.u32(va) != hs_id:
            raise Refused("option_rows[%d] (%#x) != %#x" % (idx, va, hs_id))
        if elf.u32(va - 4) != 0xFFFFFFFF or elf.u32(va - 12) != 0xFFFFFFFF:
            raise Refused("option_rows[%d] (%#x) does not match menu option-row layout" % (idx, va))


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
    hs_id, no_id, branches, getters, option_rows = _parse_inputs(i)
    _all_spans(branches, getters, option_rows)

    mov_w0_hs = 0x52800000 | (hs_id << 5)
    ops = [_guard(read, 0, 16)]

    for idx, (at, target) in enumerate(branches):
        br_old = read("appFw.so", at, 4)
        if _branch_target(_u32_bytes(br_old), at) != target:
            raise Refused("branches[%d] (%#x) is not tbnz/b.ne to %#x" % (idx, at, target))
        post_old = read("appFw.so", at + 4, 4)
        if _u32_bytes(post_old) != mov_w0_hs:
            raise Refused("branches[%d] + 4 (%#x) is not mov w0, #%#x" % (idx, at + 4, hs_id))
        ops.append(_write(read, at, _encode_b(at, target)))
        ops.append(_guard(read, at + 4, 4))

    seen_targets = set()
    for idx, g in enumerate(getters):
        at = g["at"]
        anchor_defs = ANCHOR_SPANS[g["kind"]]
        old = read("appFw.so", at, 4)
        mov_w = _u32_bytes(old)
        anchor_blobs = [read("appFw.so", at + off, length) for off, length in anchor_defs]
        _check_anchor_bytes(g, mov_w, anchor_blobs, hs_id, no_id, idx)

        new_w = struct.pack("<I", 0x52800000 | (no_id << 5) | (mov_w & 0x1F))
        for (off, length), blob in zip(anchor_defs, anchor_blobs):
            if off < 0:
                ops.append({"op": "guard", "space": "app", "file": "appFw.so",
                            "addr": hex(at + off), "bytes": blob.hex()})
        ops.append({
            "op": "write",
            "space": "app",
            "file": "appFw.so",
            "addr": hex(at),
            "old": old.hex(),
            "new": new_w.hex(),
        })
        for (off, length), blob in zip(anchor_defs, anchor_blobs):
            if off > 0:
                ops.append({"op": "guard", "space": "app", "file": "appFw.so",
                            "addr": hex(at + off), "bytes": blob.hex()})
        if g["kind"] in CTOR_KINDS and g["target"] not in seen_targets:
            tgt = g["target"]
            seen_targets.add(tgt)
            tgt_blob = read("appFw.so", tgt, 4)
            if not _is_stp_fp_lr_pre(_u32_bytes(tgt_blob)):
                raise Refused("getters[%d] (%#x, %s): target %#x prologue is not stp x29, x30, [sp, #-imm]!"
                              % (idx, at, g["kind"], tgt))
            ops.append({"op": "guard", "space": "app", "file": "appFw.so",
                        "addr": hex(tgt), "bytes": tgt_blob.hex()})

    no_u32 = struct.pack("<I", no_id)
    for va in option_rows:
        ops.append(_guard(read, va - 12, 12))
        ops.append(_write(read, va, no_u32))

    return [{"name": i["design"], "kind": "app-code", "ops": ops}]


if __name__ == "__main__":
    raise SystemExit(catalib.recipe_main(sys.modules[__name__]))
