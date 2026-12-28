# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 Arcane Lantern <https://github.com/ArcaneLantern>
# Copyright (C) 2026 Maximapple (contributor; see NOTICE)
"""Generate alext/1 targets for maximapple.distcomp across all 16 BIONZ XR bodies.

Patches ONLY the 3 volatile Thumb-2 load instructions (5 aligned 4-byte words) in
cpapp-b.bin RAM so they evaluate to constant 0x11 (both nibbles = 1) purely in volatile RAM.
NEVER writes NVRAM-saved backup byte +0xb7!

Usage:
  python gen_distcomp_alpk.py /path/to/alpk_fw_root /path/to/catalogue/cameras /path/to/extensions/maximapple.distcomp
"""
import hashlib
import json
import struct
import sys
from pathlib import Path
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_HOOK_MEM_READ
from unicorn import arm_const as A32

CP_BASE = 0x108000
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


def emu_verify(cp_bytes, sites):
    patched = bytearray(cp_bytes)
    for off, old_b, new_b, _ in sites:
        assert bytes(patched[off:off + 4]) == old_b
        patched[off:off + 4] = new_b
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


def main():
    fw_root = Path(sys.argv[1])
    cat_root = Path(sys.argv[2])
    ext_dir = Path(sys.argv[3])
    tdir = ext_dir / "targets"
    tdir.mkdir(parents=True, exist_ok=True)
    targets = []
    win_rows = []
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
        emu_verify(cp, sites)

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
            ops.append({
                "op": "write",
                "space": "cp",
                "addr": hex(CP_BASE + wo),
                "old": cp[wo:wo + 4].hex(),
                "new": bytes(patched[wo:wo + 4]).hex(),
            })

        tfile = f"targets/{model}_{fw}.json"
        tdata = {
            "$schema": "../../../schemas/alext-target.schema.json",
            "model": model,
            "firmware": fw,
            "version_txt": vtxt,
            "core_api_min": 4,
            "modules": [{"name": "distcomp", "kind": "patchset", "ops": ops}],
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
                f"(zero NVRAM +0xb7 reads/writes). Requires Core API 4 platform.json coprocessor windows. "
                f"Not yet run on a camera."
            ),
        })
        win_rows.append(f"| {model} {fw} | {', '.join(wins)} | {len(word_offs)} words |")
        print(f"OK {model:10s} {fw} words={len(word_offs)} sites={[hex(CP_BASE+s[0]) for s in sites]}")

    manifest = {
        "$schema": "../../schemas/alext-manifest.schema.json",
        "format": "alext/1",
        "id": "maximapple.distcomp",
        "name": "Lens Distortion Comp. Unlock (Volatile CP)",
        "version": "1.0.0",
        "category": "sensor",
        "summary": "Patches 3 volatile Thumb-2 ldrb instructions in cpapp-b.bin RAM (Core API 4) across all 16 BIONZ XR bodies to evaluate distortion comp. as 0x11 without writing NVRAM.",
        "authors": [{"name": "Maximapple"}],
        "licence": "GPL-3.0-only",
        "based_on": [{
            "what": "Volatile Thumb-2 replacement for NVRAM-saved backup byte +0xb7 in cpapp-b.bin",
            "by": "Maximapple",
            "licence": "GPL-3.0-only",
            "changes": "Never writes the NVRAM-saved backup block; patches only the 3 volatile Thumb-2 load instructions across 16 BIONZ XR bodies.",
        }],
        "class": "code",
        "when": ["session", "wake"],
        "routes": ["card", "ram"],
        "targets": targets,
    }
    (ext_dir / "extension.json").write_text(json.dumps(manifest, indent=2) + "\n")
    readme = [
        "# Lens Distortion Compensation Unlock (`maximapple.distcomp`)",
        "",
        "**Status: OFFLINE-EMULATED ONLY — not yet run on physical hardware.**",
        "",
        "Patches 3 volatile Thumb-2 `ldrb.w ..., [rX, #0xb7]` instructions in `cpapp-b.bin` RAM (`space: \"cp\"`, Core API 4) to `mov.w rX, #0x11` across all 16 unpacked BIONZ XR bodies.",
        "",
        "## Safety Design",
        "",
        "The backup byte read at `+0xb7` lies inside Sony's NVRAM-saved backup block. This extension **never writes that NVRAM block**; it changes only the 3 volatile Thumb-2 instructions in RAM so a cold boot (battery pull) returns the camera cleanly to stock.",
        "",
        "> **Developer mode & coprocessor windows:** Because `space: \"cp\"` writes outside `appFw.so`, each body's `platform.json` must declare matching `inputs.coprocessor.windows` (Core API 4) before building a card/RAM bundle. No `platform.json` was modified by this extension.",
        "",
        "## Required `platform.json` Coprocessor Windows",
        "",
        "| Body | 64-byte aligned windows | Aligned words |",
        "|---|---|---|",
        *win_rows,
        "",
        "## Regenerate & Emulate",
        "",
        "```bash",
        "python src/gen_distcomp_alpk.py /path/to/fw_root catalogue/cameras extensions/maximapple.distcomp",
        "```",
        "",
        "Every target (`16/16`) passed offline Unicorn Thumb-2 emulation (stock reads `+0xb7`, patched forces `0x11` with zero reads/writes to `+0xb7`). None has run on a camera yet.",
    ]
    (ext_dir / "README.md").write_text("\n".join(readme) + "\n")


if __name__ == "__main__":
    main()
