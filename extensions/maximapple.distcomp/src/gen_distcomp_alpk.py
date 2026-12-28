# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 Arcane Lantern <https://github.com/ArcaneLantern>
# Copyright (C) 2026 Maximapple (contributor; see NOTICE)
"""Generate alext/1 targets for maximapple.distcomp across all 16 BIONZ XR bodies.

Module `distcomp` (16/16 bodies, space: "cp", Core API 4):
  Patches ONLY the 3 volatile Thumb-2 load instructions (4-6 aligned 4-byte words) in
  cpapp-b.bin RAM so they evaluate to constant 0x11 (both nibbles = 1) purely in volatile RAM.
  NEVER writes NVRAM-saved backup byte +0xb7 (0x019967ef on ZV-E1 2.02)!

Optional module `distcomp_ui` (option `ui`, currently ZV-E1 2.02 only, space: "app"):
  Unlocks the Lens Distortion Comp. menu in appFw.so RAM using 11+2 guards, 3 zero-tail guards,
  1 kept-pointer check (0x555e398 -> 0x1d31434), 5 ASLR-safe RELRO op: "ptr" swaps, and
  1 code word (0x329ab94: ldr w22, [x19, #0x88] -> mov w22, #1). Zero NVRAM writes.

OFFLINE-EMULATED ONLY — not yet tested on physical hardware.

Usage:
  python gen_distcomp_alpk.py /path/to/alpk_fw_root /path/to/catalogue/cameras /path/to/extensions/maximapple.distcomp
"""
import hashlib
import json
import struct
import sys
from pathlib import Path
from unicorn import Uc, UC_ARCH_ARM, UC_ARCH_ARM64, UC_MODE_ARM, UC_MODE_THUMB, UC_HOOK_MEM_READ
from unicorn import arm_const as A32
from unicorn import arm64_const as A64

CP_BASE = 0x108000
NVRAM_ZVE1_DISTCOMP = 0x019967EF
BODY_MAP = {
    "a1_400": ("ILCE-1", "4.00"),
    "a1m2_400": ("ILCE-1M2", "4.00"),
    "a6700_200": ("ILCE-6700", "2.00"),
    "a7c2_201": ("ILCE-7CM2", "2.01"),
    "a7cr_201": ("ILCE-7CR", "2.01"),
    "a7iv_602": ("ILCE-7M4", "6.02"),
    "a7r5_400": ("ILCE-7RM5", "4.00"),
    "a7s3_501": ("ILCE-7SM3", "5.01"),
    "a9m3_400": ("ILCE-9M3", "4.00"),
    "fx2_101": ("ILME-FX2", "1.01"),
    "fx3_702": ("ILME-FX3", "7.02"),
    "fx30_601": ("ILME-FX30", "6.01"),
    "fx3a_202": ("ILME-FX3A", "2.02"),
    "fx6_602": ("ILME-FX6", "6.02"),
    "zve1_202": ("ZV-E1", "2.02"),
    "zve10m2_102": ("ZV-E10M2", "1.02"),
}

PAT_R1A = bytes.fromhex("91f8b71069b101f00f010229")
PAT_R1B = bytes.fromhex("91f8b71031b10122b2eb111f")
PAT_R0 = bytes.fromhex("90f8b700")
NEW_R1 = bytes.fromhex("4ff01101")  # mov.w r1, #0x11
NEW_R0 = bytes.fromhex("4ff01100")  # mov.w r0, #0x11

