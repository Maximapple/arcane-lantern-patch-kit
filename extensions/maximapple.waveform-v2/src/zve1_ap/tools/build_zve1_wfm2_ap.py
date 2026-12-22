#!/usr/bin/env python3
"""Reproducible builder for Sony ZV-E1 (2.02) LCD-only Waveform V2 AP payload.

Status: OFFLINE-EMULATED ONLY — not yet tested on physical hardware.

Zero hardcoded local paths: pass --fw-dir (or --appfw-so and --cpapp-b),
--out, and optional --pr-c-dir for overlap auditing.
"""
from __future__ import annotations

import argparse
import glob
import hashlib
import json
import os
import shutil
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

EXPECTED_AP_SHA256 = "88146fa5f5844b45de9f20ab5f1750aa6e821e10658af37f88ce7d4d76a833f8"
EXPECTED_CP_SHA256 = "8e1ee4c48ee1c94c9edd6fe71f6633b7ba689d71ca4998feb1a421bf7b49de2a"
EXPECTED_CP_RAM_SHA256 = "5e090632a300be358806d40589c944c208b9b3c5880277f56e2f45f34a2fc65a"
EXPECTED_CP_RAM_LEN = 2850
EXPECTED_CP_TRAMP_SHA256 = "335d96a601e2133f829a895f5e7336e6265ceac9143a4e204df77e9659315b87"
EXPECTED_CP_TRAMP_LEN = 408
VERSION_TXT = "32000_08.2025101101"

# Verified ZV-E1 2.02 CP layout (Wave 25C, OFFLINE-EMULATED ONLY)
CP_BASE = 0x00108000
CP_TRAMP_VA = 0x00C0FC98
CP_TRAMP_LEN = 408
CP_TRAMP_MAX = 496  # 0x00c0fc98..0x00c0fe88
CP_CAVE_VA = 0x00CDA000
CP_CAVE_LEN = 2850
CP_CAVE_MAX = 4096
CP_RW_VA = 0x00118800
CP_RW_LEN = 4096
CP_UNLOCK_FLAG_VA = 0x00118FF0
CP_MMU_CTX_VA = 0x019D70DC
CP_MMU_MAP_VA = 0x0060E878

CP_HOOKS = (
    ("opd_publish", 0x002F82E8, True,  "85f8e047", "17f1d6dc", 0x00C0FC98, "wfm2_cp_gate_opd_publish"),
    ("vsync_arm",   0x00BA901A, False, "45ea0104", "66f055be", 0x00C0FCC8, "wfm2_cp_gate_vsync_arm"),
    ("vdf_div",     0x006BE58C, True,  "99f8cd01", "51f1b6f3", 0x00C0FCFC, "wfm2_cp_gate_vdf_div"),
    ("notify",      0x001B5952, False, "0bf10a01", "5af2059a", 0x00C0FD60, "wfm2_cp_tramp_notify"),
    ("orient_rx",   0x004A754A, False, "25f07040", "68f3efb3", 0x00C0FD2C, "wfm2_cp_gate_orient_rx"),
)

# Verified ZV-E1 2.02 AP layout (LCD-only; no EVF hardware)
AP_EXEC_TAIL_LO = 0x04AFA87D
AP_EXEC_TAIL_HI = 0x04AFA8F8
AP_RELAY_VA = 0x04AFA880       # 16-byte aligned inside PH[0] exec_tail
AP_RELAY_COUNT = 4             # on_notify, setup, update, lcd_disp
AP_RELAY_SIZE = AP_RELAY_COUNT * 16  # 64 B (0x04afa880..0x04afa8c0)
AP_RELAY_MARGIN_HI = 0x04AFA8F0

AP_HOOKS = (
    ("on_notify", 0x033CF744, True,  "3f379097", "wfm2_ap_on_notify",       0x00),
    ("setup",     0x0195FD34, False, "fd7bbba9", "wfm2_ap_setup_entry",     0x04),
    ("update",    0x0195FE0C, False, "010841f9", "wfm2_ap_update_entry",    0x08),
    ("lcd_disp",  0x021D652C, False, "0108018b", "wfm2_lcd_hist_disp_hook", 0x0C),
)

AP_OFFSETS = {
    "plt_memcpy":         0x017DD440,
    "plt_init_sprite":    0x017DE270,
    "plt_vec2_init":      0x017DE420,
    "plt_set_rect_pos":   0x017DE4A0,
    "plt_set_rect_size":  0x017DF5C0,
    "plt_ccolor_init":    0x017DDEF0,
    "plt_set_rect_color": 0x017DDC50,
    "plt_osal_alloc":     0x017DFEE0,
    "plt_osal_send":      0x017DEA40,
    "plt_osal_free":      0x017E01D0,
    "plt_osal_set_src":   0x017DD640,
    "native_setup_cont":  0x0195FD38,
    "native_update_cont": 0x0195FE10,
    "direction_ptr":      0x07F31318,
    "mapping_ptr":        0x07E42568,
}

EXPECTED_PLT_SYMS = {
    "plt_memcpy":         "memcpy",
    "plt_init_sprite":    "_ZN2ux6wgtsys6Widget10initSpriteERNS_6gfxeng6SpriteEt",
    "plt_vec2_init":      "_ZN2ux4core7Vector2C1Eff",
    "plt_set_rect_pos":   "_ZN2ux6gfxeng6Sprite10setRectPosEtRKNS_4core7Vector2E",
    "plt_set_rect_size":  "_ZN2ux6gfxeng6Sprite11setRectSizeEtff",
    "plt_ccolor_init":    "_ZN6stella6CColorC1Ehhhh",
    "plt_set_rect_color": "_ZN2ux6gfxeng6Sprite12setRectColorEtRKN6stella6CColorE",
    "plt_osal_alloc":     "osal_valloc_msg_wait",
    "plt_osal_send":      "osal_snd_msg",
    "plt_osal_free":      "osal_free_msg",
    "plt_osal_set_src":   "osal_set_msg_src",
}

