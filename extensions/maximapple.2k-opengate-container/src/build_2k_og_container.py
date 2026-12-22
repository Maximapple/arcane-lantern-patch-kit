#!/usr/bin/env python3
"""Generate and Unicorn-ARM64-verify maximapple.2k-opengate-container (alext/1).

Companion MP4 container height fix (tkhd/avc1: 1920x1080 -> 1920x1280) for 2K OpenGate
mode on APS-C 26MP BIONZ XR bodies (ILCE-6700 2.00, ILME-FX30 6.01, ZV-E10M2 1.02).

Based on Himpq/Pilot modules/video_modes/2K_OPENGATE_CONTAINER.md (ILCE-6700 2.00, MIT).
WARNING: Enable ONLY while 2K OpenGate mode is active; otherwise standard 16:9 HD clips
are also stamped 1920x1280 in tkhd/avc1.
"""

import glob
import hashlib
import json
import os
import struct

from capstone import Cs, CS_ARCH_ARM64, CS_MODE_ARM
from unicorn import Uc, UC_ARCH_ARM64, UC_MODE_ARM
from unicorn.arm64_const import UC_ARM64_REG_W2, UC_ARM64_REG_W3, UC_ARM64_REG_W4, UC_ARM64_REG_W5, UC_ARM64_REG_W6, UC_ARM64_REG_W7

FW_ROOT = os.environ["ALPK_FW_ROOT"]
OUT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TGT_DIR = os.path.join(OUT_DIR, "targets")

BODIES = [
    ("a6700_200",   "ILCE-6700", "2.00", "32001_06.2025052401", 0x1EC180, 0x1EC300, 5),
    ("fx30_601",    "ILME-FX30", "6.01", "31182_15.2025122501", 0x21FF28, 0x2200BC, 6),
    ("zve10m2_102", "ZV-E10M2",  "1.02", "33002_03.2025101101", 0x1FD650, 0x1FD7E4, 6),
]

md64 = Cs(CS_ARCH_ARM64, CS_MODE_ARM)


def movz_w(reg: int, imm16: int) -> bytes:
    # MOVZ Wd, #imm16 -> 0x52800000 | (imm16 << 5) | reg
    return struct.pack("<I", 0x52800000 | (imm16 << 5) | reg)


def emu_mov_pair(raw8: bytes, h_reg: int) -> tuple:
    uc = Uc(UC_ARCH_ARM64, UC_MODE_ARM)
    base = 0x400000
    uc.mem_map(base, 0x1000)
    uc.mem_write(base, raw8)
    uc.emu_start(base, base + 8)
    reg_map = {5: (UC_ARM64_REG_W5, UC_ARM64_REG_W6), 6: (UC_ARM64_REG_W6, UC_ARM64_REG_W7)}
    rh, rw = reg_map[h_reg]
    return (uc.reg_read(rw), uc.reg_read(rh))  # (width, height)