# ZV-E1 2.02 appFw.so Lens Distortion Comp. UI unlock (distcomp_ui_zv_v1)
ZVE1_APPFW_SHA = "88146fa5f5844b45de9f20ab5f1750aa6e821e10658af37f88ce7d4d76a833f8"
ZVE1_UI_GUARDS = [
    (0x555E318, "96800002ffffffffffffffff54e40402"),
    (0x5531A08, "6902000010a00002ffffffff68e40402"),
    (0x5531AC0, "6a0200000fa00002ffffffff69e40402"),
    (0x1D152E0, "2895429417662e9414504039e00313aa"),
    (0x1D15350, "0c954294fb652e9414544039e00313aa"),
    (0x1D15318, "1a95429409662e9414584039e00313aa"),
    (0x1D830B0, "00008052c0035fd600008052f35341a9"),
    (0x2850F18, "20008052c0035fd620008052c0035fd6"),
    (0x27FAD54, "60b402b000e84bb9c0035fd660b402b0"),
    (0x27FAD3C, "60b402b000e04bb9c0035fd661b402b0"),
    (0x1D31434, "fd7bb9a9fd030091f55b02a9b5030191"),
]
ZVE1_UI_CODE_GUARDS = [
    (0x329AB8C, "f90300aa31aad897"),
    (0x329AB98, "020440f9"),
]
ZVE1_UI_KEPT_PTR = (0x555E398, 0x1D31434)
ZVE1_UI_RELRO = [
    (0x555E3C0, 0x1D152CC, 0x1D830B0, True),
    (0x5531AA0, 0x1D1533C, 0x1D830B0, True),
    (0x5531B58, 0x1D15304, 0x1D830B0, True),
    (0x4F2F150, 0x27FAD54, 0x2850F18, False),
    (0x4F2F158, 0x27FAD3C, 0x2850F18, False),
]
ZVE1_UI_CODE_PATCH = (0x329AB94, 0xB9408A76, 0x52800036)  # ldr w22, [x19, #0x88] -> mov w22, #1


def zve1_fo(va):
    return va - 0x10000 if va >= 0x4B0A8F8 else va


def emu_verify(cp_bytes, sites):
    patched = bytearray(cp_bytes)
    for off, old_b, new_b, _ in sites:
        assert bytes(patched[off:off + 4]) == old_b
        patched[off:off + 4] = new_b
    cases = 0
    for off, old_b, new_b, reg_name in sites:
        reg = getattr(A32, reg_name)
        base_map = ((CP_BASE + off) & ~0xFFF) - 0x1000
        map_off = base_map - CP_BASE
        for nv in (0x00, 0x01, 0x02, 0x10, 0x11):
            for is_patched in (False, True):
                mu = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
                mu.mem_map(base_map, 0x3000)
                mu.mem_map(0x02000000, 0x1000)
                img = patched if is_patched else cp_bytes
                mu.mem_write(base_map, bytes(img[map_off:map_off + 0x3000]))
                mu.mem_write(0x020000B7, bytes([nv]))
                mu.reg_write(reg, 0x02000000)
                reads = []
                mu.hook_add(UC_HOOK_MEM_READ, lambda uc, acc, a, sz, v, _: reads.append(a))
                pc = CP_BASE + off
                mu.emu_start(pc | 1, pc + 4, count=1)
                got = mu.reg_read(reg)
                if is_patched:
                    assert got == 0x11 and 0x020000B7 not in reads
                else:
                    assert got == nv and 0x020000B7 in reads
                cases += 1
    return cases