AP_LCD_TABLE_PTR_SLOT = 0x05629800
AP_LCD_TABLE_BASE = 0x03BB7D08
AP_LCD_ROW5_ADDR = 0x03BB7D1C  # 00000100 (byte 0x03bb7d1f == 0x00 stock)

A7CII_REF_MAP = {
    "on_notify":          {"a7cii": "0x34f384c", "zve1": "0x33cf744", "note": "BL memcpy in 0x210c notify"},
    "setup":              {"a7cii": "0x17e93ec", "zve1": "0x195fd34", "note": "view_histogram_data::setup"},
    "update":             {"a7cii": "0x17e94c4", "zve1": "0x195fe0c", "note": "view_histogram_data::update"},
    "lcd_disp":           {"a7cii": "0x20e39d0", "zve1": "0x21d652c", "note": "LCD 4-col row 5 bare ret (a7cii: 5-col row 6 epilogue 0x20e39b0)"},
    "evf_disp":           {"a7cii": "0x20f4604", "zve1": None,        "note": "No EVF hardware on ZV-E1"},
    "native_setup_cont":  {"a7cii": "0x17e93f0", "zve1": "0x195fd38", "note": "setup + 4"},
    "native_update_cont": {"a7cii": "0x17e94c8", "zve1": "0x195fe10", "note": "update + 4"},
    "direction_ptr":      {"a7cii": "0x7f612c8", "zve1": "0x7f31318", "note": "3 ADRP refs (0x2841c34, 0x286e76c, 0x286e778)"},
    "mapping_ptr":        {"a7cii": "0x7e670d8", "zve1": "0x7e42568", "note": "1 ADRP ref (0x27cb48c)"},
    "relay_cave":         {"a7cii": "0x51a6d80", "zve1": "0x4afa880", "note": "4x16 B in PH[0] exec_tail (0x4afa87d..0x4afa8f8)"},
    "plt_memcpy":         {"a7cii": "0x165d3e0", "zve1": "0x17dd440", "note": ".rela.plt verified"},
    "plt_init_sprite":    {"a7cii": "0x165e2b0", "zve1": "0x17de270", "note": ".rela.plt verified"},
    "plt_vec2_init":      {"a7cii": "0x165e480", "zve1": "0x17de420", "note": ".rela.plt verified"},
    "plt_set_rect_pos":   {"a7cii": "0x165e500", "zve1": "0x17de4a0", "note": ".rela.plt verified"},
    "plt_set_rect_size":  {"a7cii": "0x165f6c0", "zve1": "0x17df5c0", "note": ".rela.plt verified"},
    "plt_ccolor_init":    {"a7cii": "0x165def0", "zve1": "0x17ddef0", "note": ".rela.plt verified"},
    "plt_set_rect_color": {"a7cii": "0x165dc50", "zve1": "0x17ddc50", "note": ".rela.plt verified"},
    "plt_osal_alloc":     {"a7cii": "0x1660060", "zve1": "0x17dfee0", "note": ".rela.plt verified"},
    "plt_osal_send":      {"a7cii": "0x165ead0", "zve1": "0x17dea40", "note": ".rela.plt verified"},
    "plt_osal_free":      {"a7cii": "0x1660350", "zve1": "0x17e01d0", "note": ".rela.plt verified"},
    "plt_osal_set_src":   {"a7cii": "0x165d600", "zve1": "0x17dd640", "note": ".rela.plt verified"},
}

DECLARED_CONFLICTS = ["maximapple.hdmi32", "maximapple.hfr-fallback"]
LSE_PREFIXES = ("ldadd", "ldclr", "ldeor", "ldset", "ldsmax", "ldsmin", "ldumax", "ldumin", "swp", "cas")


def find_zig(zig_arg: str | None) -> list[str]:
    if zig_arg:
        return [zig_arg]
    env = os.environ.get("ZIG")
    if env:
        return [env]
    w = shutil.which("zig") or shutil.which("python-zig")
    if w:
        return [w]
    return [sys.executable, "-m", "ziglang"]


def run_cmd(cmd: list[str]) -> None:
    res = subprocess.run(cmd, capture_output=True, text=True)
    if res.returncode != 0:
        raise RuntimeError(
            f"Command failed ({res.returncode}): {' '.join(cmd)}\nSTDOUT:\n{res.stdout}\nSTDERR:\n{res.stderr}"
        )


