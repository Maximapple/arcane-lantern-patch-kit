#!/usr/bin/env python3
"""Build maximapple.cine-ei (alext/1) targets and init blobs deterministically.

Copyright (C) 2026 Maximapple — GPL-3.0-only.
Based on Arcane Lantern's work (https://github.com/ArcaneLantern).

Assembles the position-independent AArch64 one-shot HAITA initializer
(src/cineei_init.S) with embedded counter/span/Base-ISO-High tables, merges
contiguous cave writes, verifies every guard/write/ptr against each camera's
unpacked appFw.so, checks for cross-module overlaps, and writes:
  - resources/<MODEL>_<FW>_init.bin
  - targets/<MODEL>_<FW>.json
  - extension.json

No local paths are written into any generated file.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import pathlib
import re
import struct
import subprocess
import sys

EXT_DIR = pathlib.Path(__file__).resolve().parent.parent
RES_DIR = EXT_DIR / "resources"
TGT_DIR = EXT_DIR / "targets"


# ---------------------------------------------------------------------------
# Minimal exact AArch64 encoder for src/cineei_init.S
# ---------------------------------------------------------------------------

def enc_b(off_bytes: int) -> int:
    assert off_bytes % 4 == 0
    imm26 = (off_bytes >> 2) & 0x03FFFFFF
    return 0x14000000 | imm26


def enc_b_cond(cond: int, off_bytes: int) -> int:
    assert off_bytes % 4 == 0
    imm19 = (off_bytes >> 2) & 0x7FFFF
    return 0x54000000 | (imm19 << 5) | (cond & 0xF)


def enc_cbz_w(rt: int, off_bytes: int) -> int:
    assert off_bytes % 4 == 0
    imm19 = (off_bytes >> 2) & 0x7FFFF
    return 0x34000000 | (imm19 << 5) | rt


def enc_cbnz_w(rt: int, off_bytes: int) -> int:
    assert off_bytes % 4 == 0
    imm19 = (off_bytes >> 2) & 0x7FFFF
    return 0x35000000 | (imm19 << 5) | rt


def enc_adr(rd: int, off_bytes: int) -> int:
    immlo = off_bytes & 3
    immhi = (off_bytes >> 2) & 0x7FFFF
    return 0x10000000 | (immlo << 29) | (immhi << 5) | rd


def enc_nop() -> int:
    return 0xD503201F


def enc_yield() -> int:
    return 0xD503203F


def enc_clrex() -> int:
    return 0xD5033F5F


def enc_dmb_ish() -> int:
    return 0xD5033BBF


def enc_br(rn: int) -> int:
    return 0xD61F0000 | (rn << 5)


def enc_sub_sp(imm12: int) -> int:
    return 0xD10003FF | ((imm12 & 0xFFF) << 10)


def enc_add_sp(imm12: int) -> int:
    return 0x910003FF | ((imm12 & 0xFFF) << 10)


def enc_add_x_imm(rd: int, rn: int, imm12: int) -> int:
    return 0x91000000 | ((imm12 & 0xFFF) << 10) | (rn << 5) | rd


def enc_sub_w_imm(rd: int, rn: int, imm12: int) -> int:
    return 0x51000000 | ((imm12 & 0xFFF) << 10) | (rn << 5) | rd


def enc_cmp_w_imm(rn: int, imm12: int) -> int:
    return 0x7100001F | ((imm12 & 0xFFF) << 10) | (rn << 5)


def enc_cmp_w_reg(rn: int, rm: int) -> int:
    return 0x6B00001F | (rm << 16) | (rn << 5)


def enc_movz_w(rd: int, imm16: int) -> int:
    return 0x52800000 | ((imm16 & 0xFFFF) << 5) | rd


def enc_stp_x(rt: int, rt2: int, rn: int, off_bytes: int) -> int:
    assert off_bytes % 8 == 0
    imm7 = (off_bytes >> 3) & 0x7F
    return 0xA9000000 | (imm7 << 15) | (rt2 << 10) | (rn << 5) | rt


def enc_ldp_x(rt: int, rt2: int, rn: int, off_bytes: int) -> int:
    assert off_bytes % 8 == 0
    imm7 = (off_bytes >> 3) & 0x7F
    return 0xA9400000 | (imm7 << 15) | (rt2 << 10) | (rn << 5) | rt


def enc_ldr_x_uoff(rt: int, rn: int, off_bytes: int) -> int:
    assert off_bytes % 8 == 0
    return 0xF9400000 | (((off_bytes >> 3) & 0xFFF) << 10) | (rn << 5) | rt


def enc_ldr_w_uoff(rt: int, rn: int, off_bytes: int) -> int:
    assert off_bytes % 4 == 0
    return 0xB9400000 | (((off_bytes >> 2) & 0xFFF) << 10) | (rn << 5) | rt


def enc_ldrh_w_uoff(rt: int, rn: int, off_bytes: int) -> int:
    assert off_bytes % 2 == 0
    return 0x79400000 | (((off_bytes >> 1) & 0xFFF) << 10) | (rn << 5) | rt


def enc_ldrb_w_uoff(rt: int, rn: int, off_bytes: int) -> int:
    return 0x39400000 | ((off_bytes & 0xFFF) << 10) | (rn << 5) | rt


def enc_strb_w_uoff(rt: int, rn: int, off_bytes: int) -> int:
    return 0x39000000 | ((off_bytes & 0xFFF) << 10) | (rn << 5) | rt


def enc_ldr_w_post(rt: int, rn: int, imm9: int) -> int:
    return 0xB8400400 | ((imm9 & 0x1FF) << 12) | (rn << 5) | rt


def enc_ldrh_w_post(rt: int, rn: int, imm9: int) -> int:
    return 0x78400400 | ((imm9 & 0x1FF) << 12) | (rn << 5) | rt


def enc_ldr_w_reg(rt: int, rn: int, rm: int) -> int:
    # LDR Wt, [Xn, Xm, LSL #0] (option=011 LSL, S=0)
    return 0xB8606800 | (rm << 16) | (rn << 5) | rt


def enc_str_w_reg(rt: int, rn: int, rm: int) -> int:
    return 0xB8206800 | (rm << 16) | (rn << 5) | rt


def enc_ldrb_w_reg(rt: int, rn: int, rm: int) -> int:
    return 0x38606800 | (rm << 16) | (rn << 5) | rt


def enc_strb_w_reg(rt: int, rn: int, rm: int) -> int:
    return 0x38206800 | (rm << 16) | (rn << 5) | rt


def enc_ldar_w(rt: int, rn: int) -> int:
    return 0x88DFFC00 | (rn << 5) | rt


def enc_stlr_w(rt: int, rn: int) -> int:
    return 0x889FFC00 | (rn << 5) | rt


def enc_ldaxr_w(rt: int, rn: int) -> int:
    return 0x885FFC00 | (rn << 5) | rt


def enc_stxr_w(rs: int, rt: int, rn: int) -> int:
    return 0x88007C00 | (rs << 16) | (rn << 5) | rt


COND_EQ = 0x0
COND_NE = 0x1
COND_HS = 0x2
COND_HI = 0x8


def assemble_init_blob(
    ctrs: list[int],
    spans: list[tuple[int, int]],
    max_old: int = 3,
    bih: tuple[int, int] | None = None,
) -> bytes:
    """Assemble cineei_init.S + embedded table for one body."""
    buf: list[tuple[int, object]] = []
    labels: dict[str, int] = {}

    def label(name: str) -> None:
        labels[name] = len(buf) * 4

    def emit(word: int) -> None:
        buf.append((len(buf) * 4, lambda _pc, w=word: w))

    def emit_rel(fn) -> None:
        pc = len(buf) * 4
        buf.append((pc, lambda p=pc, f=fn: f(p, labels)))

    # Header (+0x00 .. +0x1F)
    emit_rel(lambda p, L: enc_b(L["entry"] - p))
    emit(enc_nop())
    label("appfw_base")
    emit(0); emit(0)  # +0x08
    label("state_page")
    emit(0); emit(0)  # +0x10
    label("orig_fn")
    emit(0); emit(0)  # +0x18

    label("entry")  # +0x20
    assert labels["entry"] == 0x20
    emit(enc_sub_sp(0x60))
    emit(enc_stp_x(0, 1, 31, 0x00))
    emit(enc_stp_x(2, 3, 31, 0x10))
    emit(enc_stp_x(9, 10, 31, 0x20))
    emit(enc_stp_x(11, 12, 31, 0x30))
    emit(enc_stp_x(13, 14, 31, 0x40))
    emit(enc_stp_x(15, 30, 31, 0x50))

    # Fast path
    emit_rel(lambda p, L: enc_adr(10, L["state_page"] - p))
    emit(enc_ldr_x_uoff(10, 10, 0))
    emit(enc_ldar_w(11, 10))
    emit(enc_cmp_w_imm(11, 2))
    emit_rel(lambda p, L: enc_b_cond(COND_EQ, L["done"] - p))

    # Atomic claim 0 -> 1
    label("claim_loop")
    emit(enc_ldaxr_w(11, 10))
    emit(enc_cmp_w_imm(11, 2))
    emit_rel(lambda p, L: enc_b_cond(COND_EQ, L["done_clrex"] - p))
    emit_rel(lambda p, L: enc_cbnz_w(11, L["wait_other"] - p))
    emit(enc_movz_w(12, 1))
    emit(enc_stxr_w(13, 12, 10))
    emit_rel(lambda p, L: enc_cbnz_w(13, L["claim_loop"] - p))

    # Load base and table header
    emit_rel(lambda p, L: enc_adr(9, L["appfw_base"] - p))
    emit(enc_ldr_x_uoff(9, 9, 0))
    emit_rel(lambda p, L: enc_adr(11, L["table_hdr"] - p))
    emit(enc_ldr_w_uoff(12, 11, 0))   # n_ctr
    emit(enc_ldr_w_uoff(13, 11, 4))   # n_span
    emit(enc_ldrh_w_uoff(14, 11, 14)) # max_old
    emit(enc_add_x_imm(15, 11, 16))   # cursor

    # 1. Counter loop
    label("ctr_loop")
    emit_rel(lambda p, L: enc_cbz_w(12, L["ctr_done"] - p))
    emit(enc_ldr_w_post(0, 15, 4))
    emit(enc_ldr_w_reg(1, 9, 0))
    emit(enc_sub_w_imm(2, 1, 1))
    emit(enc_cmp_w_reg(2, 14))
    emit_rel(lambda p, L: enc_b_cond(COND_HS, L["ctr_skip"] - p))
    emit(enc_str_w_reg(2, 9, 0))
    label("ctr_skip")
    emit(enc_sub_w_imm(12, 12, 1))
    emit_rel(lambda p, L: enc_b(L["ctr_loop"] - p))
    label("ctr_done")

    # 2. Span loop
    label("span_loop")
    emit_rel(lambda p, L: enc_cbz_w(13, L["span_done"] - p))
    emit(enc_ldr_w_post(0, 15, 4))
    emit(enc_ldrh_w_post(1, 15, 2))
    emit(enc_add_x_imm(15, 15, 2))
    emit(enc_add_x_imm(2, 9, 0))
    # add x2, x9, x0 (replace above with register add!)
    buf[-1] = (buf[-1][0], lambda _pc: 0x8B000122)  # add x2, x9, x0
    label("byte_loop")
    emit_rel(lambda p, L: enc_cbz_w(1, L["byte_done"] - p))
    emit(enc_ldrb_w_uoff(3, 2, 0))
    emit(enc_cmp_w_imm(3, 1))
    emit_rel(lambda p, L: enc_b_cond(COND_NE, L["byte_skip"] - p))
    emit(enc_strb_w_uoff(31, 2, 0))
    label("byte_skip")
    emit(enc_add_x_imm(2, 2, 1))
    emit(enc_sub_w_imm(1, 1, 1))
    emit_rel(lambda p, L: enc_b(L["byte_loop"] - p))
    label("byte_done")
    emit(enc_sub_w_imm(13, 13, 1))
    emit_rel(lambda p, L: enc_b(L["span_loop"] - p))
    label("span_done")

    # 3. Optional Base ISO High byte
    emit(enc_ldr_w_uoff(0, 11, 8))
    emit_rel(lambda p, L: enc_cbz_w(0, L["bih_done"] - p))
    emit(enc_ldrb_w_uoff(2, 11, 13))
    emit(enc_ldrb_w_reg(3, 9, 0))
    emit(enc_cmp_w_reg(3, 2))
    emit_rel(lambda p, L: enc_b_cond(COND_EQ, L["bih_done"] - p))
    emit(enc_cmp_w_imm(3, 0x30))
    emit_rel(lambda p, L: enc_b_cond(COND_HI, L["bih_done"] - p))
    emit(enc_strb_w_reg(2, 9, 0))
    label("bih_done")

    # Publish completion
    emit(enc_dmb_ish())
    emit(enc_movz_w(12, 2))
    emit(enc_stlr_w(12, 10))
    emit_rel(lambda p, L: enc_b(L["done"] - p))

    # Wait loop for concurrent caller
    label("wait_other")
    emit(enc_clrex())
    label("wait_loop")
    emit(enc_yield())
    emit(enc_ldar_w(11, 10))
    emit(enc_cmp_w_imm(11, 2))
    emit_rel(lambda p, L: enc_b_cond(COND_NE, L["wait_loop"] - p))
    emit_rel(lambda p, L: enc_b(L["done"] - p))

    label("done_clrex")
    emit(enc_clrex())

    label("done")
    emit(enc_ldp_x(15, 30, 31, 0x50))
    emit(enc_ldp_x(13, 14, 31, 0x40))
    emit(enc_ldp_x(11, 12, 31, 0x30))
    emit(enc_ldp_x(9, 10, 31, 0x20))
    emit(enc_ldp_x(2, 3, 31, 0x10))
    emit(enc_ldp_x(0, 1, 31, 0x00))
    emit(enc_add_sp(0x60))
    emit_rel(lambda p, L: enc_adr(16, L["orig_fn"] - p))
    emit(enc_ldr_x_uoff(16, 16, 0))
    emit(enc_br(16))

    label("table_hdr")
    out = bytearray()
    for pc, fn in buf:
        out += struct.pack("<I", fn(pc))

    bih_va, bih_new = bih if bih else (0, 0)
    out += struct.pack("<IIIBBH", len(ctrs), len(spans), bih_va, 0xFF, bih_new, max_old)
    for va in ctrs:
        out += struct.pack("<I", va)
    for va, length in spans:
        out += struct.pack("<IHH", va, length, 0)
    return bytes(out)


# ---------------------------------------------------------------------------
# ELF verification helpers
# ---------------------------------------------------------------------------

def parse_phdrs(data: bytes) -> list[tuple[int, int, int]]:
    e_phoff = struct.unpack_from("<Q", data, 32)[0]
    e_phentsize, e_phnum = struct.unpack_from("<HH", data, 54)
    segs = []
    for i in range(e_phnum):
        p_type, _, p_offset, p_vaddr, _, p_filesz, _, _ = struct.unpack_from(
            "<IIQQQQQQ", data, e_phoff + i * e_phentsize
        )
        if p_type == 1:
            segs.append((p_vaddr, p_vaddr + p_filesz, p_offset))
    return segs


def read_va(segs: list[tuple[int, int, int]], data: bytes, va: int, n: int) -> bytes:
    for a, b, off in segs:
        if a <= va and va + n <= b:
            return data[off + (va - a) : off + (va - a) + n]
    raise ValueError(f"VA {hex(va)}..{hex(va+n)} not in file-backed PT_LOAD")


def merge_writes(writes: list[tuple[int, bytes, bytes]]) -> list[tuple[int, bytes, bytes]]:
    """Merge contiguous (va, old, new) chunks."""
    if not writes:
        return []
    writes = sorted(writes, key=lambda t: t[0])
    merged: list[tuple[int, bytearray, bytearray]] = []
    for va, old, new in writes:
        assert len(old) == len(new)
        if merged and merged[-1][0] + len(merged[-1][1]) == va:
            merged[-1][1].extend(old)
            merged[-1][2].extend(new)
        else:
            merged.append((va, bytearray(old), bytearray(new)))
    return [(va, bytes(o), bytes(n)) for va, o, n in merged]


def git_show(repo: pathlib.Path, ref: str, path: str) -> str:
    return subprocess.check_output(["git", "-C", str(repo), "show", f"{ref}:{path}"], text=True)


def parse_c_bytes(hdr: str, name: str) -> bytes:
    m = re.search(rf"{name}\[[^\]]*\]\s*=\s*\{{(.*?)\}};", hdr, re.S)
    assert m, f"array {name} not found"
    return bytes(int(x, 16) for x in re.findall(r"0x([0-9a-fA-F]+)", m.group(1)))


def parse_c_structs(hdr: str, name: str) -> list[str]:
    m = re.search(rf"{name}\[[^\]]*\]\s*=\s*\{{(.*?)\}};", hdr, re.S)
    assert m, f"array {name} not found"
    return re.findall(r"\{([^}]+)\}", m.group(1))


def parse_hex_field(s: str) -> int:
    s = str(s).strip().removeprefix("lo+").removeprefix("<lo+").removesuffix(">")
    return int(s, 16)


def has_relative_reloc(data: bytes, va: int) -> bool:
    """Return True if an ELF64 SHT_RELA section has R_AARCH64_RELATIVE at va."""
    if len(data) < 64 or data[:4] != b"\x7fELF" or data[4] != 2 or data[5] != 1:
        return False
    e_shoff = struct.unpack_from("<Q", data, 40)[0]
    e_shentsize, e_shnum = struct.unpack_from("<HH", data, 58)
    for i in range(e_shnum):
        sh_off = e_shoff + i * e_shentsize
        if sh_off + 64 > len(data):
            continue
        sh_type, _sh_flags, _sh_addr, s_off, s_size, _sh_link, _sh_info, _sh_addralign, s_entsize = struct.unpack_from(
            "<IQQQQIIQQ", data, sh_off + 4
        )
        if sh_type != 4 or s_entsize < 24 or s_off + s_size > len(data):  # SHT_RELA
            continue
        for pos in range(s_off, s_off + s_size, s_entsize):
            r_offset, r_info = struct.unpack_from("<QQ", data, pos)
            if r_offset == va and (r_info & 0xFFFFFFFF) == 1027:  # R_AARCH64_RELATIVE
                return True
    return False


def parse_ceiiso_ops(ci: dict, segs: list[tuple[int, int, int]], data: bytes) -> list[dict]:
    ops = [
        {"op": "guard", "space": "app", "file": "appFw.so", "addr": "0x0", "bytes": read_va(segs, data, 0, 16).hex()}
    ]
    for g in ci.get("guards", []):
        va = int(g["va"], 16)
        val = int(g["val"], 16)
        exp = struct.pack("<Q", val)
        actual = read_va(segs, data, va, 8)
        assert actual == exp, f"ceiiso guard mismatch @{hex(va)}: exp {exp.hex()} got {actual.hex()}"
        ops.append({"op": "guard", "space": "app", "file": "appFw.so", "addr": hex(va), "bytes": exp.hex()})

    p = ci["patches"][0]
    va = int(p["va"], 16)
    old_s = str(p["old"]).strip()
    if old_s.startswith("lo+"):
        old_val = parse_hex_field(old_s)
        assert has_relative_reloc(data, va), (
            f"ceiiso ptr @{hex(va)} uses relative old {old_s!r} but has no R_AARCH64_RELATIVE relocation"
        )
        old_ptr = {"file": "appFw.so", "off": hex(old_val)}
        assert read_va(segs, data, va, 8) == struct.pack("<Q", old_val)
    else:
        old_val = int(old_s, 16) if old_s.startswith("0x") else int(old_s, 16)
        assert old_val == 0
        old_ptr = {"off": "0x0"}
        assert read_va(segs, data, va, 8) == b"\x00" * 8

    if "src_addend" in ci:
        new_ptr = {"file": "appFw.so", "off": hex(int(ci["src_addend"], 16))}
    elif "src_reloc_addend" in ci:
        new_ptr = {"file": "appFw.so", "off": hex(int(ci["src_reloc_addend"], 16))}
    elif str(p.get("new", "")).strip().startswith("lo+") or str(p.get("new", "")).strip().startswith("<lo+"):
        new_ptr = {"file": "appFw.so", "off": hex(parse_hex_field(p["new"]))}
    elif str(p.get("new", "")).strip() in ("0000000000000000", "0x0"):
        new_ptr = {"off": "0x0"}
    else:
        raise ValueError(f"cannot determine ceiiso target: {ci.keys()}")

    ops.append({"op": "ptr", "space": "app", "file": "appFw.so", "addr": hex(va), "old": old_ptr, "new": new_ptr})
    return ops


def parse_bkclamp3_ops(bk: dict, segs: list[tuple[int, int, int]], data: bytes) -> list[dict]:
    ops = [
        {"op": "guard", "space": "app", "file": "appFw.so", "addr": "0x0", "bytes": read_va(segs, data, 0, 16).hex()}
    ]
    caves = []
    hooks = []
    for p in bk["patches"]:
        va = int(p["va"], 16)
        old = bytes.fromhex(p["old"])
        new = bytes.fromhex(p["new"])
        actual = read_va(segs, data, va, len(old))
        assert actual == old, f"bkclamp3 mismatch @{hex(va)}: exp {old.hex()} got {actual.hex()}"
        if p.get("kind") == "S-hook":
            hooks.append((va, old, new))
        else:
            caves.append((va, old, new))
    # Also guard PLT stub around hook
    for va, _, _ in hooks:
        base = va & ~15
        ops.append({"op": "guard", "space": "app", "file": "appFw.so", "addr": hex(base), "bytes": read_va(segs, data, base, 16).hex()})
    for va, old, new in merge_writes(caves):
        ops.append({"op": "write", "space": "app", "file": "appFw.so", "addr": hex(va), "old": old.hex(), "new": new.hex()})
    # Hooks LAST
    for va, old, new in hooks:
        ops.append({"op": "write", "space": "app", "file": "appFw.so", "addr": hex(va), "old": old.hex(), "new": new.hex()})
    return ops


def check_no_overlaps(model: str, modules: list[dict]) -> None:
    # Track every written byte range (file, addr) -> module
    written: list[tuple[int, int, str]] = []
    for m in modules:
        for o in m["ops"]:
            if o.get("alloc"):
                continue
            if o["op"] == "write":
                a = int(o["addr"], 16)
                b = a + len(o["new"]) // 2
                written.append((a, b, m["name"]))
            elif o["op"] == "ptr":
                a = int(o["addr"], 16)
                written.append((a, a + 8, m["name"]))
    written.sort()
    for (a1, b1, m1), (a2, b2, m2) in zip(written, written[1:]):
        if b1 > a2:
            raise ValueError(f"{model}: overlap {hex(a1)}..{hex(b1)} ({m1}) vs {hex(a2)}..{hex(b2)} ({m2})")


def build_body(cfg: dict, repos_dir: pathlib.Path, fw_root: pathlib.Path) -> tuple[dict, str, bytes]:
    data = (fw_root / cfg["fw_dir"] / "0700_part_image/dev/nflasha15/lib/appFw.so").read_bytes()
    segs = parse_phdrs(data)
    repo = repos_dir / cfg["repo_rel"]
    ref = cfg["ref"]

    # 1. Extract cineei2 static pieces + HAITA ctrs/spans/bih
    caves: list[tuple[int, bytes, bytes]] = []
    uis: list[tuple[int, bytes, bytes]] = []
    preds: list[tuple[int, int, int]] = []  # (va, old_off, new_off)
    hooks: list[tuple[int, bytes, bytes]] = []
    ctrs: list[int] = []
    spans: list[tuple[int, int]] = []
    bih: tuple[int, int] | None = None
    max_old = 3

    if cfg.get("hdr_path"):
        hdr = git_show(repo, ref, cfg["hdr_path"])
        cave_va = int(re.search(r"#define\s+CI_CAVE_VA\s+(0x[0-9a-fA-F]+)u", hdr).group(1), 16)
        cave_old = parse_c_bytes(hdr, "ci_cave_stock")
        cave_new = parse_c_bytes(hdr, "ci_cave_patch")
        assert read_va(segs, data, cave_va, len(cave_old)) == cave_old, f"{cfg['model']} cave stock mismatch"
        caves.append((cave_va, cave_old, cave_new))

        m_max = re.search(r"#define\s+CI_CTR_MAX_OLD\s+(\d+)u", hdr)
        if m_max:
            max_old = int(m_max.group(1))
        m_bih = re.search(r"#define\s+CI_RAM_BASE_ISO_HIGH_VA\s+(0x[0-9a-fA-F]+)u", hdr)
        m_biht = re.search(r"#define\s+CI_BASE_ISO_HIGH_TARGET\s+(0x[0-9a-fA-F]+)u", hdr)
        if m_bih and m_biht:
            bih = (int(m_bih.group(1), 16), int(m_biht.group(1), 16))

        for entry in parse_c_structs(hdr, "ci_hooks"):
            vals = [int(x, 16) for x in re.findall(r"0x[0-9a-fA-F]+", entry)]
            va, old_u, new_u = vals[0], vals[1], vals[2]
            old_b, new_b = struct.pack("<I", old_u), struct.pack("<I", new_u)
            assert read_va(segs, data, va, 4) == old_b, f"{cfg['model']} hook mismatch @{hex(va)}"
            hooks.append((va, old_b, new_b))

        for entry in parse_c_structs(hdr, "ci_ui"):
            parts = [p.strip().rstrip("u") for p in entry.split(",")]
            va = int(parts[0], 16)
            old_b = bytes([int(parts[1], 0)])
            new_b = bytes([int(parts[2], 0)])
            assert read_va(segs, data, va, 1) == old_b, f"{cfg['model']} ui mismatch @{hex(va)}"
            uis.append((va, old_b, new_b))

        if "ci_preds[" in hdr:
            for entry in parse_c_structs(hdr, "ci_preds"):
                parts = [p.strip().rstrip("u") for p in entry.split(",")]
                va, old_off, new_off = int(parts[0], 16), int(parts[1], 16), int(parts[2], 16)
                assert read_va(segs, data, va, 8) == struct.pack("<Q", old_off), f"{cfg['model']} pred mismatch @{hex(va)}"
                preds.append((va, old_off, new_off))

        for entry in parse_c_structs(hdr, "ci_ctrs"):
            parts = [p.strip().rstrip("u") for p in entry.split(",")]
            ctrs.append(int(parts[0], 16))

        for entry in parse_c_structs(hdr, "ci_spans"):
            parts = [p.strip().rstrip("u") for p in entry.split(",")]
            spans.append((int(parts[0], 16), int(parts[1], 0)))
    else:
        ce = json.loads(git_show(repo, ref, cfg["ce_path"]))
        for p in ce["patches"]:
            k = p.get("kind", "")
            va = int(p["va"], 16)
            if k == "S-cave":
                old, new = bytes.fromhex(p["old"]), bytes.fromhex(p["new"])
                assert read_va(segs, data, va, len(old)) == old, f"{cfg['model']} cave mismatch @{hex(va)}"
                caves.append((va, old, new))
            elif k == "S-hook":
                old, new = bytes.fromhex(p["old"]), bytes.fromhex(p["new"])
                assert read_va(segs, data, va, len(old)) == old, f"{cfg['model']} hook mismatch @{hex(va)}"
                hooks.append((va, old, new))
            elif k == "D-ui":
                old, new = bytes.fromhex(p["old"]), bytes.fromhex(p["new"])
                assert read_va(segs, data, va, len(old)) == old, f"{cfg['model']} ui mismatch @{hex(va)}"
                uis.append((va, old, new))
            elif k == "D-pred":
                old_off, new_off = parse_hex_field(p["old"]), parse_hex_field(p["new"])
                assert read_va(segs, data, va, 8) == struct.pack("<Q", old_off), f"{cfg['model']} pred mismatch @{hex(va)}"
                preds.append((va, old_off, new_off))
            elif k == "B-ctr":
                ctrs.append(va)
            elif k == "B-span":
                spans.append((va, int(p["len"])))
            elif k == "B-undo":
                pass
            else:
                raise ValueError(f"{cfg['model']}: unexpected patch kind {k}")
        if not ctrs and "counters" in ce:
            ctrs = [int(c["va"], 16) for c in ce["counters"]]
        if not spans and "cell_spans" in ce:
            spans = [(int(s["va"], 16), int(s["len"])) for s in ce["cell_spans"]]

    # Verify hook_ptr_va
    hook_ptr_va, hook_stock_off, hook_tail_off = cfg["init_hook"]
    assert read_va(segs, data, hook_ptr_va, 8) == struct.pack("<Q", hook_stock_off), (
        f"{cfg['model']} init_hook stock mismatch @{hex(hook_ptr_va)}"
    )

    # Build init blob resource
    blob = assemble_init_blob(ctrs=ctrs, spans=spans, max_old=max_old, bih=bih)
    assert len(blob) <= 4096, f"{cfg['model']} init blob too large: {len(blob)}"
    res_name = f"{cfg['model']}-{cfg['firmware']}-init".lower().replace(".", "-")
    res_file = f"resources/{res_name}.bin"
    (EXT_DIR / res_file).write_bytes(blob)

    # Build cineei2 module ops
    ce_ops = [
        {"op": "guard", "space": "app", "file": "appFw.so", "addr": "0x0", "bytes": read_va(segs, data, 0, 16).hex()}
    ]
    for va, old, new in merge_writes(caves):
        ce_ops.append({"op": "write", "space": "app", "file": "appFw.so", "addr": hex(va), "old": old.hex(), "new": new.hex()})
    for va, old, new in merge_writes(uis):
        ce_ops.append({"op": "write", "space": "app", "file": "appFw.so", "addr": hex(va), "old": old.hex(), "new": new.hex()})
    for va, old_off, new_off in preds:
        if va == hook_ptr_va:
            continue  # hooked last to init_code+0x20
        ce_ops.append({
            "op": "ptr",
            "space": "app",
            "file": "appFw.so",
            "addr": hex(va),
            "old": {"file": "appFw.so", "off": hex(old_off)},
            "new": {"file": "appFw.so", "off": hex(new_off)},
        })
    for va, old, new in hooks:
        ce_ops.append({"op": "write", "space": "app", "file": "appFw.so", "addr": hex(va), "old": old.hex(), "new": new.hex()})

    # Load init_code blob into alloc and fill link words BEFORE hooking
    ce_ops.append({
        "op": "write",
        "space": "app",
        "alloc": "init-code",
        "addr": "0x0",
        "new": {"resource": res_name, "transform": "bytes"},
    })
    ce_ops.append({
        "op": "ptr",
        "space": "app",
        "alloc": "init-code",
        "addr": "0x8",
        "old": {"off": "0x0"},
        "new": {"file": "appFw.so", "off": "0x0"},
    })
    ce_ops.append({
        "op": "ptr",
        "space": "app",
        "alloc": "init-code",
        "addr": "0x10",
        "old": {"off": "0x0"},
        "new": {"alloc": "state", "off": "0x0"},
    })
    ce_ops.append({
        "op": "ptr",
        "space": "app",
        "alloc": "init-code",
        "addr": "0x18",
        "old": {"off": "0x0"},
        "new": {"file": "appFw.so", "off": hex(hook_tail_off)},
    })
    # Hook pointer is ALWAYS the last record in cineei2
    ce_ops.append({
        "op": "ptr",
        "space": "app",
        "file": "appFw.so",
        "addr": hex(hook_ptr_va),
        "old": {"file": "appFw.so", "off": hex(hook_stock_off)},
        "new": {"alloc": "init-code", "off": "0x20"},
    })

    # 2. ceiiso
    ci = json.loads(git_show(repo, ref, cfg["ci_path"]))
    ci_ops = parse_ceiiso_ops(ci, segs, data)

    # 3. bkclamp3
    bk = json.loads(git_show(repo, ref, cfg["bk_path"]))
    bk_ops = parse_bkclamp3_ops(bk, segs, data)

    short = cfg["short"]
    modules = [
        {"name": f"cineei2_{short}_v1", "kind": "app-code", "ops": ce_ops},
        {"name": f"ceiiso_{short}_v1", "kind": "app-code", "ops": ci_ops},
        {"name": f"bkclamp3_{short}_v1", "kind": "app-code", "ops": bk_ops},
    ]
    check_no_overlaps(cfg["model"], modules)

    target = {
        "$schema": "../../../schemas/alext-target.schema.json",
        "model": cfg["model"],
        "firmware": cfg["firmware"],
        "version_txt": cfg["version_txt"],
        "core_api_min": 1,
        "allocs": [
            {"name": "init-code", "slot": "code", "bytes": 4096, "align": 4096},
            {"name": "state", "slot": "data", "bytes": 64, "align": 64},
        ],
        "modules": modules,
    }
    return target, res_name, blob


TARGETS = [
    {
        "model": "ZV-E1",
        "firmware": "2.02",
        "version_txt": "32000_08.2025101101",
        "fw_dir": "zve1_202",
        "short": "zv",
        "status": "test",
        "repo_rel": "w3a_repos/zve1-open-gate-test",
        "ref": "43f9959",
        "hdr_path": "contrib/zv-e1/cineei/cineei2/expected_ci_cineei2_zv_v1.h",
        "ci_path": "contrib/zv-e1/cineei/ceiiso/ceiiso_zv_v1.json",
        "bk_path": "contrib/zv-e1/cineei/bkclamp3/bkclamp3_zv_v1.json",
        "init_hook": (0x4FFCDB8 + 0x20, 0x28F8DBC, 0x28F8E48),  # 0x4ffcdd8
    },
    {
        "model": "ILCE-6700",
        "firmware": "2.00",
        "version_txt": "32001_06.2025052401",
        "fw_dir": "a6700_200",
        "short": "a6700",
        "status": "test",
        "repo_rel": "cineei_repos/a6700-open-gate-test",
        "ref": "78750ad",
        "hdr_path": "contrib/a6700/cineei/cineei2/expected_ci_cineei2_a6700_v1.h",
        "ci_path": "contrib/a6700/cineei/ceiiso/ceiiso_a6700_v1.json",
        "bk_path": "contrib/a6700/cineei/bkclamp3/bkclamp3_a6700_v1.json",
        "init_hook": (0x4C1A550, 0x233C44C, 0x233C44C),
    },
    {
        "model": "ILCE-7CM2",
        "firmware": "2.01",
        "version_txt": "32014_05.2025101101",
        "fw_dir": "a7c2_201",
        "short": "c2",
        "status": "test",
        "repo_rel": "cineei_repos/a7cii-open-gate-test",
        "ref": "859dff2",
        "hdr_path": "contrib/a7cii/cineei/cineei2/expected_ci_cineei2_c2_v1.h",
        "ci_path": "contrib/a7cii/cineei/ceiiso/ceiiso_c2_v1.json",
        "bk_path": "contrib/a7cii/cineei/bkclamp3/bkclamp3_c2_v1.json",
        "init_hook": (0x56CC590, 0x28BBAD4, 0x28BBD50),
    },
    {
        "model": "ILCE-7M4",
        "firmware": "6.02",
        "version_txt": "30181_18.2026041801",
        "fw_dir": "a7iv_602",
        "short": "a7iv",
        "status": "test",
        "repo_rel": "cineei_repos/a7iv-open-gate-test",
        "ref": "bcaa1d1",
        "ce_path": "windows/tools/modding/designs/cineei2_a7iv_v1.json",
        "ci_path": "windows/tools/modding/designs/ceiiso_a7iv_v1.json",
        "bk_path": "windows/tools/modding/designs/bkclamp3_a7iv_v1.json",
        "init_hook": (0x56147E0, 0x294FF0C, 0x294FF04),
    },
    {
        "model": "ILCE-7SM3",
        "firmware": "5.01",
        "version_txt": "39183_16.2026041504",
        "fw_dir": "a7s3_501",
        "short": "s3",
        "status": "test",
        "repo_rel": "cineei_repos/a7siii-open-gate-test",
        "ref": "50b3239",
        "ce_path": "windows/tools/modding/designs/cineei2_s3_v1.json",
        "ci_path": "windows/tools/modding/designs/ceiiso_s3_v1.json",
        "bk_path": "windows/tools/modding/designs/bkclamp3_s3_v1.json",
        "init_hook": (0x5577708, 0x29028FC, 0x2902988),
    },
    {
        "model": "ILCE-7RM5",
        "firmware": "4.00",
        "version_txt": "31180_08.2025103103",
        "fw_dir": "a7r5_400",
        "short": "a7r5",
        "status": "test",
        "repo_rel": "cineei_repos/a7rv-open-gate-test",
        "ref": "3800b78",
        "ce_path": "windows/tools/modding/designs/cineei2_a7r5_v1.json",
        "ci_path": "windows/tools/modding/designs/ceiiso_a7r5_v1.json",
        "bk_path": "windows/tools/modding/designs/bkclamp3_a7r5_v1.json",
        "init_hook": (0x5563760, 0x29051BC, 0x29051BC),
    },
    {
        "model": "ZV-E10M2",
        "firmware": "1.02",
        "version_txt": "33002_03.2025101101",
        "fw_dir": "zve10m2_102",
        "short": "e10m2",
        "status": "test",
        "repo_rel": "sa_repos/zve10ii-open-gate-test",
        "ref": "2e7bb1e",
        "hdr_path": "contrib/zve10m2/cineei/cineei2/expected_ci_cineei2_zve10m2_v1.h",
        "ci_path": "contrib/zve10m2/cineei/ceiiso/ceiiso_zve10m2_v1.json",
        "bk_path": "contrib/zve10m2/cineei/bkclamp3/bkclamp3_zve10m2_v1.json",
        "init_hook": (0x4AAFBA0, 0x26DCF28, 0x26DCFB4),
    },
]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--repos-dir", required=True, type=pathlib.Path)
    ap.add_argument("--fw-root", required=True, type=pathlib.Path)
    args = ap.parse_args()

    RES_DIR.mkdir(parents=True, exist_ok=True)
    TGT_DIR.mkdir(parents=True, exist_ok=True)

    resources = []
    targets = []
    for cfg in TARGETS:
        tgt, res_name, blob = build_body(cfg, args.repos_dir, args.fw_root)
        tgt_file = f"targets/{cfg['model']}_{cfg['firmware']}.json"
        (EXT_DIR / tgt_file).write_text(json.dumps(tgt, indent=2) + "\n")
        sha = hashlib.sha256(blob).hexdigest()
        resources.append({
            "name": res_name,
            "file": f"resources/{res_name}.bin",
            "type": "bin",
            "sha256": sha,
        })
        targets.append({
            "model": cfg["model"],
            "firmware": cfg["firmware"],
            "file": tgt_file,
            "status": cfg["status"],
        })
        n_ops = [len(m["ops"]) for m in tgt["modules"]]
        print(f"OK {cfg['model']:10s} {cfg['firmware']:4s} blob={len(blob):4d}B ops={n_ops} sha={sha[:12]}")

    manifest = {
        "$schema": "../../schemas/alext-manifest.schema.json",
        "format": "alext/1",
        "id": "maximapple.cine-ei",
        "name": "Cine EI & Base ISO",
        "version": "1.0.0",
        "category": "menu",
        "summary": "Unlocks Cine EI, Cine EI Quick, Base ISO auto-switching, and Backup clamping on non-Cinema-Line BIONZ XR bodies.",
        "authors": [{"name": "Maximapple"}],
        "licence": "GPL-3.0-only",
        "based_on": [
            {
                "what": "ZV-E1 cineei2 + ceiiso + bkclamp3 RAM-only suite (PR #50)",
                "by": "Arcane Lantern",
                "url": "https://github.com/ArcaneLantern",
                "licence": "GPL-3.0-only",
                "changes": "Packaged across seven BIONZ XR firmwares as an alext/1 code extension with a position-independent one-shot HAITA initializer.",
            }
        ],
        "class": "code",
        "when": ["session"],
        "routes": ["card", "ram"],
        "conflicts": ["maximapple.native-3dlut"],
        "options": [],
        "resources": resources,
        "targets": targets,
    }
    (EXT_DIR / "extension.json").write_text(json.dumps(manifest, indent=2) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
