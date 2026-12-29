#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 Maximapple

"""Repeatable builder for the pure pointer-hook Shutter Angle slot block.

Compiles `shutter_angle.c` with `zig cc` (via `AL_ZIG_PYTHON` or `sys.executable`)
for one body definition `bodies/<MODEL>-<FW>.toml`, verifies that the linked ELF
contains zero `.rela*`, `.data`, `.bss`, `.got`, or `.dynamic` sections, checks
every `ptr` hook relocation against the body's `appFw.so`, and emits `inputs.json`
for `catalogue/features/shutter-angle-slot/recipe.py`.

    python catalogue/features/shutter-angle-slot/src/shutter_angle.py build BODY --firmware DIR --out inputs.json
"""

from __future__ import annotations

import argparse
import os
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[3]
sys.path.insert(0, str(REPO / "catalogue" / "tools"))
import catalib  # noqa: E402
import records  # noqa: E402

SA_MAGIC = 0x53414C31
DATA_BYTES = 256
CFLAGS = [
    "-target", "aarch64-linux-gnu", "-Oz", "-ffreestanding", "-fno-builtin",
    "-fno-stack-protector", "-fPIE", "-fno-plt", "-ffixed-x18",
    "-mgeneral-regs-only", "-fno-asynchronous-unwind-tables",
    "-ffunction-sections", "-Wall", "-Wextra", "-Werror",
]
LINK = (
    "ENTRY(hk_ff_sync_entry)\n"
    "SECTIONS {\n"
    "  . = 0;\n"
    "  .text : { *(.text.0hdr) *(.text.0entry) *(.text.1links) *(.text*) *(.rodata*) }\n"
    "  /DISCARD/ : { *(.comment) *(.note*) *(.eh_frame*) *(.data*) *(.bss*) }\n"
    "}\n"
)

MODE_KINDS = {"modern": 0, "a7iv": 1}
FPS_KINDS = {"modern": 0, "a7iv": 1}
HOOK_ORDER = [
    ("ff_sync",   "hk_ff_sync_entry", 0x18, True),
    ("mfps_sync", "hk_mfps_sync",     None, False),
    ("sqfps_sync", "hk_sqfps_sync",   None, False),
    ("shut_dec0", "hk_shut_dec0",     None, False),
    ("shut_dec1", "hk_shut_dec1",     None, False),
    ("view_mp",   "hk_view_mp",       None, False),
]


class Refused(Exception):
    pass


def need(ok: bool, msg: str) -> None:
    if not ok:
        raise Refused(msg)


def zig() -> list[str]:
    return [os.environ.get("AL_ZIG_PYTHON", sys.executable), "-m", "ziglang", "cc"]


def load_body(path: str | Path) -> dict:
    b = catalib.load_toml(Path(path))
    need(bool(b.get("model") and b.get("firmware")), f"{path}: missing model or firmware")
    return b