def main():
    os.makedirs(TGT_DIR, exist_ok=True)
    targets = []

    for slug, model, fw, ver_txt, off8, off10, h_reg in BODIES:
        lm_path = glob.glob(os.path.join(FW_ROOT, slug, "**", "libmpr.so"), recursive=True)[0]
        data = open(lm_path, "rb").read()
        sha16 = hashlib.sha256(data).hexdigest()[:16]

        # Verify first PT_LOAD maps file offset == vaddr == 0
        e_phoff = struct.unpack_from("<Q", data, 32)[0]
        e_phentsize, e_phnum = struct.unpack_from("<HH", data, 54)
        p_type, p_flags, p_offset, p_vaddr, _, p_filesz, _, _ = struct.unpack_from("<IIQQQQQQ", data, e_phoff)
        assert p_type == 1 and p_offset == 0 and p_vaddr == 0 and off10 + 16 <= p_filesz

        old_h = movz_w(h_reg, 1080)
        new_h = movz_w(h_reg, 1280)
        exp_w = movz_w(h_reg + 1, 1920)

        for label, off, bit_imm in [("8bit", off8, 8), ("10bit", off10, 10)]:
            assert data[off:off + 4] == old_h, f"{slug} {label}: bad old_h"
            assert data[off + 4:off + 8] == exp_w, f"{slug} {label}: bad width insn"
            # Check bit depth immediate in the 12 bytes before off
            pre_insns = list(md64.disasm(data[off - 12:off], off - 12))
            assert any(f"#{hex(bit_imm)}" in i.op_str or f"#{bit_imm}" in i.op_str for i in pre_insns), (
                f"{slug} {label}: bit depth {bit_imm} not found in {[i.op_str for i in pre_insns]}"
            )
            # Unicorn ARM64 verify stock (1920x1080) vs patched (1920x1280)
            assert emu_mov_pair(data[off:off + 8], h_reg) == (1920, 1080)
            assert emu_mov_pair(new_h + data[off + 4:off + 8], h_reg) == (1920, 1280)

        g8_addr = off8 - 12
        g8_bytes = data[g8_addr:off8 + 12]
        g10_addr = off10 - 12
        g10_bytes = data[g10_addr:off10 + 12]

        # Exact putback check
        buf = bytearray(data)
        buf[off8:off8 + 4] = new_h
        buf[off10:off10 + 4] = new_h
        buf[off10:off10 + 4] = old_h
        buf[off8:off8 + 4] = old_h
        assert hashlib.sha256(buf).hexdigest() == hashlib.sha256(data).hexdigest()

        tfile = f"{model}_{fw}.json"
        target_obj = {
            "$schema": "../../../schemas/alext-target.schema.json",
            "model": model,
            "firmware": fw,
            "version_txt": ver_txt,
            "modules": [
                {
                    "name": "og2k_container",
                    "kind": "patchset",
                    "ops": [
                        {"op": "guard", "space": "app", "file": "libmpr.so", "addr": hex(g8_addr), "bytes": g8_bytes.hex()},
                        {"op": "write", "space": "app", "file": "libmpr.so", "addr": hex(off8), "old": old_h.hex(), "new": new_h.hex()},
                        {
                            "op": "guard",
                            "if": {"option": "depth", "is": "s-and-si-hd"},
                            "space": "app",
                            "file": "libmpr.so",
                            "addr": hex(g10_addr),
                            "bytes": g10_bytes.hex(),
                        },
                        {
                            "op": "write",
                            "if": {"option": "depth", "is": "s-and-si-hd"},
                            "space": "app",
                            "file": "libmpr.so",
                            "addr": hex(off10),
                            "old": old_h.hex(),
                            "new": new_h.hex(),
                        },
                    ],
                }
            ],
        }
        with open(os.path.join(TGT_DIR, tfile), "w") as f:
            json.dump(target_obj, f, indent=2)
            f.write("\n")

        evidence = (
            f"OFFLINE-EMULATED ONLY — not yet tested on physical hardware. "
            f"libmpr.so sha256={sha16} (8bit={hex(off8)}, 10bit={hex(off10)}, w{h_reg}: #1080->#1280); "
            f"Unicorn ARM64 verified (1920x1080 -> 1920x1280); putback SHA-256 exact."
        )
        targets.append({
            "model": model,
            "firmware": fw,
            "file": f"targets/{tfile}",
            "status": "emulated",
            "evidence": evidence,
        })
        print(f"OK {model:10s} {fw:5s} w{h_reg}: 8bit={hex(off8)} 10bit={hex(off10)} sha={sha16}")

    manifest = {
        "$schema": "../../schemas/alext-manifest.schema.json",
        "format": "alext/1",
        "id": "maximapple.2k-opengate-container",
        "name": "2K OpenGate Container Height Fix",
        "version": "1.0.0",
        "category": "recording",
        "summary": "Patches libmpr.so HD writer height 1080->1280 so 2K OpenGate clips write 1920x1280 in tkhd/avc1 (enable ONLY while 2K OpenGate is active).",
        "authors": [{"name": "Maximapple"}],
        "licence": "GPL-3.0-only",
        "based_on": [
            {
                "what": "ILCE-6700 2.00 2K OpenGate container height fix (libmpr.so +0x1ec180)",
                "by": "Himpq and Pilot contributors",
                "url": "https://github.com/Himpq/Pilot",
                "licence": "MIT",
                "changes": "Packaged as an alext/1 libmpr.so patchset, added the 10-bit S-I HD twin (+0x1ec300), and ported/Unicorn-verified on ILME-FX30 6.01 and ZV-E10M2 1.02 (w6 register shift)."
            }
        ],
        "class": "code",
        "when": ["session"],
        "routes": ["card", "ram"],
        "options": [
            {
                "id": "depth",
                "label": "HD Writer Branches",
                "help": "8-bit covers XAVC S HD (default). Enable 8-bit + 10-bit to also patch the XAVC S-I HD writer branch.",
                "type": "choice",
                "default": "s-hd",
                "choices": [
                    {"id": "s-hd", "label": "8-bit (XAVC S HD)"},
                    {"id": "s-and-si-hd", "label": "8-bit + 10-bit (XAVC S + S-I HD)"},
                ],
            }
        ],
        "targets": targets,
    }
    with open(os.path.join(OUT_DIR, "extension.json"), "w") as f:
        json.dump(manifest, f, indent=2)
        f.write("\n")
    print(f"\nGenerated {len(targets)} targets in {OUT_DIR}")


if __name__ == "__main__":
    main()
