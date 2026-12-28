# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 Maximapple
"""Standalone offline Unicorn ARM64 harness for `hs10bit-caution-off`.

OFFLINE-EMULATED ONLY — not yet tested on physical hardware.

For each camera firmware with `catalogue/cameras/<MODEL>/<FW>/hs10bit-caution-off.json`:
  1. Verifies `appFw.so` SHA-256 against `firmware.toml`.
  2. Verifies every `guard` and `write` op in `target.modules[0].ops` against
     the stock binary, and constructs a patched in-memory image.
  3. Executes every `branches` site (stock vs patched) under Unicorn ARM64 on
     both condition outcomes.
  4. Executes every anchored `getters` / constructor site (stock vs patched)
     under Unicorn ARM64 on both condition outcomes where applicable, verifying
     both HS-10-bit caution suppression and preservation of alternate/no-caution
     IDs.
  5. Reads every `option_rows` entry and its preceding 12-byte header from
     Unicorn memory (stock vs patched).

Usage:
    python catalogue/features/hs10bit-caution-off/src/emu_hs10bit_caution_off.py \\
        --firmware-root /path/to/extracted-firmwares

Or set `AL_FIRMWARE_ROOT` in the environment. Requires `unicorn`.
"""

import argparse
import os
import struct
import sys
from pathlib import Path

import unicorn as U
import unicorn.arm64_const as A

REPO = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(REPO / "catalogue" / "tools"))
import catalib  # noqa: E402

STACK = 0x70000000
STACK_SIZE = 0x20000
STACK_TOP = STACK + 0x10000
STOP = 0x7F000000
ALT_SENTINEL = 0x1234


def _sext(v, bits):
    return v - (1 << bits) if v & (1 << (bits - 1)) else v


def _u32(buf, va):
    return struct.unpack_from("<I", buf, va)[0]


def _decode_cmp_w_imm(word):
    """Return (rn, imm12) for CMP wN, #imm12 (no shift), or None."""
    if (word & 0xFFC0001F) == 0x7100001F:
        return (word >> 5) & 0x1F, (word >> 10) & 0xFFF
    return None


def _decode_tbnz(word, pc):
    """Return (rt, bit, target) for TBNZ wR/xR, #bit, target, or None."""
    if (word & 0x7F000000) == 0x37000000:
        b5 = (word >> 31) & 1
        b40 = (word >> 19) & 0x1F
        bit = (b5 << 5) | b40
        target = pc + (_sext((word >> 5) & 0x3FFF, 14) << 2)
        return word & 0x1F, bit, target
    return None


def _decode_b_cond(word, pc):
    if (word & 0xFF000010) == 0x54000000:
        return word & 0xF, pc + (_sext((word >> 5) & 0x7FFFF, 19) << 2)
    return None


def _decode_csel_w(word):
    if (word & 0xFFE00C00) == 0x1A800000:
        return word & 0x1F, (word >> 5) & 0x1F, (word >> 16) & 0x1F, (word >> 12) & 0xF
    return None


def _decode_movz_w(word):
    if (word & 0xFFE00000) == 0x52800000 and (word & 0x1F) != 31:
        return word & 0x1F, (word >> 5) & 0xFFFF
    return None


def _set_reg(mu, idx, val):
    if idx == 31:
        return
    mu.reg_write(getattr(A, "UC_ARM64_REG_X%d" % idx), val & 0xFFFFFFFFFFFFFFFF)


def _get_w(mu, idx):
    return mu.reg_read(getattr(A, "UC_ARM64_REG_X%d" % idx)) & 0xFFFFFFFF