def cfg_header(body: dict) -> str:
    cfg = body["config"]
    h = body["helpers"]
    v = body["view_mp"]
    need(cfg["mode_kind"] in MODE_KINDS, f"unknown mode_kind {cfg['mode_kind']}")
    need(cfg["fps_kind"] in FPS_KINDS, f"unknown fps_kind {cfg['fps_kind']}")
    lines = [
        f"/* Generated for {body['model']} {body['firmware']} by shutter_angle.py */",
        f"#define SA_MODE_KIND          {MODE_KINDS[cfg['mode_kind']]}",
        f"#define SA_FPS_KIND           {FPS_KINDS[cfg['fps_kind']]}",
        f"#define SA_KEY_CUR_SHUTTER    {cfg['key_cur_shutter']:#x}u",
    ]
    if "flex_tv_manual_val" in cfg:
        lines.append(f"#define SA_FLEX_TV_MANUAL_VAL {cfg['flex_tv_manual_val']}u")
    if "ff_attr_val" in cfg:
        lines.append(f"#define SA_FF_ATTR_VAL        {cfg['ff_attr_val']:#x}u")
    if "mfps_invalid_val" in cfg:
        lines.append(f"#define SA_MFPS_INVALID_VAL   {cfg['mfps_invalid_val']}u")
    lines += [
        f"#define OFF_GET_SYSMODE       {h['get_sysmode']:#x}UL",
        f"#define OFF_GET_EXP_MODE      {h['get_exp_mode']:#x}UL",
        f"#define OFF_GET_FLEX_TV_MANUAL {h['get_flex_tv_manual']:#x}UL",
        f"#define OFF_GET_CUR_SHUTTER   {h['get_cur_shutter']:#x}UL",
        f"#define OFF_GET_LIMIT_MODE    {h['get_limit_mode']:#x}UL",
        f"#define OFF_GET_FILE_FORMAT   {h['get_file_format']:#x}UL",
        f"#define OFF_GET_FILE_FORMAT_ATTR {h.get('get_file_format_attr', 0):#x}UL",
        f"#define OFF_GET_MOVIE_FPS_BASE {h['get_movie_fps_base']:#x}UL",
        f"#define OFF_GET_SQ_FPS        {h['get_sq_fps']:#x}UL",
        f"#define OFF_SYSMODE_IS_SQ     {h['sysmode_is_sq']:#x}UL",
        f"#define OFF_BUILD_VALID_LIST  {h['build_valid_list']:#x}UL",
        f"#define OFF_SET_SHUT_SEQ      {h['set_shut_seq']:#x}UL",
        f"#define OFF_MODEL_NOTIFY      {h['model_notify']:#x}UL",
        f"#define OFF_CTRL_LOCK         {h['ctrl_lock']:#x}UL",
        f"#define OFF_CTRL_UNLOCK       {h['ctrl_unlock']:#x}UL",
        f"#define OFF_LOCK_ACQUIRE      {h['lock_acquire']:#x}UL",
        f"#define OFF_LOCK_RELEASE      {h['lock_release']:#x}UL",
        f"#define OFF_TOKEN_LIST_CLEAR  {h['token_list_clear']:#x}UL",
        f"#define OFF_OSD_TOKEN_SLOT    {h['osd_token_slot']:#x}UL",
        f"#define OFF_OSD_TOKEN_SET_STR {h['osd_token_set_str']:#x}UL",
        f"#define OFF_WIDGET_SET_MODE   {h['widget_set_mode']:#x}UL",
        f"#define OFF_VMP_DESC          {v['desc_off']:#x}u",
        f"#define OFF_VMP_CHILD         {v['child_off']:#x}u",
        f"#define OFF_VMP_REFRESH       {v['refresh_fn']:#x}UL",
    ]
    return "\n".join(lines) + "\n"