def emu_verify_zve1_ui(ap):
    cases = 0
    # 1. Verify replacement return-0 stub (0x1d830b0) for relro0..2
    mu = Uc(UC_ARCH_ARM64, UC_MODE_ARM)
    mu.mem_map(0x1D83000, 0x1000)
    mu.mem_write(0x1D83000, ap[0x1D83000:0x1D84000])
    mu.reg_write(A64.UC_ARM64_REG_X0, 0x12345678)
    mu.reg_write(A64.UC_ARM64_REG_X30, 0x1D83FF0)
    mu.emu_start(0x1D830B0, 0x1D83FF0, count=8)
    assert mu.reg_read(A64.UC_ARM64_REG_W0) == 0
    cases += 1

    # 2. Verify stock relro3/4 getters read BSS (0x7e87be8 / 0x7e87be0) while replacement (0x2850f18) always returns 1
    for fn_va, bss_va in ((0x27FAD54, 0x7E87BE8), (0x27FAD3C, 0x7E87BE0)):
        for bss_val in (0, 1):
            for use_new in (False, True):
                mu = Uc(UC_ARCH_ARM64, UC_MODE_ARM)
                mu.mem_map(0x27FA000, 0x2000)
                mu.mem_write(0x27FA000, ap[0x27FA000:0x27FC000])
                mu.mem_map(0x2850000, 0x2000)
                mu.mem_write(0x2850000, ap[0x2850000:0x2852000])
                mu.mem_map(0x7E87000, 0x1000)
                mu.mem_write(bss_va, struct.pack("<I", bss_val))
                mu.reg_write(A64.UC_ARM64_REG_X30, 0x2851FF0)
                mu.emu_start(0x2850F18 if use_new else fn_va, 0x2851FF0, count=8)
                got = mu.reg_read(A64.UC_ARM64_REG_W0)
                assert got == (1 if use_new else bss_val), (hex(fn_va), bss_val, use_new, got)
                cases += 1

    # 3. Verify code word 0x329ab94: stock loads [x19+0x88], patched forces w22=1 regardless of [x19+0x88]
    cva, old_w, new_w = ZVE1_UI_CODE_PATCH
    for mem_val in (0, 1, 2):
        for use_new in (False, True):
            mu = Uc(UC_ARCH_ARM64, UC_MODE_ARM)
            mu.mem_map(0x329A000, 0x2000)
            mu.mem_write(0x329A000, ap[0x329A000:0x329C000])
            if use_new:
                mu.mem_write(cva, struct.pack("<I", new_w))
            mu.mem_map(0x60000000, 0x1000)
            mu.mem_write(0x60000088, struct.pack("<I", mem_val))
            mu.reg_write(A64.UC_ARM64_REG_X19, 0x60000000)
            mu.reg_write(A64.UC_ARM64_REG_X22, 0x55)
            mu.emu_start(cva, cva + 4, count=1)
            got = mu.reg_read(A64.UC_ARM64_REG_W22)
            assert got == (1 if use_new else mem_val), (mem_val, use_new, got)
            cases += 1
    return cases


def build_zve1_ui_module(ap):
    sha = hashlib.sha256(ap).hexdigest()
    assert sha == ZVE1_APPFW_SHA, sha
    ops = []
    for va, hstr in ZVE1_UI_GUARDS + ZVE1_UI_CODE_GUARDS:
        want = bytes.fromhex(hstr)
        assert ap[zve1_fo(va):zve1_fo(va) + len(want)] == want, hex(va)
        ops.append({"op": "guard", "space": "app", "file": "appFw.so", "addr": hex(va), "bytes": hstr})
    kp_va, kp_tgt = ZVE1_UI_KEPT_PTR
    assert struct.unpack_from("<Q", ap, zve1_fo(kp_va))[0] == kp_tgt
    ops.append({
        "op": "ptr",
        "space": "app",
        "file": "appFw.so",
        "addr": hex(kp_va),
        "check": True,
        "old": {"file": "appFw.so", "off": hex(kp_tgt)},
        "new": {"file": "appFw.so", "off": hex(kp_tgt)},
    })
    for pva, old_off, new_off, chk_next in ZVE1_UI_RELRO:
        assert struct.unpack_from("<Q", ap, zve1_fo(pva))[0] == old_off
        if chk_next:
            assert struct.unpack_from("<Q", ap, zve1_fo(pva) + 8)[0] == 0
            ops.append({"op": "guard", "space": "app", "file": "appFw.so", "addr": hex(pva + 8), "bytes": "00" * 8})
        ops.append({
            "op": "ptr",
            "space": "app",
            "file": "appFw.so",
            "addr": hex(pva),
            "old": {"file": "appFw.so", "off": hex(old_off)},
            "new": {"file": "appFw.so", "off": hex(new_off)},
        })
    cva, old_w, new_w = ZVE1_UI_CODE_PATCH
    assert struct.unpack_from("<I", ap, zve1_fo(cva))[0] == old_w
    ops.append({
        "op": "write",
        "space": "app",
        "file": "appFw.so",
        "addr": hex(cva),
        "old": struct.pack("<I", old_w).hex(),
        "new": struct.pack("<I", new_w).hex(),
    })
    ui_cases = emu_verify_zve1_ui(ap)
    mod = {
        "name": "distcomp_ui",
        "kind": "app-code",
        "if": {"option": "ui", "is": True},
        "ops": ops,
    }
    return mod, ui_cases