class ImageEmu:
    """Thin Unicorn wrapper over one ELF-mapped appFw.so image."""

    def __init__(self, image_bytes):
        self.img = image_bytes
        self.elf = catalib.Elf(image_bytes)
        self.mu = U.Uc(U.UC_ARCH_ARM64, U.UC_MODE_ARM)
        self.mapped = set()
        self.hooks = []
        self.mu.mem_map(STACK, STACK_SIZE)
        self.mu.mem_map(STOP, 0x1000)
        self.mu.mem_write(STOP, struct.pack("<I", 0xD503201F))  # nop

    def map_range(self, start, end):
        lo = start & ~0xFFF
        hi = (end + 0xFFF) & ~0xFFF
        for page in range(lo, hi, 0x1000):
            if page not in self.mapped:
                off = self.elf.off(page)
                chunk = self.img[off:off + 0x1000]
                if len(chunk) < 0x1000:
                    chunk = chunk.ljust(0x1000, b"\x00")
                self.mu.mem_map(page, 0x1000)
                self.mu.mem_write(page, chunk)
                self.mapped.add(page)

    def clear_hooks(self):
        for h in self.hooks:
            self.mu.hook_del(h)
        self.hooks.clear()

    def reset_cpu(self, regs=None, nzcv=0):
        self.clear_hooks()
        for r in range(31):
            self.mu.reg_write(getattr(A, "UC_ARM64_REG_X%d" % r), 0)
        self.mu.reg_write(A.UC_ARM64_REG_SP, STACK_TOP)
        self.mu.reg_write(A.UC_ARM64_REG_NZCV, nzcv)
        self.mu.reg_write(A.UC_ARM64_REG_X30, STOP)
        # Seed saved fp/lr slot for `ldp x29, x30, [sp], #imm; ret` and `ldr x19, [sp, #0x10]`.
        self.mu.mem_write(STACK_TOP, struct.pack("<QQQQQ", 0, STOP, 0, 0, 0))
        if regs:
            for idx, val in regs.items():
                _set_reg(self.mu, idx, val)

    def hook_stop_at(self, addrs, cb):
        for addr in addrs:
            self.hooks.append(self.mu.hook_add(U.UC_HOOK_CODE, cb, begin=addr, end=addr))

    def read_bytes(self, va, n):
        self.map_range(va, va + n)
        return bytes(self.mu.mem_read(va, n))

    def run_until(self, start, end, regs=None, nzcv=0, max_insns=64, skip_bls=None, stop_at=None):
        self.reset_cpu(regs=regs, nzcv=nzcv)
        hit = {}

        if skip_bls:
            def _skip(uc, addr, _sz, _ud):
                uc.reg_write(A.UC_ARM64_REG_PC, uc.reg_read(A.UC_ARM64_REG_X30))
            self.hook_stop_at(skip_bls, _skip)

        if stop_at:
            def _stop(uc, addr, _sz, _ud):
                hit["addr"] = addr
                hit["w0"] = _get_w(uc, 0)
                hit["w3"] = _get_w(uc, 3)
                hit["w5"] = _get_w(uc, 5)
                hit["w20"] = _get_w(uc, 20)
                uc.emu_stop()
            self.hook_stop_at(stop_at, _stop)

        self.mu.emu_start(start, end, count=max_insns)
        pc = self.mu.reg_read(A.UC_ARM64_REG_PC)
        return {
            "pc": hit.get("addr", pc),
            "w0": hit.get("w0", _get_w(self.mu, 0)),
            "w3": hit.get("w3", _get_w(self.mu, 3)),
            "w5": hit.get("w5", _get_w(self.mu, 5)),
            "w20": hit.get("w20", _get_w(self.mu, 20)),
            "hit": "addr" in hit,
        }


def apply_ops(stock, ops):
    """Verify every guard/write op against stock and return patched bytes."""
    elf = catalib.Elf(stock)
    patched = bytearray(stock)
    for idx, op in enumerate(ops):
        va = int(op["addr"], 16)
        off = elf.off(va)
        if op["op"] == "guard":
            want = bytes.fromhex(op["bytes"])
            got = bytes(stock[off:off + len(want)])
            if got != want:
                raise AssertionError("op[%d] guard mismatch at %#x (off %#x)" % (idx, va, off))
        elif op["op"] == "write":
            old = bytes.fromhex(op["old"])
            new = bytes.fromhex(op["new"])
            got = bytes(stock[off:off + len(old)])
            if got != old:
                raise AssertionError("op[%d] write.old mismatch at %#x (off %#x)" % (idx, va, off))
            patched[off:off + len(new)] = new
        else:
            raise AssertionError("unexpected op %r at index %d" % (op["op"], idx))
    return bytes(patched)