def elf_text(b: bytes) -> tuple[bytes, dict[str, int]]:
    shoff, = struct.unpack_from("<Q", b, 0x28)
    shentsize, shnum, shstrndx = struct.unpack_from("<HHH", b, 0x3A)
    secs = [struct.unpack_from("<IIQQQQIIQQ", b, shoff + k * shentsize) for k in range(shnum)]
    names = secs[shstrndx]

    def sname(s):
        o = names[4] + s[0]
        return b[o:b.index(b"\0", o)].decode()

    by = {sname(s): s for s in secs}
    bad = [n for n in by if n.startswith(".rela") or n in (".got", ".data", ".bss", ".dynamic")]
    need(not bad, f"block must have no data section or relocations: {bad}")
    t = by[".text"]
    need(t[3] == 0, "block .text must link at offset 0")
    text = b[t[4]:t[4] + t[5]]
    st, strs = by[".symtab"], secs[by[".symtab"][6]]
    sym: dict[str, int] = {}
    for k in range(st[5] // 24):
        st_name, _i, _o, _sh, value, _sz = struct.unpack_from("<IBBHQQ", b, st[4] + 24 * k)
        if st_name:
            o = strs[4] + st_name
            sym[b[o:b.index(b"\0", o)].decode()] = value
    return text, sym


def compile_block(cfg_text: str) -> tuple[bytes, dict[str, int]]:
    with tempfile.TemporaryDirectory() as td:
        td = Path(td)
        (td / "shutter_angle.c").write_bytes((HERE / "shutter_angle.c").read_bytes())
        (td / "body_cfg.h").write_text(cfg_text, encoding="ascii")
        (td / "link.ld").write_text(LINK, encoding="ascii")
        obj, elf = td / "sa.o", td / "sa.elf"
        r = subprocess.run(zig() + CFLAGS + ["-c", str(td / "shutter_angle.c"), "-o", str(obj)],
                           capture_output=True, text=True)
        need(r.returncode == 0, "shutter_angle.c compile failed:\n" + r.stderr[-2000:])
        r = subprocess.run(
            zig() + ["-target", "aarch64-linux-gnu", "-nostdlib", "-static",
                     "-Wl,-T," + str(td / "link.ld"), str(obj), "-o", str(elf)],
            capture_output=True, text=True,
        )
        need(r.returncode == 0, "shutter_angle.c link failed:\n" + r.stderr[-2000:])
        return elf_text(elf.read_bytes())


def build_image(code: bytes, sym: dict[str, int]) -> bytes:
    img = bytearray(code)
    img += bytes((-len(img)) % 16)
    b_word, magic = struct.unpack_from("<II", img, 0)
    need(magic == SA_MAGIC, f"unexpected header magic {magic:#x}")
    entry_off = sym["hk_ff_sync_entry"]
    need(entry_off == 0x20, f"hk_ff_sync_entry must be at +0x20 per FORMAT.md §3.5 (got {entry_off:#x})")
    need((b_word & 0xFC000000) == 0x14000000, f"header +0x00 must be branch instruction (got {b_word:#x})")
    need(struct.unpack_from("<QQQ", img, 8) == (0, 0, 0), "header link words +0x08..+0x1f must be zero")
    l_off = sym["L"]
    need(struct.unpack_from("<5Q", img, l_off) == (0, 0, 0, 0, 0), "sa_links must be zero")
    return bytes(img)


def build(body_path: str | Path, firmware_dir: str | Path) -> tuple[dict, bytes, dict[str, int], str]:
    body = load_body(body_path)
    fwt = catalib.load_toml(REPO / "catalogue" / "cameras" / body["model"] / body["firmware"] / "firmware.toml")
    app_path = Path(firmware_dir) / fwt["files"]["appFw.so"]["update_path"]
    app_bytes = app_path.read_bytes()
    elf = catalib.Elf(app_bytes)
    need(elf.first_is_flat, "appFw.so first segment is not flat")

    cfg_text = cfg_header(body)
    code, sym = compile_block(cfg_text)
    image = build_image(code, sym)
    l_off = sym["L"]

    # Verify every hook's relocation in appFw.so before building ops
    hooks = body["hooks"]
    for hname, _sym_name, _hdr_off, _in_hdr in HOOK_ORDER:
        hk = hooks[hname]
        got = elf.relative(hk["ptr"])
        need(got == hk["old"], f"{body['model']}: hook {hname} ptr {hk['ptr']:#x} reloc is {got} != {hk['old']:#x}")

    code_alloc = "sa-code"
    data_alloc = "sa-data"
    allocs = [
        {"name": code_alloc, "slot": "code", "bytes": len(image), "align": 16},
        {"name": data_alloc, "slot": "data", "bytes": DATA_BYTES, "align": 16},
    ]

    # Build ops strictly ordered per docs/extensions/FORMAT.md §3.5:
    #   1. appFw.so file guard
    #   2. write sa-code bytes, skipping the 8-byte ptr link slots so writes and
    #      ptrs never overlap (keeps the module idempotent on re-check: ALREADY)
    #   3. fill link words in sa-code (appFw base, sa-data state, orig_* pointers)
    #   4. hook ptr ops at the very end
    ops: list[dict] = [
        {"op": "guard", "space": "app", "file": "appFw.so", "addr": "0x0", "len": 16},
    ]
    link_names = ["mfps_sync", "sqfps_sync", "shut_dec0", "shut_dec1", "view_mp"]
    l_end = l_off + 8 * len(link_names)
    code_ranges = [
        (0x00, 0x08),          # b +0x20, magic
        (0x20, l_off),         # hk_ff_sync_entry
        (l_end, len(image)),   # functions + rodata
    ]
    for lo, hi in code_ranges:
        for off in range(lo, hi, 4096):
            end = min(off + 4096, hi)
            if end > off:
                chunk = image[off:end]
                ops.append({"op": "write", "space": "app", "alloc": code_alloc, "addr": hex(off), "new": chunk.hex()})

    # Link words in header (+0x08, +0x10, +0x18)
    ops.append({"op": "ptr", "space": "app", "alloc": code_alloc, "addr": "0x8",
                "old": {"off": "0x0"}, "new": {"file": "appFw.so", "off": "0x0"}})
    ops.append({"op": "ptr", "space": "app", "alloc": code_alloc, "addr": "0x10",
                "old": {"off": "0x0"}, "new": {"alloc": data_alloc, "off": "0x0"}})
    ops.append({"op": "ptr", "space": "app", "alloc": code_alloc, "addr": "0x18",
                "old": {"off": "0x0"}, "new": {"file": "appFw.so", "off": hex(hooks["ff_sync"]["old"])}})

    # Extra link words in sa_links (mfps_sync, sqfps_sync, shut_dec0, shut_dec1, view_mp)
    for idx, lname in enumerate(link_names):
        ops.append({
            "op": "ptr", "space": "app", "alloc": code_alloc, "addr": hex(l_off + 8 * idx),
            "old": {"off": "0x0"}, "new": {"file": "appFw.so", "off": hex(hooks[lname]["old"])},
        })

    # Hooks last: nothing in appFw.so can enter sa-code until all bytes and links are written
    for hname, sym_name, _hdr_off, _in_hdr in HOOK_ORDER:
        hk = hooks[hname]
        ops.append({
            "op": "ptr", "space": "app", "file": "appFw.so", "addr": hex(hk["ptr"]),
            "old": {"file": "appFw.so", "off": hex(hk["old"])},
            "new": {"alloc": code_alloc, "off": hex(sym[sym_name])},
        })

    inputs = {
        "design": body["design"],
        "design_build": None,
        "from": f"catalogue/features/shutter-angle-slot/src/shutter_angle.py: shutter_angle.c with {Path(body_path).name}",
        "core_api_min": 1,
        "allocs": allocs,
        "modules": [{"name": body["design"], "kind": "app-code", "ops": ops}],
        "note": (
            f"OFFLINE-EMULATED ONLY — not yet tested on physical hardware. "
            f"Pure pointer-hook slot build: sa-code {len(image)} B, sa-data {DATA_BYTES} B, "
            f"6 .data.rel.ro ptr hooks (ff_sync, mfps_sync, sqfps_sync, shut_dec0, shut_dec1, view_mp). "
            f"Zero .rela.dyn caves, zero hardcoded .bss addresses, zero inline .text patches."
        ),
    }
    records.check_inputs(inputs)
    return inputs, image, sym, cfg_text


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="shutter_angle.py", description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("build")
    p.add_argument("body")
    p.add_argument("--firmware", required=True, help="body's extracted firmware directory")
    p.add_argument("--out", required=True, help="output inputs.json path")
    a = ap.parse_args(argv)
    try:
        inputs, image, _sym, _cfg = build(a.body, a.firmware)
        catalib.write_text(a.out, catalib.dumps(inputs))
        print(f"{a.out}: sa-code {len(image)} B, sa-data {DATA_BYTES} B, {len(inputs['modules'][0]['ops'])} ops")
    except (Refused, catalib.Refused) as e:
        print(f"refused: {e}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
