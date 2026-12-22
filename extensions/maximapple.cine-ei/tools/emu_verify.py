#!/usr/bin/env python3
"""Unicorn ARM64 + Capstone verifier for maximapple.cine-ei init blobs.

Copyright (C) 2026 Maximapple — GPL-3.0-only.
Based on Arcane Lantern's work (https://github.com/ArcaneLantern).
"""

from __future__ import annotations

import json
import pathlib
import struct
import sys

import capstone
from unicorn import UC_ARCH_ARM64, UC_HOOK_CODE, UC_MODE_ARM, Uc
from unicorn.arm64_const import (
    UC_ARM64_REG_SP,
    UC_ARM64_REG_X0,
    UC_ARM64_REG_X1,
    UC_ARM64_REG_X2,
    UC_ARM64_REG_X3,
    UC_ARM64_REG_X19,
    UC_ARM64_REG_X20,
    UC_ARM64_REG_X28,
    UC_ARM64_REG_X29,
    UC_ARM64_REG_X30,
)

EXT_DIR = pathlib.Path(__file__).resolve().parent.parent


def disasm_check(blob: bytes) -> int:
    md = capstone.Cs(capstone.CS_ARCH_ARM64, capstone.CS_MODE_ARM)
    # Find where table_hdr starts by checking the `adr x11, table_hdr` instruction inside entry.
    hdr_ins = list(md.disasm(blob[0:8], 0))
    assert hdr_ins[0].mnemonic == "b" and hdr_ins[0].op_str == "#0x20", hdr_ins
    assert hdr_ins[1].mnemonic == "nop", hdr_ins
    code_end = None
    for ins in md.disasm(blob[0x20:], 0x20):
        if ins.mnemonic == "adr" and ins.op_str.startswith("x11, #"):
            code_end = int(ins.op_str.split("#")[1], 16)
            break
    assert code_end is not None and code_end > 0x20
    # Ensure every single word in 0x20..code_end decodes cleanly
    decoded = list(md.disasm(blob[0x20:code_end], 0x20))
    assert sum(i.size for i in decoded) == code_end - 0x20, "undecoded word in init code"
    # Verify final instruction is `br x16`
    assert decoded[-1].mnemonic == "br" and decoded[-1].op_str == "x16", decoded[-1]
    return code_end