def test_branch(s_emu, p_emu, stock, br, hs_id):
    at = int(br["at"], 16)
    target = int(br["target"], 16)
    word = _u32(stock, at)
    s_emu.map_range(at, at + 16)
    p_emu.map_range(at, at + 16)
    s_emu.map_range(target, target + 8)
    p_emu.map_range(target, target + 8)

    tb = _decode_tbnz(word, at)
    bc = _decode_b_cond(word, at)
    if tb is not None:
        rt, bit, dec_tgt = tb
        assert dec_tgt == target, "tbnz target mismatch at %#x" % at
        fall_kw = {"regs": {rt: 0}}
        take_kw = {"regs": {rt: 1 << bit}}
    elif bc is not None and bc[0] == 1:
        assert bc[1] == target, "b.ne target mismatch at %#x" % at
        fall_kw = {"nzcv": 0x40000000}  # Z=1 (equal -> fallthrough)
        take_kw = {"nzcv": 0}           # Z=0 (not equal -> branch)
    else:
        raise AssertionError("unsupported branch %#x at %#x" % (word, at))

    # Fallthrough case: stock executes `mov w0, #hs_id`; patched jumps to target.
    sf = s_emu.run_until(at, at + 8, stop_at=(target,), **fall_kw)
    assert not sf["hit"] and sf["pc"] == at + 8 and sf["w0"] == hs_id, (
        "stock branch %#x fallthrough failed: %s" % (at, sf)
    )
    pf = p_emu.run_until(at, at + 8, stop_at=(target,), **fall_kw)
    assert pf["hit"] and pf["pc"] == target and pf["w0"] != hs_id, (
        "patched branch %#x fallthrough did not skip: %s" % (at, pf)
    )

    # Taken case: both stock and patched jump to target.
    st = s_emu.run_until(at, at + 8, stop_at=(target,), **take_kw)
    assert st["hit"] and st["pc"] == target, "stock branch %#x taken failed: %s" % (at, st)
    pt = p_emu.run_until(at, at + 8, stop_at=(target,), **take_kw)
    assert pt["hit"] and pt["pc"] == target, "patched branch %#x taken failed: %s" % (at, pt)


