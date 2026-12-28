#!/usr/bin/env python3
"""Deterministic builder & dual-ASLR Unicorn AArch64 verifier for Waveform V2 AP
overlays on ILCE-1M2 (4.00), ILCE-9M3 (4.00), and ZV-E10M2 (1.02).

Status: OFFLINE-EMULATED ONLY — not yet tested on physical hardware.

Zero hardcoded local paths: pass --fw-root, --ext-dir, and optional --zig.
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

WFM2_MAGIC = 0x334D4657
WFM2_IPC_MAGIC = 0x4F4D4657
WFM2_IPC_XOR = 0x5A
WFM2_IPC_SRC = 0x80020002
WFM2_IPC_Q = 0x90030001
WFM2_FLAG_VALID = 0x01
WFM2_FLAG_CLIP_HI = 0x02
WFM2_FLAG_CRUSH_LO = 0x04
WFM2_TOTAL_RECTS = 2938
WFM2_SPRITE_STAMP = 0x0B7A0B7A

LSE_PREFIXES = ("ldadd", "ldclr", "ldeor", "ldset", "ldsmax", "ldsmin", "ldumax", "ldumin", "swp", "cas")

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

BODIES = [
    {
        "key": "a1m2_400",
        "tag": "a1m2",
        "model": "ILCE-1M2",
        "firmware": "4.00",
        "version_txt": "34023_06.2025100701",
        "appfw_sha256": "d04cc70b41382a147ef5c67d7e86ba706d66526aee17619767b07cbb416b77ca",
        "has_evf": True,
        "exec_tail_lo": 0x04D0D8A5,
        "exec_tail_hi": 0x04D0E780,
        "relay_va": 0x04D0D8B0,
        "lcd_disp_fn": 0x01F8F260,
        "lcd_table_slot": 0x0567F0C0,
        "lcd_table_base": 0x03D4EB18,
        "lcd_row5_addr": 0x03D4EB2C,
        "evf_table_slot": 0x056B0028,
        "evf_table_base": 0x03D48960,
        "evf_row6_addr": 0x03D48978,
        "hooks": [
            ("on_notify", 0x031A777C, True,  "dddc8e97", "wfm2_ap_on_notify",       0x00),
            ("setup",     0x016CFB10, False, "fd7bbba9", "wfm2_ap_setup_entry",     0x04),
            ("update",    0x016CFBE8, False, "010841f9", "wfm2_ap_update_entry",    0x08),
            ("lcd_disp",  0x01F8F2B4, False, "0108018b", "wfm2_lcd_hist_disp_hook", 0x0C),
            ("evf_disp",  0x01F7E9B0, False, "01c8218b", "wfm2_evf_hist_disp_hook", 0x14),
        ],
        "offsets": {
            "plt_memcpy":         0x0155EAF0,
            "plt_init_sprite":    0x0155F930,
            "plt_vec2_init":      0x0155FAF0,
            "plt_set_rect_pos":   0x0155FB80,
            "plt_set_rect_size":  0x01560D20,
            "plt_ccolor_init":    0x0155F5B0,
            "plt_set_rect_color": 0x0155F310,
            "plt_osal_alloc":     0x01561680,
            "plt_osal_send":      0x01560120,
            "plt_osal_free":      0x01561990,
            "plt_osal_set_src":   0x0155ED00,
            "native_setup_cont":  0x016CFB14,
            "native_update_cont": 0x016CFBEC,
            "direction_ptr":      0x07A23780,
            "mapping_ptr":        0x07933640,
        },
        "module_name": "wfm2_a1m2_ap_guard_v1",
    },
    {
        "key": "a9m3_400",
        "tag": "a9m3",
        "model": "ILCE-9M3",
        "firmware": "4.00",
        "version_txt": "32005_07.2025101101",
        "appfw_sha256": "81a40044a4a2f5ec498a3666d0ba4c1a9256d9ec9fa4cceb08227e42ea6d211d",
        "has_evf": True,
        "exec_tail_lo": 0x04978D7D,
        "exec_tail_hi": 0x04979158,
        "relay_va": 0x04978D80,
        "lcd_disp_fn": 0x021BD908,
        "lcd_table_slot": 0x05480EC8,
        "lcd_table_base": 0x03AB10B8,
        "lcd_row5_addr": 0x03AB10CC,
        "evf_table_slot": 0x054AF2D0,
        "evf_table_base": 0x03AAB2E0,
        "evf_row6_addr": 0x03AAB2F8,
        "hooks": [
            ("on_notify", 0x032F00AC, True,  "212c9397", "wfm2_ap_on_notify",       0x00),
            ("setup",     0x0194AE40, False, "fd7bbba9", "wfm2_ap_setup_entry",     0x04),
            ("update",    0x0194AF18, False, "010841f9", "wfm2_ap_update_entry",    0x08),
            ("lcd_disp",  0x021BD95C, False, "0108018b", "wfm2_lcd_hist_disp_hook", 0x0C),
            ("evf_disp",  0x021ACF40, False, "01c8218b", "wfm2_evf_hist_disp_hook", 0x14),
        ],
        "offsets": {
            "plt_memcpy":         0x017BB130,
            "plt_init_sprite":    0x017BBF80,
            "plt_vec2_init":      0x017BC140,
            "plt_set_rect_pos":   0x017BC1D0,
            "plt_set_rect_size":  0x017BD390,
            "plt_ccolor_init":    0x017BBBF0,
            "plt_set_rect_color": 0x017BB950,
            "plt_osal_alloc":     0x017BDCB0,
            "plt_osal_send":      0x017BC780,
            "plt_osal_free":      0x017BDFC0,
            "plt_osal_set_src":   0x017BB340,
            "native_setup_cont":  0x0194AE44,
            "native_update_cont": 0x0194AF1C,
            "direction_ptr":      0x07C6AE20,
            "mapping_ptr":        0x07B89538,
        },
        "module_name": "wfm2_a9m3_ap_guard_v1",
    },
    {
        "key": "zve10m2_102",
        "tag": "zve10m2",
        "model": "ZV-E10M2",
        "firmware": "1.02",
        "version_txt": "33002_03.2025101101",
        "appfw_sha256": "bf000e13f33109cfd09152777480de196bc6dd7a25c8d2e9d5c3e6829dc23d92",
        "has_evf": False,
        "exec_tail_lo": 0x046374C8,
        "exec_tail_hi": 0x046384B8,
        "relay_va": 0x046374D0,
        "lcd_disp_fn": 0x01FE8180,
        "lcd_table_slot": 0x050A99B0,
        "lcd_table_base": 0x03884AA0,
        "lcd_row5_addr": 0x03884AB4,
        "evf_table_slot": None,
        "evf_table_base": None,
        "evf_row6_addr": None,
        "hooks": [
            ("on_notify", 0x03107090, True,  "d8209497", "wfm2_ap_on_notify",       0x00),
            ("setup",     0x0179EFEC, False, "fd7bbba9", "wfm2_ap_setup_entry",     0x04),
            ("update",    0x0179F0C4, False, "010841f9", "wfm2_ap_update_entry",    0x08),
            ("lcd_disp",  0x01FE81D4, False, "0108018b", "wfm2_lcd_hist_disp_hook", 0x0C),
        ],
        "offsets": {
            "plt_memcpy":         0x0160F3F0,
            "plt_init_sprite":    0x016101A0,
            "plt_vec2_init":      0x01610330,
            "plt_set_rect_pos":   0x016103B0,
            "plt_set_rect_size":  0x016114A0,
            "plt_ccolor_init":    0x0160FE30,
            "plt_set_rect_color": 0x0160FBA0,
            "plt_osal_alloc":     0x01611D80,
            "plt_osal_send":      0x01610940,
            "plt_osal_free":      0x01612030,
            "plt_osal_set_src":   0x0160F5F0,
            "native_setup_cont":  0x0179EFF0,
            "native_update_cont": 0x0179F0C8,
            "direction_ptr":      0x0A06B660,
            "mapping_ptr":        0x09F7DA10,
        },
        "module_name": "wfm2_e10m2_ap_guard_v1",
    },
]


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


def extract_flat_image(data: bytes, secs: dict) -> tuple[bytes, int]:
    alloc = [(nm, s) for nm, s in secs.items() if (s["flags"] & 0x2) and s["size"] > 0 and s["type"] != 8]
    end_va = max(s["addr"] + s["size"] for _, s in alloc)
    buf = bytearray(end_va)
    for nm, s in alloc:
        off = s["addr"]
        buf[off:off + s["size"]] = data[s["offset"]:s["offset"] + s["size"]]
    bss_end = max((s["addr"] + s["size"] for _, s in secs.items() if (s["flags"] & 0x2) and s["size"] > 0), default=end_va)
    return bytes(buf), bss_end - end_va


def encode_a64_branch(src_va: int, dst_va: int, link: bool) -> bytes:
    delta = dst_va - src_va
    if (delta & 3) or delta < -(1 << 27) or delta >= (1 << 27):
        raise ValueError(f"AArch64 branch out of range: {src_va:#x} -> {dst_va:#x} (delta {delta:#x})")
    imm26 = (delta >> 2) & 0x03FFFFFF
    return struct.pack("<I", (0x94000000 if link else 0x14000000) | imm26)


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


def compile_ap_once(ext_dir: Path, has_evf: bool, zig: list[str]) -> tuple[bytes, dict]:
    zve1_src = ext_dir / "src" / "zve1_ap"
    hooks_s = ext_dir / "src" / "ap_hooks" / "wfm2_ap_ram_hooks_dual.S"
    with tempfile.TemporaryDirectory(prefix="wfm2_ap_") as td:
        tmp = Path(td)
        ap_ld = tmp / "wfm2_ap.ld"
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
        ap_elf = tmp / "wfm2_ap.elf"
        run_cmd(zig + [
            "cc", "-target", "aarch64-freestanding-none", "-mcpu=cortex_a53",
            "-mno-outline-atomics", "-mstrict-align",
            "-Os", "-g", "-fPIC",
            "-fno-unwind-tables", "-fno-asynchronous-unwind-tables", "-fno-jump-tables",
            "-ffunction-sections", "-fdata-sections", "-Wall", "-Wextra", "-Werror",
            f"-DHAS_EVF={1 if has_evf else 0}",
            "-I", str(zve1_src), "-nostdlib",
            "-Wl,--gc-sections", "-Wl,--build-id=none",
            "-Wl,-u,wfm2_entry_vec",
            "-Wl,-T," + str(ap_ld),
            str(zve1_src / "wfm2_ap_ram_zve1.c"),
            str(hooks_s),
            "-o", str(ap_elf),
        ])
        elf_bytes = ap_elf.read_bytes()
        secs, syms, undefs = parse_elf_sections_and_syms(elf_bytes)
        if undefs:
            raise RuntimeError(f"AP undefined symbols: {undefs}")
        for bad_sec in (".got", ".got.plt", ".rela.dyn", ".rela.plt"):
            if bad_sec in secs and secs[bad_sec]["size"] > 0:
                raise RuntimeError(f"AP image contains forbidden section {bad_sec}")
        ap_bin, bss_sz = extract_flat_image(elf_bytes, secs)
        text_sz = secs[".text"]["size"]
        ins_cnt = check_a64_no_lse(ap_bin, text_sz)
        meta = {
            "text_bytes": text_sz,
            "rodata_bytes": secs[".rodata"]["size"],
            "bss_bytes": bss_sz,
            "total_memsz": syms["__wfm2_end"],
            "mmap_size": (syms["__wfm2_end"] + 0xFFF) & ~0xFFF,
            "env_offset": syms["g_wfm2_ap_env"],
            "state_offset": syms["g_wfm2_ap_state"],
            "text_insn_count": ins_cnt,
        }
        return ap_bin, meta


def make_v2o(ap_bytes: bytes, tail_lo: int, tail_hi: int):
    e_phoff = struct.unpack_from("<Q", ap_bytes, 32)[0]
    e_phentsize, e_phnum = struct.unpack_from("<HH", ap_bytes, 54)
    segs = [struct.unpack_from("<IIQQQQQQ", ap_bytes, e_phoff + k * e_phentsize) for k in range(e_phnum)]

    def v2o(va: int) -> int:
        if tail_lo <= va < tail_hi:
            return va
        for pt, _fl, off, v, _p, fsz, _msz, _al in segs:
            if pt == 1 and v <= va < v + fsz:
                return off + (va - v)
        raise RuntimeError(f"AP VA {va:#x} unmapped")

    return segs, v2o


def verify_appfw_and_roundtrip(spec: dict, ap_bytes: bytes) -> dict:
    sha = hashlib.sha256(ap_bytes).hexdigest()
    assert sha == spec["appfw_sha256"], f"{spec['key']} appFw.so SHA mismatch: {sha}"
    segs, v2o = make_v2o(ap_bytes, spec["exec_tail_lo"], spec["exec_tail_hi"])

    loads = [s for s in segs if s[0] == 1]
    assert loads[0][2] + loads[0][5] == spec["exec_tail_lo"]
    assert loads[1][2] == spec["exec_tail_hi"]
    relay_va = spec["relay_va"]
    relay_sz = len(spec["hooks"]) * 16
    assert spec["exec_tail_lo"] <= relay_va and relay_va + relay_sz <= spec["exec_tail_hi"]
    assert not any(ap_bytes[spec["exec_tail_lo"]:spec["exec_tail_hi"]])

    for nm, va, is_bl, old_hex, _sym, _voff in spec["hooks"]:
        got = ap_bytes[v2o(va):v2o(va) + 4].hex()
        assert got == old_hex, f"{spec['key']} {nm} @ {va:#x}: {got} != {old_hex}"
        delta = relay_va - va
        assert -(1 << 27) <= delta < (1 << 27)

    lcd_slot_val = struct.unpack_from("<Q", ap_bytes, v2o(spec["lcd_table_slot"]))[0]
    assert lcd_slot_val == spec["lcd_table_base"]
    assert ap_bytes[v2o(spec["lcd_row5_addr"]):v2o(spec["lcd_row5_addr"]) + 4].hex() == "00000100"
    if spec["has_evf"]:
        evf_slot_val = struct.unpack_from("<Q", ap_bytes, v2o(spec["evf_table_slot"]))[0]
        assert evf_slot_val == spec["evf_table_base"]
        assert ap_bytes[v2o(spec["evf_row6_addr"]):v2o(spec["evf_row6_addr"]) + 4].hex() == "00000100"

    secs, _, _ = parse_elf_sections_and_syms(ap_bytes)
    rela_plt, dynsym, dynstr = secs[".rela.plt"], secs[".dynsym"], secs[".dynstr"]
    got_to_sym = {}
    for i in range(rela_plt["size"] // rela_plt["entsize"]):
        r_off, r_info, _ = struct.unpack_from("<QQq", ap_bytes, rela_plt["offset"] + i * rela_plt["entsize"])
        sym_idx = r_info >> 32
        nm_off = struct.unpack_from("<I", ap_bytes, dynsym["offset"] + sym_idx * dynsym["entsize"])[0]
        nm = ap_bytes[dynstr["offset"] + nm_off:ap_bytes.index(b"\x00", dynstr["offset"] + nm_off)].decode("ascii")
        got_to_sym[r_off] = nm
    for k, want in EXPECTED_PLT_SYMS.items():
        va = spec["offsets"][k]
        w0, w1 = struct.unpack_from("<II", ap_bytes, v2o(va))
        immlo = (w0 >> 29) & 3
        immhi = (w0 >> 5) & 0x7FFFF
        imm = (immhi << 2) | immlo
        if imm & (1 << 20):
            imm -= (1 << 21)
        got = ((va & ~0xFFF) + (imm << 12)) + ((w1 >> 10) & 0xFFF) * 8
        assert got_to_sym.get(got) == want, f"{spec['key']} PLT {k}: {got_to_sym.get(got)} != {want}"

    buf = bytearray(ap_bytes)
    fake_body = 0x7F00000000
    for idx, (_nm, va, is_bl, _old, _sym, voff) in enumerate(spec["hooks"]):
        rva = relay_va + idx * 16
        buf[v2o(rva):v2o(rva) + 16] = struct.pack("<IIQ", 0x58000050, 0xD61F0200, fake_body + voff)
        buf[v2o(va):v2o(va) + 4] = encode_a64_branch(va, rva, link=is_bl)
    patched_sha = hashlib.sha256(buf).hexdigest()
    assert patched_sha != sha
    for _nm, va, _is_bl, old_hex, _sym, _voff in spec["hooks"]:
        buf[v2o(va):v2o(va) + 4] = bytes.fromhex(old_hex)
    buf[v2o(relay_va):v2o(relay_va) + relay_sz] = b"\x00" * relay_sz
    assert hashlib.sha256(buf).hexdigest() == sha
    return {"stock_sha256": sha, "patched_sha256": patched_sha, "relay_size": relay_sz, "plt_verified": len(EXPECTED_PLT_SYMS)}


def _make_wfm3_pkt(seq: int, aspect_id: int = 0, orient: int = 0, clip: bool = True, crush: bool = True,
                   magic: int = WFM2_MAGIC, pkt_len: int = 0x040A, mode: int = 0) -> bytes:
    pkt = bytearray(0x40A)
    struct.pack_into("<HH", pkt, 4, pkt_len, 0)
    struct.pack_into("<H", pkt, 8, mode)
    for i in range(128):
        struct.pack_into("<H", pkt, 0x0A + i * 2, (i * 5) & 0xFFFF)
    flags = WFM2_FLAG_VALID | (WFM2_FLAG_CLIP_HI if clip else 0) | (WFM2_FLAG_CRUSH_LO if crush else 0)
    wf = bytearray(748)
    struct.pack_into("<IHBBBBBBBBBB", wf, 0, magic, seq, 48, 89, flags, 30, 0, 48, 100, 0, aspect_id, orient)
    if clip:
        wf[0x10] = 0x03
        wf[0x15] = 0x80
    if crush:
        wf[0x16] = 0x05
    for c in range(48):
        target_bin = (c * 88) // 47
        bits = 0
        pos = 0
        for b in range(89):
            if b == target_bin:
                for _ in range(30):
                    bits |= (1 << pos)
                    pos += 1
            pos += 1
        for j in range(15):
            wf[0x1C + c * 15 + j] = (bits >> (j * 8)) & 0xFF
    pkt[0x10A:0x10A + 748] = wf
    return bytes(pkt)


def run_ap_unicorn(spec: dict, ap_img: bytes, ap_bin: bytes, meta: dict, aslr_base: int) -> int:
    from unicorn import Uc, UC_ARCH_ARM64, UC_MODE_ARM, UC_HOOK_CODE
    from unicorn import arm64_const as A64

    _, v2o = make_v2o(ap_img, spec["exec_tail_lo"], spec["exec_tail_hi"])
    mu = Uc(UC_ARCH_ARM64, UC_MODE_ARM)
    body_base = aslr_base + 0x40000000
    mu.mem_map(body_base, meta["mmap_size"])
    mu.mem_write(body_base, ap_bin)
    mapped = set()

    def ensure_pg(va: int):
        pg = va & ~0xFFF
        if pg not in mapped:
            mu.mem_map(pg, 0x1000)
            mapped.add(pg)

    def copy_from_appfw(va: int, sz: int):
        for pg in range(va & ~0xFFF, (va + sz + 0xFFF) & ~0xFFF, 0x1000):
            ensure_pg(aslr_base + pg)
            off = v2o(pg)
            mu.mem_write(aslr_base + pg, ap_img[off:off + 0x1000])

    for _nm, va, _is_bl, _old, _sym, _voff in spec["hooks"]:
        copy_from_appfw(va, 0x100)
    copy_from_appfw(spec["relay_va"], len(spec["hooks"]) * 16)
    copy_from_appfw(spec["lcd_disp_fn"], 0x80)
    copy_from_appfw(spec["lcd_table_base"], 0x40)
    if spec["has_evf"]:
        copy_from_appfw(spec["evf_table_base"], 0x40)

    offs = spec["offsets"]
    dir_va = aslr_base + offs["direction_ptr"]
    map_va = aslr_base + offs["mapping_ptr"]
    ensure_pg(dir_va)
    ensure_pg(map_va)
    mu.mem_write(dir_va, struct.pack("<I", 0))
    mu.mem_write(map_va, struct.pack("<I", 0))

    stub_base = aslr_base + 0x60000000
    mu.mem_map(stub_base, 0x00100000)
    stack_top = stub_base + 0x000F0000
    stop_va = stub_base + 0x00000100
    mu.mem_write(stop_va, struct.pack("<I", 0xD65F03C0))

    hook_map = {}
    for idx, (nm, va, is_bl, old_hex, _sym, voff) in enumerate(spec["hooks"]):
        rva = spec["relay_va"] + idx * 16
        assert bytes(mu.mem_read(aslr_base + va, 4)) == bytes.fromhex(old_hex)
        mu.mem_write(aslr_base + rva, struct.pack("<IIQ", 0x58000050, 0xD61F0200, body_base + voff))
        mu.mem_write(aslr_base + va, encode_a64_branch(va, rva, link=is_bl))
        hook_map[nm] = aslr_base + va

    plt_names = [k for k in offs if k.startswith("plt_")]
    plt_stubs = {}
    calls = {"rects": {}, "init_sprite": [], "osal_msgs": [], "vh_size": None, "icon_mode": [], "setup_cont": 0, "update_cont": 0}
    records_buf = stub_base + 0x00020000
    osal_msg_buf = stub_base + 0x00030000

    for i, nm in enumerate(plt_names):
        sva = stub_base + 0x1000 + i * 16
        mu.mem_write(sva, struct.pack("<I", 0xD65F03C0))
        plt_stubs[nm] = sva

        def make_cb(name: str):
            def cb(uc, _addr, _size, _ud):
                x0 = uc.reg_read(A64.UC_ARM64_REG_X0)
                x1 = uc.reg_read(A64.UC_ARM64_REG_X1)
                x2 = uc.reg_read(A64.UC_ARM64_REG_X2)
                x3 = uc.reg_read(A64.UC_ARM64_REG_X3)
                x4 = uc.reg_read(A64.UC_ARM64_REG_X4)
                if name == "plt_memcpy":
                    if x2 > 0:
                        uc.mem_write(x0, bytes(uc.mem_read(x1, x2)))
                elif name == "plt_init_sprite":
                    uc.mem_write(x1 + 0xD0, struct.pack("<Q", records_buf))
                    uc.mem_write(x1 + 0xD8, struct.pack("<I", (x2 << 16) | x2))
                    calls["init_sprite"].append(x2 & 0xFFFF)
                elif name == "plt_vec2_init":
                    s0 = struct.unpack("<f", struct.pack("<I", uc.reg_read(A64.UC_ARM64_REG_S0)))[0]
                    s1 = struct.unpack("<f", struct.pack("<I", uc.reg_read(A64.UC_ARM64_REG_S1)))[0]
                    uc.mem_write(x0, struct.pack("<ff", s0, s1))
                elif name == "plt_set_rect_pos":
                    px, py = struct.unpack("<ff", uc.mem_read(x2, 8))
                    r = calls["rects"].setdefault(x1 & 0xFFFF, [0, 0, 0, 0, 0])
                    r[0], r[1] = px, py
                elif name == "plt_set_rect_size":
                    sw = struct.unpack("<f", struct.pack("<I", uc.reg_read(A64.UC_ARM64_REG_S0)))[0]
                    sh = struct.unpack("<f", struct.pack("<I", uc.reg_read(A64.UC_ARM64_REG_S1)))[0]
                    r = calls["rects"].setdefault(x1 & 0xFFFF, [0, 0, 0, 0, 0])
                    r[2], r[3] = sw, sh
                elif name == "plt_ccolor_init":
                    rgba = (x1 & 0xFF) | ((x2 & 0xFF) << 8) | ((x3 & 0xFF) << 16) | ((x4 & 0xFF) << 24)
                    uc.mem_write(x0, struct.pack("<Q", rgba))
                elif name == "plt_set_rect_color":
                    col = struct.unpack("<Q", uc.mem_read(x2, 8))[0]
                    r = calls["rects"].setdefault(x1 & 0xFFFF, [0, 0, 0, 0, 0])
                    r[4] = col
                elif name == "plt_osal_alloc":
                    uc.mem_write(x1, struct.pack("<Q", osal_msg_buf))
                    uc.reg_write(A64.UC_ARM64_REG_X0, 0)
                elif name == "plt_osal_set_src":
                    uc.mem_write(osal_msg_buf + 0x20, struct.pack("<I", x1 & 0xFFFFFFFF))
                elif name == "plt_osal_send":
                    src = struct.unpack("<I", uc.mem_read(osal_msg_buf + 0x20, 4))[0]
                    calls["osal_msgs"].append((x0 & 0xFFFFFFFF, src, bytes(uc.mem_read(x1, 12))))
                    uc.reg_write(A64.UC_ARM64_REG_X0, 0)
                elif name == "plt_osal_free":
                    uc.reg_write(A64.UC_ARM64_REG_X0, 0)
                uc.reg_write(A64.UC_ARM64_REG_PC, uc.reg_read(A64.UC_ARM64_REG_LR))
            return cb

        mu.hook_add(UC_HOOK_CODE, make_cb(nm), begin=sva, end=sva + 4)

    def on_setup_cont(uc, _addr, _size, _ud):
        calls["setup_cont"] += 1
        sp = uc.reg_read(A64.UC_ARM64_REG_SP)
        assert (sp & 0xF) == 0 and sp < stack_top
        x29, x30 = struct.unpack("<QQ", uc.mem_read(sp, 16))
        uc.reg_write(A64.UC_ARM64_REG_X29, x29)
        uc.reg_write(A64.UC_ARM64_REG_X30, x30)
        uc.reg_write(A64.UC_ARM64_REG_SP, sp + 0x50)
        uc.reg_write(A64.UC_ARM64_REG_PC, x30)

    def on_update_cont(uc, _addr, _size, _ud):
        calls["update_cont"] += 1
        x0 = uc.reg_read(A64.UC_ARM64_REG_X0)
        want_x1 = struct.unpack("<Q", uc.mem_read(x0 + 0x210, 8))[0]
        assert uc.reg_read(A64.UC_ARM64_REG_X1) == want_x1
        uc.reg_write(A64.UC_ARM64_REG_PC, stop_va)

    ensure_pg(aslr_base + offs["native_setup_cont"])
    ensure_pg(aslr_base + offs["native_update_cont"])
    mu.hook_add(UC_HOOK_CODE, on_setup_cont, begin=aslr_base + offs["native_setup_cont"], end=aslr_base + offs["native_setup_cont"] + 4)
    mu.hook_add(UC_HOOK_CODE, on_update_cont, begin=aslr_base + offs["native_update_cont"], end=aslr_base + offs["native_update_cont"] + 4)

    env_va = body_base + meta["env_offset"]
    mu.mem_write(env_va + 0x00, struct.pack("<IIII", 0x31454657, 1, 0, 0))
    mu.mem_write(env_va + 0x10, struct.pack("<QQQQ", dir_va, map_va,
                                            aslr_base + offs["native_setup_cont"],
                                            aslr_base + offs["native_update_cont"]))
    for i, nm in enumerate(plt_names):
        mu.mem_write(env_va + 0x30 + i * 8, struct.pack("<Q", plt_stubs[nm]))

    def call_a64(entry_va: int, x0=0, x1=0, x2=0, until=None):
        mu.reg_write(A64.UC_ARM64_REG_SP, stack_top)
        mu.reg_write(A64.UC_ARM64_REG_LR, stop_va)
        mu.reg_write(A64.UC_ARM64_REG_X0, x0)
        mu.reg_write(A64.UC_ARM64_REG_X1, x1)
        mu.reg_write(A64.UC_ARM64_REG_X2, x2)
        mu.emu_start(entry_va, stop_va if until is None else until, count=2000000)
        return mu.reg_read(A64.UC_ARM64_REG_X0)

    passed = 0
    # 1. get_env
    assert call_a64(body_base + 0x10) == env_va
    passed += 1
    # 2. lcd_disp off
    mu.mem_write(env_va + 0x0C, struct.pack("<I", 0))
    assert call_a64(hook_map["lcd_disp"], aslr_base + spec["lcd_table_base"], 5) == 0
    assert call_a64(hook_map["lcd_disp"], aslr_base + spec["lcd_table_base"], 4) == 1
    assert call_a64(hook_map["lcd_disp"], aslr_base + spec["lcd_table_base"], 6) == 1
    passed += 1
    # 3. lcd_disp on
    mu.mem_write(env_va + 0x0C, struct.pack("<I", 1))
    assert call_a64(hook_map["lcd_disp"], aslr_base + spec["lcd_table_base"], 5) == 1
    assert call_a64(hook_map["lcd_disp"], aslr_base + spec["lcd_table_base"], 4) == 1
    assert call_a64(hook_map["lcd_disp"], aslr_base + spec["lcd_table_base"], 6) == 1
    passed += 1
    # 4-5. evf_disp off/on (dual LCD+EVF bodies only)
    if spec["has_evf"]:
        mu.mem_write(env_va + 0x0C, struct.pack("<I", 0))
        assert call_a64(hook_map["evf_disp"], aslr_base + spec["evf_table_base"], 6) == 0
        assert call_a64(hook_map["evf_disp"], aslr_base + spec["evf_table_base"], 5) == 1
        assert call_a64(hook_map["evf_disp"], aslr_base + spec["evf_table_base"], 7) == 1
        passed += 1
        mu.mem_write(env_va + 0x0C, struct.pack("<I", 1))
        assert call_a64(hook_map["evf_disp"], aslr_base + spec["evf_table_base"], 6) == 1
        assert call_a64(hook_map["evf_disp"], aslr_base + spec["evf_table_base"], 5) == 1
        assert call_a64(hook_map["evf_disp"], aslr_base + spec["evf_table_base"], 7) == 1
        passed += 1
    mu.mem_write(env_va + 0x0C, struct.pack("<I", 0))

    # on_notify valid / bad magic
    notify_ret = hook_map["on_notify"] + 4
    pkt_va = stub_base + 0x00040000
    dst_va = stub_base + 0x00041000
    pkt1 = _make_wfm3_pkt(seq=1, aspect_id=0, orient=0, clip=True, crush=True)
    mu.mem_write(pkt_va, pkt1)
    call_a64(hook_map["on_notify"], dst_va, pkt_va + 0x0A, 0x100, until=notify_ret)
    state_va = body_base + meta["state_offset"]
    active = struct.unpack("<I", mu.mem_read(state_va, 4))[0]
    assert (active & 0x80000000) != 0 and bytes(mu.mem_read(dst_va, 0x100)) == pkt1[0x0A:0x10A]
    passed += 1

    mu.mem_write(pkt_va, _make_wfm3_pkt(seq=2, magic=0xDEADBEEF))
    call_a64(hook_map["on_notify"], dst_va, pkt_va + 0x0A, 0x100, until=notify_ret)
    assert struct.unpack("<I", mu.mem_read(state_va, 4))[0] == 0
    passed += 1

    mu.mem_write(pkt_va, _make_wfm3_pkt(seq=3, aspect_id=0, orient=0, clip=True, crush=True))
    call_a64(hook_map["on_notify"], dst_va, pkt_va + 0x0A, 0x100, until=notify_ret)

    vh_va = stub_base + 0x00050000
    vh_icon = vh_va + 0x310
    this_data = vh_va + 0x670
    vt_vh, vt_icon, vt_data = stub_base + 0x60000, stub_base + 0x60200, stub_base + 0x60400
    for label, sva in [
        ("vh_pos", stub_base + 0x2000),
        ("vh_size", stub_base + 0x2010),
        ("icon_mode", stub_base + 0x2020),
        ("w_pos", stub_base + 0x2030),
        ("w_size", stub_base + 0x2040),
    ]:
        mu.mem_write(sva, struct.pack("<I", 0xD65F03C0))

        def mk_vcb(lb):
            def cb(uc, _a, _s, _u):
                if lb == "vh_size":
                    calls["vh_size"] = (
                        struct.unpack("<f", struct.pack("<I", uc.reg_read(A64.UC_ARM64_REG_S0)))[0],
                        struct.unpack("<f", struct.pack("<I", uc.reg_read(A64.UC_ARM64_REG_S1)))[0],
                    )
                elif lb == "icon_mode":
                    calls["icon_mode"].append(uc.reg_read(A64.UC_ARM64_REG_X1) & 0xFFFFFFFF)
                uc.reg_write(A64.UC_ARM64_REG_PC, uc.reg_read(A64.UC_ARM64_REG_LR))
            return cb

        mu.hook_add(UC_HOOK_CODE, mk_vcb(label), begin=sva, end=sva + 4)

    mu.mem_write(vt_vh + 0x40, struct.pack("<Q", stub_base + 0x2000))
    mu.mem_write(vt_vh + 0x58, struct.pack("<Q", stub_base + 0x2010))
    mu.mem_write(vt_icon + 0x30, struct.pack("<Q", stub_base + 0x2020))
    mu.mem_write(vt_data + 0x40, struct.pack("<Q", stub_base + 0x2030))
    mu.mem_write(vt_data + 0x58, struct.pack("<Q", stub_base + 0x2040))
    mu.mem_write(vh_va, struct.pack("<Q", vt_vh))
    mu.mem_write(vh_va + 0x1F0, struct.pack("<ii", 400, 300))
    mu.mem_write(vh_va + 0x208, struct.pack("<I", 5))
    mu.mem_write(vh_icon, struct.pack("<Q", vt_icon))
    mu.mem_write(vh_icon + 0x204, b"\x01")
    mu.mem_write(vh_icon + 0x214, struct.pack("<i", 1))
    mu.mem_write(this_data, struct.pack("<Q", vt_data))
    mu.mem_write(this_data + 0x1F0, struct.pack("<ii", 10, 20))
    mu.mem_write(this_data + 0x1F8, struct.pack("<ii", 134, 60))
    mu.mem_write(this_data + 0x210, struct.pack("<Q", dst_va))

    # playback bypass
    call_a64(hook_map["setup"], this_data)
    call_a64(hook_map["update"], this_data)
    assert calls["setup_cont"] == 1 and calls["update_cont"] == 1
    passed += 1

    # LiveView setup
    mu.mem_write(vh_va + 0x208, struct.pack("<I", 0))
    call_a64(hook_map["setup"], this_data)
    assert calls["init_sprite"] == [WFM2_TOTAL_RECTS]
    assert struct.unpack("<I", mu.mem_read(this_data + 0x218 + 0xD8, 4))[0] == WFM2_SPRITE_STAMP
    assert calls["vh_size"] == (217.0, 101.0) and calls["icon_mode"] == [3]
    passed += 1

    # LiveView update RLE + alerts
    calls["rects"].clear()
    call_a64(hook_map["update"], this_data)
    assert len(calls["rects"]) > 20
    assert any(r[4] == 0xFF3344FF for r in calls["rects"].values())
    assert any(r[4] == 0xFFFFDD44 for r in calls["rects"].values())
    passed += 1

    # unchanged seq noop
    calls["rects"].clear()
    call_a64(hook_map["update"], this_data)
    assert len(calls["rects"]) == 0
    passed += 1

    # orient WFMO IPC + dedup
    for d, m, exp_o, expect_send in [(1, 0, 1, True), (1, 4, 2, True), (2, 0, 2, False), (2, 4, 1, True), (0, 0, 0, True)]:
        calls["osal_msgs"].clear()
        mu.mem_write(dir_va, struct.pack("<I", d))
        mu.mem_write(map_va, struct.pack("<I", m))
        call_a64(hook_map["update"], this_data)
        if not expect_send:
            assert len(calls["osal_msgs"]) == 0
            continue
        assert len(calls["osal_msgs"]) == 1
        qid, src, pl = calls["osal_msgs"][0]
        exp_pl = struct.pack("<BBBBII", 0xE8, 1, exp_o, exp_o ^ WFM2_IPC_XOR, WFM2_IPC_MAGIC, WFM2_IPC_MAGIC ^ exp_o)
        assert qid == WFM2_IPC_Q and src == WFM2_IPC_SRC and pl == exp_pl
    passed += 1

    # aspect ratio switch
    for seq_n, aid in [(4, 2), (5, 1), (6, 3)]:
        mu.mem_write(pkt_va, _make_wfm3_pkt(seq=seq_n, aspect_id=aid, orient=0, clip=False, crush=False))
        call_a64(hook_map["on_notify"], dst_va, pkt_va + 0x0A, 0x100, until=notify_ret)
        calls["rects"].clear()
        call_a64(hook_map["update"], this_data)
        assert len(calls["rects"]) > 20
    passed += 1

    # hot toggle restore stock
    calls["icon_mode"].clear()
    mu.mem_write(env_va + 0x08, struct.pack("<I", 1))
    call_a64(hook_map["update"], this_data)
    assert calls["vh_size"] == (134.0, 60.0) and calls["icon_mode"] == [2] and calls["update_cont"] == 2
    passed += 1

    # disabled notify clears active
    mu.mem_write(pkt_va, _make_wfm3_pkt(seq=7))
    call_a64(hook_map["on_notify"], dst_va, pkt_va + 0x0A, 0x100, until=notify_ret)
    assert struct.unpack("<I", mu.mem_read(state_va, 4))[0] == 0
    passed += 1
    return passed


def check_pr_c_overlaps(ext_dir: Path, spec: dict) -> list[dict]:
    exts_root = ext_dir.parent
    relay_sz = len(spec["hooks"]) * 16
    ours = [("appFw.so", spec["relay_va"], spec["relay_va"] + relay_sz, "relay_cave")]
    for nm, va, _is_bl, _old, _sym, _voff in spec["hooks"]:
        ours.append(("appFw.so", va, va + 4, nm))
    ours.append(("appFw.so", spec["lcd_row5_addr"], spec["lcd_row5_addr"] + 3, "lcd_row5_guard"))
    if spec["has_evf"]:
        ours.append(("appFw.so", spec["evf_row6_addr"], spec["evf_row6_addr"] + 3, "evf_row6_guard"))
    ov = []
    for p in sorted(exts_root.glob(f"*/targets/{spec['model']}_{spec['firmware']}.json")):
        if p.parts[-3] == ext_dir.name:
            continue
        d = json.loads(p.read_text())
        for m in d.get("modules", []):
            for op in m.get("ops", []):
                if op.get("space") != "app" or op.get("file", "appFw.so") != "appFw.so":
                    continue
                a = int(op["addr"], 0)
                if op["op"] == "write":
                    ln = len(op["old"]) // 2 if "old" in op else op.get("new", {}).get("len", 0)
                elif op["op"] == "guard":
                    ln = len(op.get("bytes", "")) // 2
                else:
                    continue
                for _fn, olo, ohi, lbl in ours:
                    if a < ohi and olo < a + ln:
                        ov.append({"ext": p.parts[-3], "mod": m["name"], "op": op["op"], "other": f"{a:#x}..{a+ln:#x}", "ours": lbl})
    return ov


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--fw-root", type=Path, required=True)
    ap.add_argument("--ext-dir", type=Path, default=Path(__file__).resolve().parents[2])
    ap.add_argument("--zig", type=str, default=None)
    ap.add_argument("--write-resources", action="store_true")
    ap.add_argument("--update-targets", action="store_true")
    args = ap.parse_args()

    zig = find_zig(args.zig)
    ext_dir: Path = args.ext_dir.resolve()
    total_emu = 0
    for spec in BODIES:
        ap_hits = sorted(glob.glob(str(args.fw_root / spec["key"] / "**" / "appFw.so"), recursive=True))
        assert ap_hits, f"Missing appFw.so for {spec['key']}"
        ap_img = Path(ap_hits[0]).read_bytes()

        ap_bin_1, meta = compile_ap_once(ext_dir, spec["has_evf"], zig)
        ap_bin_2, _ = compile_ap_once(ext_dir, spec["has_evf"], zig)
        assert ap_bin_1 == ap_bin_2, f"{spec['key']} non-deterministic AP build!"
        ap_sha = hashlib.sha256(ap_bin_1).hexdigest()

        ver = verify_appfw_and_roundtrip(spec, ap_img)
        ov = check_pr_c_overlaps(ext_dir, spec)
        assert not ov, f"{spec['key']} overlaps: {ov}"

        p1 = run_ap_unicorn(spec, ap_img, ap_bin_1, meta, 0x0000004000000000)
        p2 = run_ap_unicorn(spec, ap_img, ap_bin_1, meta, 0x000000557A000000)
        assert p1 == p2
        total_emu += p1 + p2

        if args.write_resources:
            (ext_dir / "resources" / f"wfm2_ap_ram_{spec['tag']}.bin").write_bytes(ap_bin_1)

        if args.update_targets:
            tpath = ext_dir / "targets" / f"{spec['model']}_{spec['firmware']}.json"
            tdoc = json.loads(tpath.read_text(encoding="utf-8"))
            assert tdoc["version_txt"] == spec["version_txt"]
            ops = [
                {"op": "guard", "space": "app", "file": "appFw.so", "addr": hex(va), "bytes": old_hex}
                for _nm, va, _is_bl, old_hex, _sym, _voff in spec["hooks"]
            ]
            ops.append({"op": "guard", "space": "app", "file": "appFw.so", "addr": hex(spec["lcd_row5_addr"]), "bytes": "000001"})
            if spec["has_evf"]:
                ops.append({"op": "guard", "space": "app", "file": "appFw.so", "addr": hex(spec["evf_row6_addr"]), "bytes": "000001"})
            ops.append({"op": "guard", "space": "app", "file": "appFw.so", "addr": hex(spec["relay_va"]), "bytes": "00" * ver["relay_size"]})
            ap_mod = {"name": spec["module_name"], "kind": "patchset", "ops": ops}
            tdoc["modules"] = [m for m in tdoc["modules"] if m["name"] != spec["module_name"]] + [ap_mod]
            tpath.write_text(json.dumps(tdoc, indent=2) + "\n", encoding="utf-8")

        mode = "LCD+EVF" if spec["has_evf"] else "LCD-only"
        print(
            f"PASS  {spec['model']}_{spec['firmware']:<4s} ({mode}) | bin={len(ap_bin_1)} B + {meta['bss_bytes']} B bss "
            f"sha256={ap_sha} | relay={spec['relay_va']:#x}..{spec['relay_va']+ver['relay_size']:#x} ({ver['relay_size']} B) | "
            f"Unicorn={p1+p2}/{p1+p2} dual-ASLR | PLTs={ver['plt_verified']}/11 | overlaps=0 | det=2/2"
        )
    print(f"ALL 3/3 BODIES VERIFIED (total dual-ASLR Unicorn AArch64 checks: {total_emu}/{total_emu}) — OFFLINE-EMULATED ONLY")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