def main():
    fw_root = Path(sys.argv[1])
    cat_root = Path(sys.argv[2])
    ext_dir = Path(sys.argv[3])
    tdir = ext_dir / "targets"
    tdir.mkdir(parents=True, exist_ok=True)
    targets = []
    win_rows = []
    total_cp_cases = 0
    zve1_ui_cases = 0
    for key in sorted(BODY_MAP):
        model, fw = BODY_MAP[key]
        cp_path = next((fw_root / key).rglob("cpapp-b.bin"))
        cp = cp_path.read_bytes()
        sha = hashlib.sha256(cp).hexdigest()
        vtxt = json.loads((cat_root / model / fw / "platform.json").read_text())["version_txt"]

        a = cp.find(PAT_R1A)
        b = cp.find(PAT_R1B)
        assert a >= 0 and cp.find(PAT_R1A, a + 2) < 0, f"{key}: r1_a non-unique"
        assert b >= 0 and cp.find(PAT_R1B, b + 2) < 0, f"{key}: r1_b non-unique"
        r0s = []
        pos = max(0, a - 0x200)
        while True:
            i = cp.find(PAT_R0, pos, b + 0x200)
            if i < 0: break
            if i % 2 == 0: r0s.append(i)
            pos = i + 2
        assert len(r0s) == 1, f"{key}: r0 hits={r0s}"
        r0 = r0s[0]
        sites = [
            (a, bytes.fromhex("91f8b710"), NEW_R1, "UC_ARM_REG_R1"),
            (r0, bytes.fromhex("90f8b700"), NEW_R0, "UC_ARM_REG_R0"),
            (b, bytes.fromhex("91f8b710"), NEW_R1, "UC_ARM_REG_R1"),
        ]
        cp_cases = emu_verify(cp, sites)
        total_cp_cases += cp_cases

        patched = bytearray(cp)
        spans = []
        for off, old_b, new_b, _ in sites:
            patched[off:off + 4] = new_b
            spans.append((off & ~3, ((off + 3) & ~3) + 4))
        word_offs = sorted({w for s, e in spans for w in range(s, e, 4)})
        assert len(word_offs) in (3, 4, 5, 6), (key, len(word_offs))

        ops = []
        wins = []
        for s, e in spans:
            g1, g2 = s - 16, e
            ops.append({"op": "guard", "space": "cp", "addr": hex(CP_BASE + g1), "bytes": cp[g1:g1 + 16].hex()})
            ops.append({"op": "guard", "space": "cp", "addr": hex(CP_BASE + g2), "bytes": cp[g2:g2 + 16].hex()})
            lo_64 = (CP_BASE + s) & ~0x3F
            hi_64 = (CP_BASE + e + 0x3F) & ~0x3F
            wins.append(f"{hex(lo_64)}..{hex(hi_64)}")
        for wo in word_offs:
            wa = CP_BASE + wo
            assert not (wa <= NVRAM_ZVE1_DISTCOMP < wa + 4), f"refusing NVRAM write at {hex(wa)}"
            ops.append({
                "op": "write",
                "space": "cp",
                "addr": hex(wa),
                "old": cp[wo:wo + 4].hex(),
                "new": bytes(patched[wo:wo + 4]).hex(),
            })

        modules = [{"name": "distcomp", "kind": "patchset", "ops": ops}]
        ui_ev = ""
        if key == "zve1_202":
            ap_path = next((fw_root / key).rglob("appFw.so"))
            ui_mod, zve1_ui_cases = build_zve1_ui_module(ap_path.read_bytes())
            modules.append(ui_mod)
            ui_ev = (
                f" Optional distcomp_ui appFw.so module (option ui, 11+2+3 guards, kept ptr 0x555e398, "
                f"5 ASLR-safe RELRO op:ptr swaps, code word 0x329ab94) also Unicorn ARM64 emulated ({zve1_ui_cases} cases)."
            )

        tfile = f"targets/{model}_{fw}.json"
        tdata = {
            "$schema": "../../../schemas/alext-target.schema.json",
            "model": model,
            "firmware": fw,
            "version_txt": vtxt,
            "core_api_min": 4,
            "modules": modules,
        }
        (ext_dir / tfile).write_text(json.dumps(tdata, indent=2) + "\n")
        targets.append({
            "model": model,
            "firmware": fw,
            "file": tfile,
            "status": "emulated",
            "evidence": (
                f"3 volatile Thumb-2 ldrb->mov.w #0x11 sites ({len(word_offs)} aligned words, 6x16B guards) "
                f"verified against stock cpapp-b.bin (sha256 {sha[:12]}...) and Unicorn Thumb-2 emulated "
                f"({cp_cases} cases, zero NVRAM +0xb7 reads/writes).{ui_ev} Requires Core API 4 platform.json "
                f"coprocessor windows. Not yet run on a camera."
            ),
        })
        win_rows.append(f"| {model} {fw} | {', '.join(wins)} | {len(word_offs)} words | {'`distcomp_ui` (option `ui`)' if key == 'zve1_202' else 'CP only'} |")
        print(f"OK {model:10s} {fw} words={len(word_offs)} cp_cases={cp_cases}" + (f" ui_cases={zve1_ui_cases}" if key == "zve1_202" else ""))

    manifest = {
        "$schema": "../../schemas/alext-manifest.schema.json",
        "format": "alext/1",
        "id": "maximapple.distcomp",
        "name": "Lens Distortion Comp. Unlock (Volatile CP + ZV-E1 UI)",
        "version": "1.1.0",
        "category": "sensor",
        "summary": "Patches 3 volatile Thumb-2 ldrb instructions in cpapp-b.bin RAM (Core API 4, 16 bodies) without writing NVRAM, plus optional appFw.so menu UI unlock on ZV-E1 2.02.",
        "authors": [{"name": "Maximapple"}],
        "licence": "GPL-3.0-only",
        "based_on": [{
            "what": "Volatile Thumb-2 replacement for NVRAM-saved backup byte +0xb7 in cpapp-b.bin and ZV-E1 2.02 appFw.so UI unlock (distcomp_ui_zv_v1)",
            "by": "Maximapple",
            "licence": "GPL-3.0-only",
            "changes": "Never writes the NVRAM-saved backup block; patches only the 3 volatile Thumb-2 load instructions across 16 BIONZ XR bodies. Optional distcomp_ui module converts the 5 RELRO pointers and kept pointer to ASLR-safe op:ptr records on ZV-E1 2.02.",
        }],
        "class": "code",
        "when": ["session", "wake"],
        "routes": ["card", "ram"],
        "options": [{
            "id": "ui",
            "label": "Menu UI unlock (appFw.so)",
            "help": "Also applies the volatile appFw.so Lens Distortion Comp. menu UI unlock on supported bodies (currently ZV-E1 2.02 only; 5 RELRO op:ptr swaps, kept pointer 0x555e398, code word 0x329ab94). Zero NVRAM writes.",
            "type": "switch",
            "default": False,
        }],
        "targets": targets,
    }
    (ext_dir / "extension.json").write_text(json.dumps(manifest, indent=2) + "\n")
    readme = [
        "# Lens Distortion Compensation Unlock (`maximapple.distcomp`)",
        "",
        "**Status: OFFLINE-EMULATED ONLY — not yet run on physical hardware.**",
        "",
        "Patches 3 volatile Thumb-2 `ldrb.w ..., [rX, #0xb7]` instructions in `cpapp-b.bin` RAM (`space: \"cp\"`, Core API 4) to `mov.w rX, #0x11` across all 16 unpacked BIONZ XR bodies, and optionally adds the `appFw.so` menu UI unlock (`distcomp_ui`, option `ui`, currently `ZV-E1 2.02` only).",
        "",
        "## Safety Design",
        "",
        "The backup byte read at `+0xb7` (`0x019967ef` on ZV-E1 2.02) lies inside Sony's NVRAM-saved backup block. This extension **never writes that NVRAM block**; it changes only the 3 volatile Thumb-2 instructions in RAM (and, when `ui=true` on ZV-E1 2.02, volatile `appFw.so` RELRO pointers + `0x329ab94`) so a cold boot (battery pull) returns the camera cleanly to stock.",
        "",
        "> **Developer mode & coprocessor windows:** Because `space: \"cp\"` writes outside `appFw.so`, each body's `platform.json` must declare matching `inputs.coprocessor.windows` (Core API 4) before building a card/RAM bundle. No `platform.json` was modified by this extension.",
        "",
        "## Optional `distcomp_ui` (`appFw.so`) Module",
        "",
        "When option `ui` is enabled (`default: false`), `ZV-E1 2.02` adds module `distcomp_ui` (`kind: \"app-code\"`, `space: \"app\"`):",
        "- 11 × 16B guards + 2 code guards (`0x329ab8c`, `0x329ab98`) + 3 × 8B zero guards (`0x555e3c8`, `0x5531aa8`, `0x5531b60`).",
        "- Kept-pointer check (`op: \"ptr\"`, `check: true`): `0x555e398 -> 0x1d31434` untouched.",
        "- 5 ASLR-safe `op: \"ptr\"` RELRO swaps: `0x555e3c0`/`0x5531aa0`/`0x5531b58 -> 0x1d830b0` (`mov w0, #0; ret`), `0x4f2f150`/`0x4f2f158 -> 0x2850f18` (`mov w0, #1; ret`).",
        "- 1 code word `0x329ab94`: `ldr w22, [x19, #0x88]` (`768a40b9`) -> `mov w22, #1` (`36008052`).",
        "- **Wake note:** Because the extension carries `when: [\"session\", \"wake\"]` for the coprocessor module, after a power-switch wake the loader verifies the `appFw.so` sites still hold the patched bytes (it writes only `cp` on wake) and does not re-write `appFw.so`.",
        "- **Static `alext/1` vs runtime BSS clears:** In the USB helper (`distcomp_ui_zv_v1`), `0x7e87be0`/`0x7e87be8` are bypassed entirely by `relro3`/`relro4` returning `1`, `0x7e499a4..a6` have zero direct `adrp+off` xrefs (zero-initialized BSS), and runtime heap object `*(0x563e698)+0x39db/+0x39f3` is dynamic heap memory (not statically addressable in `alext/1` without a code hook).",
        "",
        "### Why the Other 15 Bodies Are CP-Only",
        "",
        "Scanning all 16 `appFw.so` binaries against `distcomp_ui_zv_v1` found:",
        "",
        "| Body | `r0` (`0x0204e454`) | `r1` (`0x0204e468`) | `r2` (`0x0204e469`) | `kp` (`0x57d`) | `relro3`/`4` vtable matches | `152+14b5` code site |",
        "|---|---|---|---|---|---|---|",
        "| ZV-E1 2.02 | `0x555e3c0` (`0x1d152cc`) | `0x5531aa0` (`0x1d1533c`) | `0x5531b58` (`0x1d15304`) | `0x555e398` (yes) | `0x4f2f150`/`0x4f2f158` (pinned) | `0x329ab94` (pinned) |",
        "| ILCE-1M2 4.00 | `0x5585580` (`0x1aa339c`) | `0x55a3278` (`0x1aa340c`) | `0x55a3330` (`0x1aa33d4`) | `0x5585558` (yes) | 654 anonymous matches | no (`0x28ce4d4` differs) |",
        "| ILCE-1 4.00 | `0x4f61758` (`0x18fbf04`) | `0x4f7dd98` (`0x18fbf74`) | `0x4f7de48` (`0x18fbf3c`) | `0x4f61730` (no) | 646 anonymous matches | no |",
        "| ILCE-7CM2 2.01 | `0x5a8e1a0` (`0x1bd80e0`) | `0x5a61668` (`0x1bd8150`) | `0x5a61720` (`0x1bd8118`) | `0x5a8e178` (no) | 687 anonymous matches | no |",
        "| ILCE-7CR 2.01 | `0x5a8e1a0` (`0x1bd81c0`) | `0x5a61668` (`0x1bd8230`) | `0x5a61720` (`0x1bd81f8`) | `0x5a8e178` (no) | 687 anonymous matches | no |",
        "| ILCE-9M3 4.00 | `0x53968b0` (`0x1d03154`) | `0x53b2fb0` (`0x1d031c4`) | `0x53b3060` (`0x1d0318c`) | `0x5396888` (no) | 645 anonymous matches | no |",
        "| ILME-FX2 1.01 | `0x5a5f130` (`0x1f17a84`) | `0x5a325f8` (`0x1f17af4`) | `0x5a326b0` (`0x1f17abc`) | `0x5a5f108` (no) | 703 anonymous matches | no |",
        "| ZV-E10M2 1.02 | `0x4fc21f8` (`0x1b39bb4`) | `0x4fde8b8` (`0x1b39c24`) | `0x4fde968` (`0x1b39bec`) | `0x4fc21d0` (no) | 633 anonymous matches | no |",
        "| ILCE-7M4 6.02 | `0x5952070` (`0x1c7a9fc`) | absent | absent | `0x5952048` (no) | 708 anonymous matches | no |",
        "| ILCE-7RM5 4.00 | `0x5887070` (`0x1c3b8ac`) | absent | absent | `0x5887048` (no) | 708 anonymous matches | no |",
        "| ILCE-7SM3 5.01 | `0x589e070` (`0x1c397d8`) | absent | absent | `0x589e048` (no) | 708 anonymous matches | no |",
        "| ILCE-6700 2.00 | absent | ID header only | ID header only | — | 0 | no |",
        "| ILME-FX3 7.02 | absent | ID header only | ID header only | — | 0 | no |",
        "| ILME-FX30 6.01 | absent | ID header only | ID header only | — | 0 | no |",
        "| ILME-FX3A 2.02 | absent | ID header only | ID header only | — | 0 | no |",
        "| ILME-FX6 6.02 | ID header only | ID header only | absent | — | 826 anonymous matches | no |",
        "",
        "None of the other 15 bodies was added for `distcomp_ui` because `relro3`/`relro4` lacks RTTI or unique code references and `152+14b5` did not match.",
        "",
        "## Required `platform.json` Coprocessor Windows",
        "",
        "| Body | 64-byte aligned windows | Aligned words | UI module |",
        "|---|---|---|---|",
        *win_rows,
        "",
        "## Regenerate & Emulate",
        "",
        "```bash",
        "python src/gen_distcomp_alpk.py /path/to/fw_root catalogue/cameras extensions/maximapple.distcomp",
        "```",
        "",
        f"Every CP target (`16/16`, {total_cp_cases} Unicorn Thumb-2 cases) passed offline emulation (stock reads `+0xb7`, patched forces `0x11` with zero reads/writes to `+0xb7`). ZV-E1 2.02 `distcomp_ui` passed {zve1_ui_cases} Unicorn ARM64 cases. None has run on a camera yet.",
    ]
    (ext_dir / "README.md").write_text("\n".join(readme) + "\n")


if __name__ == "__main__":
    main()