def test_getter(s_emu, p_emu, stock, g, hs_id, no_id):
    at = int(g["at"], 16)
    kind = g["kind"]
    s_emu.map_range(at - 16, at + 48)
    p_emu.map_range(at - 16, at + 48)

    if kind == "epilogue_ret":
        # at-8: mov w0,#no_id; b.ne at+4; mov w0,#hs_id; ldp; ldp; ret
        for nzcv, want_s, want_p in ((0x40000000, hs_id, no_id), (0, no_id, no_id)):
            sr = s_emu.run_until(at - 8, STOP, nzcv=nzcv)
            pr = p_emu.run_until(at - 8, STOP, nzcv=nzcv)
            assert sr["pc"] == STOP and sr["w0"] == want_s, "%s stock %#x: %s" % (kind, at, sr)
            assert pr["pc"] == STOP and pr["w0"] == want_p, "%s patched %#x: %s" % (kind, at, pr)

    elif kind == "csel_no_id":
        rn, imm = _decode_cmp_w_imm(_u32(stock, at - 4))
        for val, want_s, want_p in ((imm, hs_id, no_id), (imm + 1, no_id, no_id)):
            sr = s_emu.run_until(at - 4, STOP, regs={rn: val})
            pr = p_emu.run_until(at - 4, STOP, regs={rn: val})
            assert sr["pc"] == STOP and sr["w0"] == want_s, "%s stock %#x: %s" % (kind, at, sr)
            assert pr["pc"] == STOP and pr["w0"] == want_p, "%s patched %#x: %s" % (kind, at, pr)

    elif kind == "csel_alt_pair":
        _, alt_id = _decode_movz_w(_u32(stock, at - 4))
        _, _, _, cond = _decode_csel_w(_u32(stock, at + 8))
        if cond == 0:  # eq
            alt_nzcv, hs_nzcv = 0x40000000, 0
        elif cond == 8:  # hi (C=1, Z=0)
            alt_nzcv, hs_nzcv = 0x20000000, 0x40000000
        else:
            raise AssertionError("unexpected csel_alt_pair cond %d at %#x" % (cond, at))
        for nzcv, want_s, want_p in ((hs_nzcv, hs_id, no_id), (alt_nzcv, alt_id, alt_id)):
            sr = s_emu.run_until(at - 4, STOP, nzcv=nzcv)
            pr = p_emu.run_until(at - 4, STOP, nzcv=nzcv)
            assert sr["pc"] == STOP and sr["w0"] == want_s, "%s stock %#x: %s" % (kind, at, sr)
            assert pr["pc"] == STOP and pr["w0"] == want_p, "%s patched %#x: %s" % (kind, at, pr)

    elif kind == "csel_alt_cmp":
        rn, imm = _decode_cmp_w_imm(_u32(stock, at - 4))
        _, alt_id = _decode_movz_w(_u32(stock, at + 4))
        for val, want_s, want_p in ((imm, hs_id, no_id), (imm + 1, alt_id, alt_id)):
            sr = s_emu.run_until(at - 4, STOP, regs={rn: val})
            pr = p_emu.run_until(at - 4, STOP, regs={rn: val})
            assert sr["pc"] == STOP and sr["w0"] == want_s, "%s stock %#x: %s" % (kind, at, sr)
            assert pr["pc"] == STOP and pr["w0"] == want_p, "%s patched %#x: %s" % (kind, at, pr)

    elif kind == "csel_alt_eq_w0":
        rn, imm = _decode_cmp_w_imm(_u32(stock, at - 8))
        _, alt_id = _decode_movz_w(_u32(stock, at - 4))
        for val, want_s, want_p in ((imm, hs_id, no_id), (imm + 1, alt_id, alt_id)):
            sr = s_emu.run_until(at - 8, STOP, regs={rn: val})
            pr = p_emu.run_until(at - 8, STOP, regs={rn: val})
            assert sr["pc"] == STOP and sr["w0"] == want_s, "%s stock %#x: %s" % (kind, at, sr)
            assert pr["pc"] == STOP and pr["w0"] == want_p, "%s patched %#x: %s" % (kind, at, pr)

    elif kind == "csel_alt_w20":
        rn, imm = _decode_cmp_w_imm(_u32(stock, at - 8))
        _, alt_id = _decode_movz_w(_u32(stock, at - 4))
        for val, want_s, want_p in ((imm, hs_id, no_id), (imm + 1, alt_id, alt_id)):
            sr = s_emu.run_until(at - 8, STOP, regs={rn: val})
            pr = p_emu.run_until(at - 8, STOP, regs={rn: val})
            assert sr["pc"] == STOP and sr["w0"] == want_s, "%s stock %#x: %s" % (kind, at, sr)
            assert pr["pc"] == STOP and pr["w0"] == want_p, "%s patched %#x: %s" % (kind, at, pr)

    elif kind == "csel_alt_branch_epi":
        epi = int(g["epilogue"], 16)
        s_emu.map_range(epi, epi + 32)
        p_emu.map_range(epi, epi + 32)
        rn, imm = _decode_cmp_w_imm(_u32(stock, at - 4))
        _, alt_id = _decode_movz_w(_u32(stock, at + 4))
        bl_tgt = catalib.a64_bl(_u32(stock, epi + 4), epi + 4)
        s_emu.map_range(bl_tgt, bl_tgt + 4)
        p_emu.map_range(bl_tgt, bl_tgt + 4)
        for val, want_s, want_p in ((imm, alt_id, alt_id), (imm + 1, hs_id, no_id)):
            sr = s_emu.run_until(at - 4, STOP, regs={rn: val}, skip_bls=(bl_tgt,))
            pr = p_emu.run_until(at - 4, STOP, regs={rn: val}, skip_bls=(bl_tgt,))
            assert sr["pc"] == STOP and sr["w0"] == want_s, "%s stock %#x: %s" % (kind, at, sr)
            assert pr["pc"] == STOP and pr["w0"] == want_p, "%s patched %#x: %s" % (kind, at, pr)

    elif kind == "csel_alt_ccmp":
        rn, imm = _decode_cmp_w_imm(_u32(stock, at - 4))
        _, alt_id = _decode_movz_w(_u32(stock, at + 8))
        bl_tgt = catalib.a64_bl(_u32(stock, at + 20), at + 20)
        s_emu.map_range(bl_tgt, bl_tgt + 4)
        p_emu.map_range(bl_tgt, bl_tgt + 4)
        # (w0=imm+1, w19=1) -> ne -> hs_id/no_id; (w0=imm, w19=1) -> eq -> alt_id; (w0=imm+1, w19=0) -> eq -> alt_id
        for w0_v, w19_v, want_s, want_p in (
            (imm + 1, 1, hs_id, no_id),
            (imm, 1, alt_id, alt_id),
            (imm + 1, 0, alt_id, alt_id),
        ):
            regs = {rn: w0_v, 19: w19_v}
            sr = s_emu.run_until(at - 4, STOP, regs=regs, skip_bls=(bl_tgt,))
            pr = p_emu.run_until(at - 4, STOP, regs=regs, skip_bls=(bl_tgt,))
            assert sr["pc"] == STOP and sr["w0"] == want_s, "%s stock %#x: %s" % (kind, at, sr)
            assert pr["pc"] == STOP and pr["w0"] == want_p, "%s patched %#x: %s" % (kind, at, pr)

    elif kind == "branch_to_epilogue":
        epi = int(g["epilogue"], 16)
        s_emu.map_range(epi, epi + 24)
        p_emu.map_range(epi, epi + 24)
        rd = _u32(stock, at) & 0x1F
        if rd == 20:
            # Z=1 falls through to mov w20, #hs_id; Z=0 jumps straight to epilogue keeping w20.
            for nzcv, want_s, want_p in ((0x40000000, hs_id, no_id), (0, ALT_SENTINEL, ALT_SENTINEL)):
                sr = s_emu.run_until(at - 4, STOP, regs={20: ALT_SENTINEL}, nzcv=nzcv)
                pr = p_emu.run_until(at - 4, STOP, regs={20: ALT_SENTINEL}, nzcv=nzcv)
                assert sr["pc"] == STOP and sr["w0"] == want_s, "%s stock %#x: %s" % (kind, at, sr)
                assert pr["pc"] == STOP and pr["w0"] == want_p, "%s patched %#x: %s" % (kind, at, pr)
        else:
            sr = s_emu.run_until(at, STOP)
            pr = p_emu.run_until(at, STOP)
            assert sr["pc"] == STOP and sr["w0"] == hs_id, "%s stock %#x: %s" % (kind, at, sr)
            assert pr["pc"] == STOP and pr["w0"] == no_id, "%s patched %#x: %s" % (kind, at, pr)

    elif kind in ("ctor_bl_w3", "ctor_bl_w3_gap1"):
        bl_at = int(g["bl_at"], 16)
        tgt = int(g["target"], 16)
        s_emu.map_range(tgt, tgt + 4)
        p_emu.map_range(tgt, tgt + 4)
        sr = s_emu.run_until(at, bl_at + 4, stop_at=(tgt,))
        pr = p_emu.run_until(at, bl_at + 4, stop_at=(tgt,))
        assert sr["hit"] and sr["pc"] == tgt and sr["w3"] == hs_id, "%s stock %#x: %s" % (kind, at, sr)
        assert pr["hit"] and pr["pc"] == tgt and pr["w3"] == no_id, "%s patched %#x: %s" % (kind, at, pr)

    elif kind == "ctor_bl_w5":
        bl_at = int(g["bl_at"], 16)
        tgt = int(g["target"], 16)
        s_emu.map_range(tgt, tgt + 4)
        p_emu.map_range(tgt, tgt + 4)
        # x0 != 0 -> enters bl with w5 == hs_id (stock) / no_id (patched).
        sr = s_emu.run_until(at - 4, bl_at + 4, regs={0: 0x50000000}, stop_at=(tgt,))
        pr = p_emu.run_until(at - 4, bl_at + 4, regs={0: 0x50000000}, stop_at=(tgt,))
        assert sr["hit"] and sr["pc"] == tgt and sr["w5"] == hs_id, "%s stock %#x: %s" % (kind, at, sr)
        assert pr["hit"] and pr["pc"] == tgt and pr["w5"] == no_id, "%s patched %#x: %s" % (kind, at, pr)
        # x0 == 0 -> cbz skips bl in both stock and patched.
        sr0 = s_emu.run_until(at - 4, bl_at + 4, regs={0: 0}, stop_at=(tgt,))
        pr0 = p_emu.run_until(at - 4, bl_at + 4, regs={0: 0}, stop_at=(tgt,))
        assert not sr0["hit"] and sr0["pc"] == at + 8, "%s stock cbz %#x: %s" % (kind, at, sr0)
        assert not pr0["hit"] and pr0["pc"] == at + 8, "%s patched cbz %#x: %s" % (kind, at, pr0)

    else:
        raise AssertionError("unknown getter kind %r" % kind)