def parse_elf_sections_and_syms(data: bytes):
    e_shoff = struct.unpack_from("<Q", data, 40)[0]
    e_shentsize, e_shnum, e_shstrndx = struct.unpack_from("<HHH", data, 58)
    shdrs = [struct.unpack_from("<IIQQQQIIQQ", data, e_shoff + i * e_shentsize) for i in range(e_shnum)]
    shstr_off = shdrs[e_shstrndx][4]

    def sname(off: int) -> str:
        end = data.index(b"\x00", shstr_off + off)
        return data[shstr_off + off:end].decode("ascii")

    secs = {}
    for s in shdrs:
        secs[sname(s[0])] = {
            "type": s[1], "flags": s[2], "addr": s[3], "offset": s[4], "size": s[5],
            "link": s[6], "info": s[7], "align": s[8], "entsize": s[9],
        }

    syms = {}
    undefs = []
    if ".symtab" in secs and ".strtab" in secs:
        st = secs[".symtab"]
        str_off = secs[".strtab"]["offset"]
        for i in range(st["size"] // st["entsize"]):
            o = st["offset"] + i * st["entsize"]
            nm_o, _info, _other, shndx, val, _sz = struct.unpack_from("<IBBHQQ", data, o)
            end = data.index(b"\x00", str_off + nm_o)
            nm = data[str_off + nm_o:end].decode("ascii")
            if not nm:
                continue
            if shndx == 0:
                undefs.append(nm)
            else:
                syms[nm] = val
    return secs, syms, undefs


def extract_flat_image(data: bytes, secs: dict, base_va: int = 0) -> tuple[bytes, int]:
    alloc = [(nm, s) for nm, s in secs.items() if (s["flags"] & 0x2) and s["size"] > 0 and s["type"] != 8]
    if not alloc:
        raise RuntimeError("No alloc sections found")
    end_va = max(s["addr"] + s["size"] for _, s in alloc)
    buf = bytearray(end_va - base_va)
    for nm, s in alloc:
        off = s["addr"] - base_va
        if off < 0:
            raise RuntimeError(f"Section {nm} at {s['addr']:#x} precedes base {base_va:#x}")
        buf[off:off + s["size"]] = data[s["offset"]:s["offset"] + s["size"]]
    bss_end = max(
        (s["addr"] + s["size"] for _, s in secs.items() if (s["flags"] & 0x2) and s["size"] > 0),
        default=end_va,
    )
    return bytes(buf), bss_end - end_va


def encode_a64_branch(src_va: int, dst_va: int, link: bool) -> bytes:
    delta = dst_va - src_va
    if (delta & 3) or delta < -(1 << 27) or delta >= (1 << 27):
        raise ValueError(f"AArch64 branch out of range: {src_va:#x} -> {dst_va:#x} (delta {delta:#x})")
    imm26 = (delta >> 2) & 0x03FFFFFF
    op = 0x94000000 if link else 0x14000000
    return struct.pack("<I", op | imm26)


def check_a64_no_lse(ap_bytes: bytes, text_size: int) -> int:
    from capstone import Cs, CS_ARCH_ARM64, CS_MODE_ARM
    md = Cs(CS_ARCH_ARM64, CS_MODE_ARM)
    count = 0
    for ins in md.disasm(ap_bytes[:text_size], 0):
        count += 1
        mn = ins.mnemonic.lower()
        if any(mn.startswith(p) for p in LSE_PREFIXES):
            raise RuntimeError(f"Forbidden Cortex-A53 LSE atomic @ {ins.address:#x}: {ins.mnemonic} {ins.op_str}")
    return count


def compile_ap_once(src_dir: Path, zig: list[str]) -> tuple[bytes, dict, dict]:
    with tempfile.TemporaryDirectory(prefix="wfm2_zve1_ap_") as td:
        tmp = Path(td)
        ap_ld = tmp / "wfm2_ap_ram_zve1.ld"
        ap_ld.write_text("""
SECTIONS {
  . = 0x0;
  .text : ALIGN(16) {
    *(.text.wfm2_entry_vec)
    *(.text.wfm2_ap_get_env)
    *(.text .text.*)
  }
  .rodata : ALIGN(16) { *(.rodata .rodata.*) }
  . = ALIGN(0x1000);
  __wfm2_data_start = .;
  .data : ALIGN(16) {
    *(.data.wfm2_ap_env)
    *(.data .data.*)
  }
  .bss : ALIGN(16) {
    *(.bss.wfm2_ap_state)
    *(.bss .bss.* COMMON)
  }
  __wfm2_end = .;
  /DISCARD/ : { *(.note*) *(.comment*) *(.eh_frame*) }
}
""", encoding="ascii")
        ap_elf = tmp / "wfm2_ap_ram_zve1.elf"
        run_cmd(zig + [
            "cc", "-target", "aarch64-freestanding-none", "-mcpu=cortex_a53",
            "-mno-outline-atomics", "-mstrict-align",
            "-Os", "-g", "-fPIC",
            "-fno-unwind-tables", "-fno-asynchronous-unwind-tables", "-fno-jump-tables",
            "-ffunction-sections", "-fdata-sections", "-Wall", "-Wextra", "-Werror",
            "-I", str(src_dir), "-nostdlib",
            "-Wl,--gc-sections", "-Wl,--build-id=none",
            "-Wl,-u,wfm2_entry_vec",
            "-Wl,-T," + str(ap_ld),
            str(src_dir / "wfm2_ap_ram_zve1.c"),
            str(src_dir / "wfm2_ap_ram_hooks_zve1.S"),
            "-o", str(ap_elf),
        ])
        elf_bytes = ap_elf.read_bytes()
        secs, syms, undefs = parse_elf_sections_and_syms(elf_bytes)
        if undefs:
            raise RuntimeError(f"AP undefined symbols: {undefs}")
        for bad_sec in (".got", ".got.plt", ".rela.dyn", ".rela.plt"):
            if bad_sec in secs and secs[bad_sec]["size"] > 0:
                raise RuntimeError(f"AP image contains forbidden section {bad_sec}")
        ap_bin, bss_sz = extract_flat_image(elf_bytes, secs, 0)
        text_sz = secs[".text"]["size"]
        ins_cnt = check_a64_no_lse(ap_bin, text_sz)
        meta = {
            "text_bytes": text_sz,
            "rodata_bytes": secs[".rodata"]["size"],
            "bss_bytes": bss_sz,
            "total_memsz": syms["__wfm2_end"],
            "env_offset": syms["g_wfm2_ap_env"],
            "state_offset": syms["g_wfm2_ap_state"],
            "text_insn_count": ins_cnt,
            "symbols": {k: hex(v) for k, v in sorted(syms.items()) if k.startswith("wfm2_") or k == "g_wfm2_ap_env"},
        }
        return ap_bin, meta, syms


def verify_appfw(ap_bytes: bytes) -> dict:
    sha = hashlib.sha256(ap_bytes).hexdigest()
    if sha != EXPECTED_AP_SHA256:
        raise RuntimeError(f"appFw.so SHA-256 mismatch: got {sha}, expected {EXPECTED_AP_SHA256}")
    e_phoff = struct.unpack_from("<Q", ap_bytes, 32)[0]
    e_phentsize, e_phnum = struct.unpack_from("<HH", ap_bytes, 54)
    segs = [struct.unpack_from("<IIQQQQQQ", ap_bytes, e_phoff + k * e_phentsize) for k in range(e_phnum)]

    def v2o(va: int) -> int:
        if AP_EXEC_TAIL_LO <= va < AP_EXEC_TAIL_HI:
            return va
        for pt, _fl, off, v, _p, fsz, _msz, _al in segs:
            if pt == 1 and v <= va < v + fsz:
                return off + (va - v)
        raise RuntimeError(f"AP VA {va:#x} unmapped")

    # Verify PH[0] exec_tail
    p0 = [s for s in segs if s[0] == 1][0]
    p0_end = p0[2] + p0[5]
    p1 = [s for s in segs if s[0] == 1][1]
    assert p0_end == AP_EXEC_TAIL_LO, f"PH[0] end {p0_end:#x} != {AP_EXEC_TAIL_LO:#x}"
    assert p1[2] == AP_EXEC_TAIL_HI, f"PH[1] off {p1[2]:#x} != {AP_EXEC_TAIL_HI:#x}"
    assert not any(ap_bytes[AP_EXEC_TAIL_LO:AP_EXEC_TAIL_HI]), "PH[0] exec_tail not all zero"
    assert AP_EXEC_TAIL_LO <= AP_RELAY_VA and AP_RELAY_VA + AP_RELAY_SIZE <= AP_RELAY_MARGIN_HI

    # Verify all 4 AP hook stock bytes
    for nm, va, _is_bl, old_hex, _sym, _vec in AP_HOOKS:
        got = ap_bytes[v2o(va):v2o(va) + 4].hex()
        if got != old_hex:
            raise RuntimeError(f"AP hook mismatch {nm} @ {va:#x}: got {got}, expected {old_hex}")

    # Verify LCD table ptr & row 5 byte
    slot_va = struct.unpack_from("<Q", ap_bytes, v2o(AP_LCD_TABLE_PTR_SLOT))[0]
    assert slot_va == AP_LCD_TABLE_BASE, f"LCD table ptr {slot_va:#x} != {AP_LCD_TABLE_BASE:#x}"
    row5 = ap_bytes[v2o(AP_LCD_ROW5_ADDR):v2o(AP_LCD_ROW5_ADDR) + 4].hex()
    assert row5 == "00000100", f"LCD row 5 bytes {row5} != 00000100"

    # Verify all 11 PLT stubs via .rela.plt
    secs, _, _ = parse_elf_sections_and_syms(ap_bytes)
    rela_plt = secs[".rela.plt"]
    dynsym = secs[".dynsym"]
    dynstr = secs[".dynstr"]
    got_to_sym = {}
    for i in range(rela_plt["size"] // rela_plt["entsize"]):
        r_off, r_info, _r_add = struct.unpack_from("<QQq", ap_bytes, rela_plt["offset"] + i * rela_plt["entsize"])
        sym_idx = r_info >> 32
        nm_off = struct.unpack_from("<I", ap_bytes, dynsym["offset"] + sym_idx * dynsym["entsize"])[0]
        nm = ap_bytes[dynstr["offset"] + nm_off:ap_bytes.index(b"\x00", dynstr["offset"] + nm_off)].decode("ascii")
        got_to_sym[r_off] = nm

    plt_verified = {}
    for k, want_sym in EXPECTED_PLT_SYMS.items():
        va = AP_OFFSETS[k]
        w0, w1 = struct.unpack_from("<II", ap_bytes, v2o(va))
        immlo = (w0 >> 29) & 3
        immhi = (w0 >> 5) & 0x7FFFF
        imm = (immhi << 2) | immlo
        if imm & (1 << 20):
            imm -= (1 << 21)
        page = (va & ~0xFFF) + (imm << 12)
        got = page + ((w1 >> 10) & 0xFFF) * 8
        got_sym = got_to_sym.get(got)
        if got_sym != want_sym:
            raise RuntimeError(f"PLT {k} @ {va:#x} resolves to {got_sym}, expected {want_sym}")
        plt_verified[k] = {"va": hex(va), "got": hex(got), "symbol": got_sym}

    # Verify apply -> putback exact round-trip SHA-256 on appFw.so
    buf = bytearray(ap_bytes)
    fake_body = 0x7F00000000
    for idx, (_nm, va, is_bl, old_hex, _sym, vec_off) in enumerate(AP_HOOKS):
        relay_va = AP_RELAY_VA + idx * 16
        relay = struct.pack("<IIQ", 0x58000050, 0xD61F0200, fake_body + vec_off)
        buf[v2o(relay_va):v2o(relay_va) + 16] = relay
        br = encode_a64_branch(va, relay_va, link=is_bl)
        buf[v2o(va):v2o(va) + 4] = br
    patched_sha = hashlib.sha256(buf).hexdigest()
    assert patched_sha != sha

    # Putback: restore hooks first, then zero relay cave
    for _nm, va, _is_bl, old_hex, _sym, _vec_off in AP_HOOKS:
        buf[v2o(va):v2o(va) + 4] = bytes.fromhex(old_hex)
    buf[v2o(AP_RELAY_VA):v2o(AP_RELAY_VA) + AP_RELAY_SIZE] = b"\x00" * AP_RELAY_SIZE
    putback_sha = hashlib.sha256(buf).hexdigest()
    assert putback_sha == sha, f"appFw.so putback SHA mismatch: {putback_sha} != {sha}"

    return {
        "stock_sha256": sha,
        "patched_sha256": patched_sha,
        "putback_sha256": putback_sha,
        "round_trip_exact": True,
        "exec_tail": {"lo": hex(AP_EXEC_TAIL_LO), "hi": hex(AP_EXEC_TAIL_HI), "bytes": AP_EXEC_TAIL_HI - AP_EXEC_TAIL_LO},
        "relay_cave": {"lo": hex(AP_RELAY_VA), "hi": hex(AP_RELAY_VA + AP_RELAY_SIZE), "bytes": AP_RELAY_SIZE},
        "plt_verified": plt_verified,
    }


def verify_cp(cp_bytes: bytes, cp_ram: bytes | None, cp_tramp: bytes | None) -> dict:
    sha = hashlib.sha256(cp_bytes).hexdigest()
    if sha != EXPECTED_CP_SHA256:
        raise RuntimeError(f"cpapp-b.bin SHA-256 mismatch: got {sha}, expected {EXPECTED_CP_SHA256}")
    for nm, va, _is_bl, old_hex, _new_hex, _tva, _tsym in CP_HOOKS:
        off = va - CP_BASE
        got = cp_bytes[off:off + 4].hex()
        if got != old_hex:
            raise RuntimeError(f"CP hook mismatch {nm} @ {va:#x}: got {got}, expected {old_hex}")
    assert not any(cp_bytes[CP_TRAMP_VA - CP_BASE:CP_TRAMP_VA - CP_BASE + CP_TRAMP_MAX])
    assert not any(cp_bytes[CP_CAVE_VA - CP_BASE:CP_CAVE_VA - CP_BASE + CP_CAVE_MAX])
    assert not any(cp_bytes[CP_RW_VA - CP_BASE:CP_RW_VA - CP_BASE + CP_RW_LEN])

    res = {
        "stock_sha256": sha,
        "patched_sha256": None,
        "putback_sha256": None,
        "round_trip_exact": False,
        "cp_ram_sha256": EXPECTED_CP_RAM_SHA256,
        "cp_ram_len": EXPECTED_CP_RAM_LEN,
        "cp_tramp_sha256": EXPECTED_CP_TRAMP_SHA256,
        "cp_tramp_len": EXPECTED_CP_TRAMP_LEN,
    }
    if cp_ram is not None and cp_tramp is not None:
        assert len(cp_ram) == EXPECTED_CP_RAM_LEN
        assert hashlib.sha256(cp_ram).hexdigest() == EXPECTED_CP_RAM_SHA256
        assert len(cp_tramp) == EXPECTED_CP_TRAMP_LEN
        assert hashlib.sha256(cp_tramp).hexdigest() == EXPECTED_CP_TRAMP_SHA256
        buf = bytearray(cp_bytes)
        buf[CP_TRAMP_VA - CP_BASE:CP_TRAMP_VA - CP_BASE + len(cp_tramp)] = cp_tramp
        buf[CP_CAVE_VA - CP_BASE:CP_CAVE_VA - CP_BASE + len(cp_ram)] = cp_ram
        for _nm, va, _is_bl, _old_hex, new_hex, _tva, _tsym in CP_HOOKS:
            buf[va - CP_BASE:va - CP_BASE + 4] = bytes.fromhex(new_hex)
        patched_sha = hashlib.sha256(buf).hexdigest()
        for _nm, va, _is_bl, old_hex, _new_hex, _tva, _tsym in CP_HOOKS:
            buf[va - CP_BASE:va - CP_BASE + 4] = bytes.fromhex(old_hex)
        buf[CP_TRAMP_VA - CP_BASE:CP_TRAMP_VA - CP_BASE + len(cp_tramp)] = b"\x00" * len(cp_tramp)
        buf[CP_CAVE_VA - CP_BASE:CP_CAVE_VA - CP_BASE + len(cp_ram)] = b"\x00" * len(cp_ram)
        putback_sha = hashlib.sha256(buf).hexdigest()
        assert putback_sha == sha
        res["patched_sha256"] = patched_sha
        res["putback_sha256"] = putback_sha
        res["round_trip_exact"] = True
    return res


def scan_pr_c_overlaps(pr_c_dir: Path) -> dict:
    ours_write = [
        ("cp", "", CP_TRAMP_VA, CP_TRAMP_VA + CP_TRAMP_LEN, "wfm2_cp_tramp_zve1"),
        ("cp", "", CP_CAVE_VA, CP_CAVE_VA + CP_CAVE_LEN, "wfm2_cp_ram_zve1"),
        ("app", "appFw.so", AP_RELAY_VA, AP_RELAY_VA + AP_RELAY_SIZE, "wfm2_ap_relays_zve1"),
    ]
    for nm, va, _is_bl, _old, _sym, _vec in AP_HOOKS:
        ours_write.append(("app", "appFw.so", va, va + 4, f"wfm2_ap_hook_{nm}"))
    for nm, va, _is_bl, _old, _new, _tva, _tsym in CP_HOOKS:
        ours_write.append(("cp", "", va, va + 4, f"wfm2_cp_hook_{nm}"))

    undeclared = []
    declared = []
    scanned = 0
    for fn in sorted(glob.glob(str(pr_c_dir / "extensions" / "*" / "targets" / "ZV-E1_2.02.json"))):
        ext = Path(fn).parts[-3]
        if ext == "maximapple.waveform-v2":
            continue
        scanned += 1
        d = json.loads(Path(fn).read_text())
        for mod in d.get("modules", []):
            for op in mod.get("ops", []):
                if op["op"] not in ("write", "guard"):
                    continue
                sp = op.get("space", "")
                f = op.get("file", "") if sp == "app" else ""
                addr = int(op["addr"], 16)
                if op["op"] == "write":
                    ln = len(op["old"]) // 2 if "old" in op else op.get("new", {}).get("len", 0)
                else:
                    ln = len(op["bytes"]) // 2
                if ln <= 0:
                    continue
                lo, hi = addr, addr + ln
                for osp, of, olo, ohi, onm in ours_write:
                    if sp == osp and f == of and lo < ohi and olo < hi:
                        rec = {
                            "ext": ext, "op": op["op"], "space": sp, "file": f,
                            "ext_range": f"{lo:#x}..{hi:#x}", "our_item": onm,
                            "our_range": f"{olo:#x}..{ohi:#x}",
                            "overlap_bytes": min(hi, ohi) - max(lo, olo),
                        }
                        if ext in DECLARED_CONFLICTS:
                            declared.append(rec)
                        else:
                            undeclared.append(rec)
    return {
        "extensions_scanned": scanned,
        "declared_conflicts": DECLARED_CONFLICTS,
        "declared_overlaps": declared,
        "undeclared_overlaps": undeclared,
        "undeclared_overlap_count": len(undeclared),
    }


def make_alext_target() -> dict:
    return {
        "$schema": "../../../schemas/alext-target.schema.json",
        "model": "ZV-E1",
        "firmware": "2.02",
        "version_txt": VERSION_TXT,
        "core_api_min": 4,
        "modules": [
            {
                "name": "wfm2_zve1_cp_tramp_v1",
                "kind": "patchset",
                "ops": [
                    {"op": "guard", "space": "cp", "addr": "0xc0fc98", "bytes": "00" * 32},
                    {"op": "guard", "space": "cp", "addr": "0xc0fe30", "bytes": "00" * 16},
                    {"op": "guard", "space": "cp", "addr": "0xcda000", "bytes": "00" * 32},
                    {"op": "guard", "space": "cp", "addr": "0x118ff0", "bytes": "00000000"},
                    {"op": "guard", "space": "cp", "addr": "0x2f82e8", "bytes": "85f8e047"},
                    {"op": "guard", "space": "cp", "addr": "0xba901a", "bytes": "45ea0104"},
                    {"op": "guard", "space": "cp", "addr": "0x6be58c", "bytes": "99f8cd01"},
                    {"op": "guard", "space": "cp", "addr": "0x1b5952", "bytes": "0bf10a01"},
                    {"op": "guard", "space": "cp", "addr": "0x4a754a", "bytes": "25f07040"},
                    {
                        "op": "write",
                        "space": "cp",
                        "addr": "0xc0fc98",
                        "old": "00" * CP_TRAMP_LEN,
                        "new": {"resource": "wfm2-cp-tramp-zve1", "transform": "bytes", "from": 0, "len": CP_TRAMP_LEN},
                    },
                    {
                        "op": "write",
                        "space": "cp",
                        "addr": "0xcda000",
                        "old": "00" * CP_CAVE_LEN,
                        "new": {"resource": "wfm2-cp-ram-zve1", "transform": "bytes", "from": 0, "len": CP_CAVE_LEN},
                    },
                ],
            },
            {
                "name": "wfm2_zve1_ap_guard_v1",
                "kind": "patchset",
                "ops": [
                    {"op": "guard", "space": "app", "file": "appFw.so", "addr": "0x33cf744", "bytes": "3f379097"},
                    {"op": "guard", "space": "app", "file": "appFw.so", "addr": "0x195fd34", "bytes": "fd7bbba9"},
                    {"op": "guard", "space": "app", "file": "appFw.so", "addr": "0x195fe0c", "bytes": "010841f9"},
                    {"op": "guard", "space": "app", "file": "appFw.so", "addr": "0x21d652c", "bytes": "0108018b"},
                    {"op": "guard", "space": "app", "file": "appFw.so", "addr": "0x3bb7d1c", "bytes": "000001"},
                    {"op": "guard", "space": "app", "file": "appFw.so", "addr": "0x4afa880", "bytes": "00" * 64},
                    {"op": "guard", "space": "app", "file": "appFw.so", "addr": "0x4afa8c0", "bytes": "00" * 48},
                ],
            },
        ],
    }


def make_bundle_spec(ap_meta: dict, ap_bin: bytes, ap_ver: dict, cp_ver: dict) -> dict:
    ap_hooks_spec = []
    for idx, (nm, va, is_bl, old_hex, sym, vec_off) in enumerate(AP_HOOKS):
        relay_va = AP_RELAY_VA + idx * 16
        new_hex = encode_a64_branch(va, relay_va, link=is_bl).hex()
        ap_hooks_spec.append({
            "name": nm,
            "va": hex(va),
            "type": "BL" if is_bl else "B",
            "old_hex": old_hex,
            "new_hex": new_hex,
            "relay_va": hex(relay_va),
            "vec_offset": hex(vec_off),
            "symbol": sym,
            "symbol_offset": ap_meta["symbols"][sym],
            "delta_bytes": relay_va - va,
        })

    cp_hooks_spec = []
    for nm, va, is_bl, old_hex, new_hex, tva, tsym in CP_HOOKS:
        cp_hooks_spec.append({
            "name": nm,
            "va": hex(va),
            "type": "BL" if is_bl else "B.W",
            "old_hex": old_hex,
            "new_hex": new_hex,
            "tramp_va": hex(tva),
            "tramp_sym": tsym,
        })

    return {
        "schema": 1,
        "design": "wfm2_zv_full_v1",
        "model": "ZV-E1",
        "firmware": "2.02",
        "version_txt": VERSION_TXT,
        "status": "OFFLINE-EMULATED ONLY — not yet tested on physical hardware",
        "mode": "LCD-only (no EVF hardware)",
        "suggested_steps": {
            "full_apply": {"step": "WA16", "level": 8916, "lib": "libJit_zv_wfm2_apply.so"},
            "full_putback": {"step": "WA17", "level": 8917, "lib": "libJit_zv_wfm2_putback.so"},
            "cp_only_existing": {"apply": "WC16", "putback": "WC17", "note": "Keep existing WC16/WC17 or upgrade to full WA16/WA17"},
        },
        "conflicts": DECLARED_CONFLICTS,
        "ram_only": True,
        "flash_writes": 0,
        "uxc_edits": 0,
        "setting_writes": 0,
        "putback_order": [
            "1. Restore 4 AP hooks in appFw.so to old_hex + ic ivau",
            "2. Restore 5 CP hooks in cpapp-b.bin to old_hex",
            "3. Zero 64 B AP relay cave (0x04afa880..0x04afa8c0) + ic ivau",
            "4. Zero 2,850 B CP payload cave (0x00cda000..0x00cdab22)",
            "5. Zero 408 B CP trampoline cave (0x00c0fc98..0x00c0fe30)",
            "6. Zero 2,048 B CP RW state (0x00118800..0x00119000, incl. flag 0x00118ff0)",
        ],
        "static_alext_note": (
            "In static alext/1 targets/ZV-E1_2.02.json, the 4 AP hooks and 5 CP hooks remain guarded (not auto-armed) "
            "because static Core API 4 records cannot mmap RWX memory for wfm2_ap_ram_zve1.bin, populate ASLR-resolved "
            "g_wfm2_ap_env pointers, or run the one-shot CP mmu_map unlock transition before branching. "
            "Full armed hooks are for runtime RAM-only libJit_zv_wfm2_{apply,putback}.so (WA16/WA17)."
        ),
        "ap": {
            "appfw_sha256": ap_ver["stock_sha256"],
            "appfw_patched_sha256": ap_ver["patched_sha256"],
            "appfw_putback_sha256": ap_ver["putback_sha256"],
            "bin": "wfm2_ap_ram_zve1.bin",
            "bin_bytes": len(ap_bin),
            "bin_sha256": hashlib.sha256(ap_bin).hexdigest(),
            "text_bytes": ap_meta["text_bytes"],
            "rodata_bytes": ap_meta["rodata_bytes"],
            "bss_bytes": ap_meta["bss_bytes"],
            "total_memsz": ap_meta["total_memsz"],
            "mmap_size": (ap_meta["total_memsz"] + 0xFFF) & ~0xFFF,
            "env_offset": hex(ap_meta["env_offset"]),
            "env_size": "0x88",
            "env_magic": "0x31454657",
            "env_version": 1,
            "state_offset": hex(ap_meta["state_offset"]),
            "exec_tail": {"lo": hex(AP_EXEC_TAIL_LO), "hi": hex(AP_EXEC_TAIL_HI), "bytes": AP_EXEC_TAIL_HI - AP_EXEC_TAIL_LO},
            "relay_cave": {"lo": hex(AP_RELAY_VA), "hi": hex(AP_RELAY_VA + AP_RELAY_SIZE), "bytes": AP_RELAY_SIZE, "margin_bytes": AP_RELAY_MARGIN_HI - (AP_RELAY_VA + AP_RELAY_SIZE)},
            "relay_encoding": {"ldr_x16_pc_8": "0x58000050", "br_x16": "0xd61f0200", "target": "u64le(body_base + vec_offset)"},
            "appfw_offsets": {k: hex(v) for k, v in AP_OFFSETS.items()},
            "lcd_table_guard": {"ptr_slot": hex(AP_LCD_TABLE_PTR_SLOT), "table_base": hex(AP_LCD_TABLE_BASE), "row5_addr": hex(AP_LCD_ROW5_ADDR), "row5_stock_hex": "00000100"},
            "hooks": ap_hooks_spec,
        },
        "cp": {
            "cpapp_b_sha256": cp_ver["stock_sha256"],
            "cpapp_b_patched_sha256": cp_ver["patched_sha256"],
            "cpapp_b_putback_sha256": cp_ver["putback_sha256"],
            "ram_bin": "wfm2_cp_ram_zve1.bin",
            "ram_bytes": EXPECTED_CP_RAM_LEN,
            "ram_sha256": EXPECTED_CP_RAM_SHA256,
            "ram_load_va": hex(CP_CAVE_VA),
            "ram_max_bytes": CP_CAVE_MAX,
            "tramp_bin": "wfm2_cp_tramp_zve1.bin",
            "tramp_bytes": EXPECTED_CP_TRAMP_LEN,
            "tramp_sha256": EXPECTED_CP_TRAMP_SHA256,
            "tramp_load_va": hex(CP_TRAMP_VA),
            "tramp_max_bytes": CP_TRAMP_MAX,
            "rw_state_va": hex(CP_RW_VA),
            "rw_state_bytes": CP_RW_LEN,
            "unlock_flag_va": hex(CP_UNLOCK_FLAG_VA),
            "mmu_ctx_va": hex(CP_MMU_CTX_VA),
            "mmu_map_va": hex(CP_MMU_MAP_VA),
            "hooks": cp_hooks_spec,
        },
    }


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--src-dir", type=Path, default=Path(__file__).resolve().parent.parent / "src")
    ap.add_argument("--fw-dir", type=Path, default=None, help="Directory containing appFw.so and cpapp-b.bin (searched recursively)")
    ap.add_argument("--appfw-so", type=Path, default=None)
    ap.add_argument("--cpapp-b", type=Path, default=None)
    ap.add_argument("--cp-ram-bin", type=Path, default=None)
    ap.add_argument("--cp-tramp-bin", type=Path, default=None)
    ap.add_argument("--pr-c-dir", type=Path, default=None, help="Optional pr_c repo root for ZV-E1 overlap scan")
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--zig", type=str, default=None)
    args = ap.parse_args()

    out_dir: Path = args.out
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "targets").mkdir(parents=True, exist_ok=True)

    appfw_path = args.appfw_so
    cpapp_path = args.cpapp_b
    if args.fw_dir is not None:
        if appfw_path is None:
            hits = list(args.fw_dir.rglob("appFw.so"))
            if hits:
                appfw_path = hits[0]
        if cpapp_path is None:
            hits = list(args.fw_dir.rglob("cpapp-b.bin"))
            if hits:
                cpapp_path = hits[0]

    zig = find_zig(args.zig)

    # 1. Deterministic double build of wfm2_ap_ram_zve1.bin
    ap_bin_1, ap_meta, _ = compile_ap_once(args.src_dir, zig)
    ap_bin_2, _, _ = compile_ap_once(args.src_dir, zig)
    if ap_bin_1 != ap_bin_2:
        raise RuntimeError("Non-deterministic build: run 1 != run 2")
    ap_bin_sha = hashlib.sha256(ap_bin_1).hexdigest()
    (out_dir / "wfm2_ap_ram_zve1.bin").write_bytes(ap_bin_1)

    # 2. Verify stock appFw.so & cpapp-b.bin + exact round-trip SHA-256
    if appfw_path is None or not appfw_path.exists():
        raise RuntimeError("appFw.so not found; pass --appfw-so or --fw-dir")
    if cpapp_path is None or not cpapp_path.exists():
        raise RuntimeError("cpapp-b.bin not found; pass --cpapp-b or --fw-dir")
    ap_ver = verify_appfw(appfw_path.read_bytes())

    cp_ram_bytes = args.cp_ram_bin.read_bytes() if args.cp_ram_bin and args.cp_ram_bin.exists() else None
    cp_tramp_bytes = args.cp_tramp_bin.read_bytes() if args.cp_tramp_bin and args.cp_tramp_bin.exists() else None
    if cp_ram_bytes is None and args.pr_c_dir is not None:
        cand = args.pr_c_dir / "extensions" / "maximapple.waveform-v2" / "resources" / "wfm2_cp_ram_zve1.bin"
        if cand.exists():
            cp_ram_bytes = cand.read_bytes()
    if cp_tramp_bytes is None and args.pr_c_dir is not None:
        cand = args.pr_c_dir / "extensions" / "maximapple.waveform-v2" / "resources" / "wfm2_cp_tramp_zve1.bin"
        if cand.exists():
            cp_tramp_bytes = cand.read_bytes()
    cp_ver = verify_cp(cpapp_path.read_bytes(), cp_ram_bytes, cp_tramp_bytes)

    # 3. Overlap scan against pr_c ZV-E1_2.02 targets
    overlaps = scan_pr_c_overlaps(args.pr_c_dir) if args.pr_c_dir is not None else None
    if overlaps is not None and overlaps["undeclared_overlap_count"] != 0:
        raise RuntimeError(f"Undeclared pr_c overlaps found: {overlaps['undeclared_overlaps']}")

    # 4. Write targets/ZV-E1_2.02.json and zve1_wfm2_ap_bundle_spec.json
    target_doc = make_alext_target()
    (out_dir / "targets" / "ZV-E1_2.02.json").write_text(json.dumps(target_doc, indent=2) + "\n", encoding="utf-8")

    spec_doc = make_bundle_spec(ap_meta, ap_bin_1, ap_ver, cp_ver)
    (out_dir / "zve1_wfm2_ap_bundle_spec.json").write_text(json.dumps(spec_doc, indent=2) + "\n", encoding="utf-8")

    manifest = {
        "schema": 1,
        "id": "maximapple.waveform-v2",
        "model": "ZV-E1",
        "firmware": "2.02",
        "version_txt": VERSION_TXT,
        "status": "OFFLINE-EMULATED ONLY — not yet tested on physical hardware",
        "mode": "LCD-only (no EVF hardware)",
        "deterministic_rebuild": True,
        "conflicts": DECLARED_CONFLICTS,
        "ap_bin": {
            "file": "wfm2_ap_ram_zve1.bin",
            "bytes": len(ap_bin_1),
            "sha256": ap_bin_sha,
            **ap_meta,
        },
        "appfw_verification": ap_ver,
        "cp_verification": cp_ver,
        "a7cii_comparison": A7CII_REF_MAP,
        "pr_c_overlap_scan": overlaps,
    }
    (out_dir / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")

    print(f"Built ZV-E1 2.02 wfm2_ap_ram_zve1.bin: {len(ap_bin_1)} B + {ap_meta['bss_bytes']} B bss (sha256 {ap_bin_sha})")
    print(f"  deterministic rebuild: OK (2/2 identical)")
    print(f"  LSE atomics in .text ({ap_meta['text_insn_count']} insns): 0")
    print(f"  appFw.so round-trip: {ap_ver['round_trip_exact']} (stock {ap_ver['stock_sha256'][:16]} / patched {ap_ver['patched_sha256'][:16]} / putback {ap_ver['putback_sha256'][:16]})")
    print(f"  cpapp-b.bin round-trip: {cp_ver['round_trip_exact']} (stock {cp_ver['stock_sha256'][:16]})")
    print(f"  PLTs verified: {len(ap_ver['plt_verified'])}/11")
    if overlaps is not None:
        print(f"  pr_c ZV-E1 overlap scan: {overlaps['extensions_scanned']} exts, undeclared={overlaps['undeclared_overlap_count']}, declared={len(overlaps['declared_overlaps'])}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