def emu_blob(name: str, blob: bytes, print_disasm: bool = False) -> None:
    code_end = disasm_check(blob)
    if print_disasm:
        md = capstone.Cs(capstone.CS_ARCH_ARM64, capstone.CS_MODE_ARM)
        for ins in md.disasm(blob[0x20:code_end], 0x20):
            print(f"  0x{ins.address:03x}: {ins.mnemonic:6s} {ins.op_str}")

    n_ctr, n_span, bih_va, _, bih_new, max_old = struct.unpack_from("<IIIBBH", blob, code_end)
    pos = code_end + 16
    ctrs = [struct.unpack_from("<I", blob, pos + 4 * i)[0] for i in range(n_ctr)]
    pos += 4 * n_ctr
    spans = [struct.unpack_from("<IHH", blob, pos + 8 * i)[:2] for i in range(n_span)]
    pos += 8 * n_span
    assert pos == len(blob), f"{name}: trailing bytes {pos} != {len(blob)}"

    # Map synthetic memory:
    # - appFw BSS window covering all ctr/span/bih VAs
    all_addrs = list(ctrs) + [va for va, _ in spans] + ([bih_va] if bih_va else [])
    min_a = min(all_addrs) & ~0xFFF
    max_a = (max(a + 0x100 for a in all_addrs) + 0xFFF) & ~0xFFF
    app_base = 0x100000000
    map_start = app_base + min_a
    map_size = max_a - min_a

    init_addr = 0x700000000  # deliberately > 128 MiB from appFw!
    state_addr = 0x700100000
    orig_addr = 0x700200000
    stack_addr = 0x700300000
    ret_addr = 0x700400000

    mu = Uc(UC_ARCH_ARM64, UC_MODE_ARM)
    mu.mem_map(map_start, map_size)
    mu.mem_map(init_addr, 0x1000)
    mu.mem_map(state_addr, 0x1000)
    mu.mem_map(orig_addr, 0x1000)
    mu.mem_map(stack_addr, 0x10000)
    mu.mem_map(ret_addr, 0x1000)

    # Populate init blob + link words (+0x08, +0x10, +0x18)
    patched = bytearray(blob)
    struct.pack_into("<Q", patched, 0x08, app_base)
    struct.pack_into("<Q", patched, 0x10, state_addr)
    struct.pack_into("<Q", patched, 0x18, orig_addr)
    mu.mem_write(init_addr, bytes(patched))

    # orig_fn: add w0, w0, w1; ret
    mu.mem_write(orig_addr, struct.pack("<II", 0x0B010000, 0xD65F03C0))

    # Seed counters with repeating pattern [0, 1, 2, 3, 4, 0xffffffff]
    pattern = [0, 1, 2, 3, 4, 0xFFFFFFFF]
    expected_ctrs = {}
    for i, va in enumerate(ctrs):
        v = pattern[i % len(pattern)]
        mu.mem_write(app_base + va, struct.pack("<I", v))
        expected_ctrs[va] = (v - 1) if (1 <= v <= max_old) else v

    # Seed spans with repeating bytes [0, 1, 2]
    expected_spans = {}
    for si, (va, ln) in enumerate(spans):
        buf = bytes((j + si) % 3 for j in range(ln))
        mu.mem_write(app_base + va, buf)
        expected_spans[(va, ln)] = bytes(0 if b == 1 else b for b in buf)

    if bih_va:
        mu.mem_write(app_base + bih_va, bytes([0x10]))

    def run_call(arg0: int, arg1: int, sentinel_lr: int) -> tuple[int, int]:
        mu.reg_write(UC_ARM64_REG_SP, stack_addr + 0x8000)
        mu.reg_write(UC_ARM64_REG_X0, arg0)
        mu.reg_write(UC_ARM64_REG_X1, arg1)
        mu.reg_write(UC_ARM64_REG_X2, 0x12345678)
        mu.reg_write(UC_ARM64_REG_X3, 0x9ABCDEF0)
        mu.reg_write(UC_ARM64_REG_X19, 0x1111111122222222)
        mu.reg_write(UC_ARM64_REG_X20, 0x3333333344444444)
        mu.reg_write(UC_ARM64_REG_X28, 0x5555555566666666)
        mu.reg_write(UC_ARM64_REG_X29, 0x7777777788888888)
        mu.reg_write(UC_ARM64_REG_X30, sentinel_lr)
        mu.emu_start(init_addr + 0x20, sentinel_lr, timeout=2_000_000, count=200_000)
        assert mu.reg_read(UC_ARM64_REG_X19) == 0x1111111122222222
        assert mu.reg_read(UC_ARM64_REG_X20) == 0x3333333344444444
        assert mu.reg_read(UC_ARM64_REG_X28) == 0x5555555566666666
        assert mu.reg_read(UC_ARM64_REG_X29) == 0x7777777788888888
        assert mu.reg_read(UC_ARM64_REG_SP) == stack_addr + 0x8000
        return mu.reg_read(UC_ARM64_REG_X0), struct.unpack("<I", mu.mem_read(state_addr, 4))[0]

    # Call 1 (runs init)
    res1, st1 = run_call(17, 25, ret_addr)
    assert res1 == 42, f"{name}: bad call1 return {res1}"
    assert st1 == 2, f"{name}: bad state {st1}"

    for va, exp in expected_ctrs.items():
        got = struct.unpack("<I", mu.mem_read(app_base + va, 4))[0]
        assert got == exp, f"{name}: ctr @{hex(va)} exp={exp} got={got}"

    for (va, ln), exp in expected_spans.items():
        got = bytes(mu.mem_read(app_base + va, ln))
        assert got == exp, f"{name}: span @{hex(va)} len={ln} mismatch"

    if bih_va:
        got = mu.mem_read(app_base + bih_va, 1)[0]
        assert got == bih_new, f"{name}: bih @{hex(bih_va)} exp={hex(bih_new)} got={hex(got)}"

    # Call 2 (fast path: MUST NOT decrement again!)
    res2, st2 = run_call(100, 23, ret_addr)
    assert res2 == 123 and st2 == 2
    for va, exp in expected_ctrs.items():
        got = struct.unpack("<I", mu.mem_read(app_base + va, 4))[0]
        assert got == exp, f"{name}: call2 modified ctr @{hex(va)}: exp={exp} got={got}"

    print(f"PASS {name:26s} code={code_end-0x20:3d}B ctrs={n_ctr:3d} spans={n_span} bih={'yes' if bih_va else 'no ':3s} (call1+call2)")


def main() -> int:
    manifest = json.loads((EXT_DIR / "extension.json").read_text())
    for i, r in enumerate(manifest["resources"]):
        blob = (EXT_DIR / r["file"]).read_bytes()
        emu_blob(r["name"], blob, print_disasm=(i == 0 and "--disasm" in sys.argv))
    print(f"ALL {len(manifest['resources'])} init blobs PASSED Unicorn ARM64 emulation!")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