def test_option_row(s_emu, p_emu, va_hex, hs_id, no_id):
    va = int(va_hex, 16)
    s_blob = s_emu.read_bytes(va - 12, 16)
    p_blob = p_emu.read_bytes(va - 12, 16)
    s_hdr0, _s_mid, s_hdr2, s_val = struct.unpack("<4I", s_blob)
    p_hdr0, _p_mid, p_hdr2, p_val = struct.unpack("<4I", p_blob)
    assert s_hdr0 == 0xFFFFFFFF and s_hdr2 == 0xFFFFFFFF and s_val == hs_id, (
        "stock option_row %#x bad: %r" % (va, s_blob.hex())
    )
    assert p_hdr0 == 0xFFFFFFFF and p_hdr2 == 0xFFFFFFFF and p_val == no_id, (
        "patched option_row %#x bad: %r" % (va, p_blob.hex())
    )
    assert s_blob[:12] == p_blob[:12], "option_row %#x header mutated" % va


def run_body(json_path, fw_root):
    doc = catalib.load_json(json_path)
    fw = catalib.load_toml(json_path.parent / "firmware.toml")
    data = catalib.read_files(fw, ["appFw.so"], catalib.firmware_dir(fw, firmware_root=fw_root))
    stock = data["appFw.so"]
    ops = doc["target"]["modules"][0]["ops"]
    patched = apply_ops(stock, ops)

    inp = doc["inputs"]
    hs_id = int(inp["hs_id"], 16)
    no_id = int(inp["no_caution_id"], 16)
    branches = inp["branches"]
    getters = inp["getters"]
    option_rows = inp["option_rows"]

    s_emu = ImageEmu(stock)
    p_emu = ImageEmu(patched)

    for br in branches:
        test_branch(s_emu, p_emu, stock, br, hs_id)
    for g in getters:
        test_getter(s_emu, p_emu, stock, g, hs_id, no_id)
    for va_hex in option_rows:
        test_option_row(s_emu, p_emu, va_hex, hs_id, no_id)

    return {
        "camera": "%s/%s" % (doc["model"], doc["firmware"]),
        "hs_id": inp["hs_id"],
        "no_id": inp["no_caution_id"],
        "branches": len(branches),
        "getters": len(getters),
        "option_rows": len(option_rows),
        "ok": True,
    }


def main(argv=None):
    ap = argparse.ArgumentParser(description="Offline Unicorn ARM64 harness for hs10bit-caution-off")
    ap.add_argument("--firmware-root", default=os.environ.get("AL_FIRMWARE_ROOT"),
                    help="directory containing extracted firmware trees (or set AL_FIRMWARE_ROOT)")
    ap.add_argument("--camera", action="append", help="filter to MODEL/FIRMWARE (repeatable)")
    args = ap.parse_args(argv)
    if not args.firmware_root:
        ap.error("provide --firmware-root DIR or set AL_FIRMWARE_ROOT")

    fw_root = Path(args.firmware_root)
    paths = sorted((REPO / "catalogue" / "cameras").glob("*/*/hs10bit-caution-off.json"))
    if args.camera:
        want = set(args.camera)
        paths = [p for p in paths if "%s/%s" % (p.parent.parent.name, p.parent.name) in want]
    if not paths:
        print("No matching hs10bit-caution-off.json files found.", file=sys.stderr)
        return 1

    print("hs10bit-caution-off Unicorn ARM64 harness")
    print("Status: OFFLINE-EMULATED ONLY — not yet tested on physical hardware\n")
    print("%-15s  %-6s  %-6s  %8s  %7s  %7s  %s" % (
        "Camera", "hs_id", "no_id", "Branches", "Getters", "OptRows", "Result"))
    print("-" * 70)

    passed = 0
    tot_b = tot_g = tot_o = 0
    for p in paths:
        cam = "%s/%s" % (p.parent.parent.name, p.parent.name)
        try:
            r = run_body(p, fw_root)
            passed += 1
            tot_b += r["branches"]
            tot_g += r["getters"]
            tot_o += r["option_rows"]
            print("%-15s  %-6s  %-6s  %8d  %7d  %7d  PASS" % (
                r["camera"], r["hs_id"], r["no_id"], r["branches"], r["getters"], r["option_rows"]))
        except Exception as e:
            print("%-15s  %-6s  %-6s  %8s  %7s  %7s  FAIL: %s" % (cam, "-", "-", "-", "-", "-", e))

    print("-" * 70)
    print("%-15s  %-6s  %-6s  %8d  %7d  %7d  %d/%d PASS" % (
        "TOTAL", "", "", tot_b, tot_g, tot_o, passed, len(paths)))
    return 0 if passed == len(paths) else 1


if __name__ == "__main__":
    raise SystemExit(main())
