#!/usr/bin/env python3
"""Generate alext/1 target files for maximapple.lens-af from unpacked CPAPP-B.BIN files.

Method: xcsilent/a7iv-video-extensions commit ad4f4d6 (4-byte bypass of cp_Mount_IsModelIdFiltered).
Replaces the first 4 bytes of cp_Mount_IsModelIdFiltered (movw r0, #lo) with Thumb-2
`movs r0, #0; bx lr` (00 20 70 47), disabling all model_id >= 0xC000 third-party lens
compatibility filter gates in volatile CP RAM while keeping the body's normal protocol mask.

Usage:
    python3 src/generate.py --fw-root /path/to/unpacked_fw --out-dir .
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import struct
from pathlib import Path

BASE_DEFAULT = 0x108000
PATCH_NEW = bytes.fromhex("00207047")  # movs r0, #0; bx lr

# Exact 38-byte core of UpdateModelIdFilter right before cp_Mount_IsModelIdFiltered:
#   lsrs r2, r0, #14; bfc r0, #12, #20; movw ip, #0xfff; movs r3, #0; cmp r0, ip;
#   mov.w r0, #0; it ne; movne r0, #1; cmp r2, #2; it hi; movhi r3, #1;
#   ands r0, r3; b +0; movs r0, #1; strb r0, [r1]; bx lr
CORE_SIG = bytes.fromhex(
    "820b6ff31f3040f6ff7c002360454ff0000018bf0120022a88bf0123184000e0012008707047"
)

BODY_META = {
    "a1_400":      ("ILCE-1",     "4.00", "39185_14.2025110501", "lenscmp_a1"),
    "a1m2_400":    ("ILCE-1M2",   "4.00", "34023_06.2025100701", "lenscmp_a1m2"),
    "a6700_200":   ("ILCE-6700",  "2.00", "32001_06.2025052401", "lenscmp_a6700"),
    "a7c2_201":    ("ILCE-7CM2",  "2.01", "32014_05.2025101101", "lenscmp_a7cm2"),
    "a7cr_201":    ("ILCE-7CR",   "2.01", "32013_05.2025101101", "lenscmp_a7cr"),
    "a7iv_602":    ("ILCE-7M4",   "6.02", "30181_18.2026041801", "lenscmp_a7m4"),
    "a7r5_400":    ("ILCE-7RM5",  "4.00", "31180_08.2025103103", "lenscmp_a7rm5"),
    "a7s3_501":    ("ILCE-7SM3",  "5.01", "39183_16.2026041504", "lenscmp_a7sm3"),
    "a9m3_400":    ("ILCE-9M3",   "4.00", "32005_07.2025101101", "lenscmp_a9m3"),
    "fx2_101":     ("ILME-FX2",   "1.01", "45002_02.2025101101", "lenscmp_fx2"),
    "fx30_601":    ("ILME-FX30",  "6.01", "31182_15.2025122501", "lenscmp_fx30"),
    "fx3_702":     ("ILME-FX3",   "7.02", "39180_21.2025122503", "lenscmp_fx3"),
    "fx3a_202":    ("ILME-FX3A",  "2.02", "39181_05.2025122504", "lenscmp_fx3a"),
    "fx6_602":     ("ILME-FX6",   "6.02", "49186_18.2026091001", "lenscmp_fx6"),
    "zve10m2_102": ("ZV-E10M2",   "1.02", "33002_03.2025101101", "lenscmp_zve10m2"),
    "zve1_202":    ("ZV-E1",      "2.02", "32000_08.2025101101", "lenscmp_zve1"),
}


def get_cp_path(body_dir: Path) -> Path | None:
    for p in sorted(body_dir.rglob("*")):
        if p.is_file() and p.name.lower() == "cpapp-b.bin":
            return p
    return None


def get_base(data: bytes) -> int:
    w0, w1, w2, w3 = struct.unpack_from("<4I", data, 0)
    if w0 == 0xE59F1004 and w1 == 0xE2811004 and w2 == 0xE1A0F001:
        return w3 - 0x0C
    return BASE_DEFAULT


def decode_movw_movt(buf: bytes, off: int) -> tuple[int, int] | None:
    h1, h2, h3, h4 = struct.unpack_from("<4H", buf, off)
    if (h1 & 0xFBF0) != 0xF240 or (h3 & 0xFBF0) != 0xF2C0:
        return None
    rd1 = (h2 >> 8) & 0xF
    rd2 = (h4 >> 8) & 0xF
    if rd1 != rd2:
        return None

    def imm16(ha: int, hb: int) -> int:
        return ((ha & 0xF) << 12) | (((ha >> 10) & 1) << 11) | (((hb >> 12) & 7) << 8) | (hb & 0xFF)

    return rd1, (imm16(h3, h4) << 16) | imm16(h1, h2)


def find_site(data: bytes) -> dict | None:
    hits = [m.start() for m in re.finditer(re.escape(CORE_SIG), data)]
    if len(hits) != 1:
        return None
    core_off = hits[0]
    base = get_base(data)
    getter_off = core_off + len(CORE_SIG)
    dec = decode_movw_movt(data, getter_off)
    if dec is None or dec[0] != 0:
        return None
    if data[getter_off + 8 : getter_off + 12] != bytes.fromhex("00787047"):
        return None
    return {
        "base": base,
        "core_va": base + core_off,
        "getter_off": getter_off,
        "getter_va": base + getter_off,
        "flag_va": dec[1],
        "guard_pre_va": base + getter_off - 8,
        "guard_pre_hex": data[getter_off - 8 : getter_off].hex(),
        "guard_post_va": base + getter_off + 4,
        "guard_post_hex": data[getter_off + 4 : getter_off + 12].hex(),
        "old_hex": data[getter_off : getter_off + 4].hex(),
        "new_hex": PATCH_NEW.hex(),
        "cp_sha256": hashlib.sha256(data).hexdigest(),
        "cp_size": len(data),
    }


def make_target_json(model: str, fw: str, version_txt: str, mod_name: str, site: dict) -> dict:
    return {
        "$schema": "../../../schemas/alext-target.schema.json",
        "model": model,
        "firmware": fw,
        "version_txt": version_txt,
        "core_api_min": 4,
        "modules": [
            {
                "name": f"{mod_name}_v1",
                "kind": "patchset",
                "ops": [
                    {
                        "op": "guard",
                        "space": "cp",
                        "addr": f"0x{site['guard_pre_va']:x}",
                        "bytes": site["guard_pre_hex"],
                    },
                    {
                        "op": "guard",
                        "space": "cp",
                        "addr": f"0x{site['guard_post_va']:x}",
                        "bytes": site["guard_post_hex"],
                    },
                    {
                        "op": "write",
                        "space": "cp",
                        "addr": f"0x{site['getter_va']:x}",
                        "old": site["old_hex"],
                        "new": site["new_hex"],
                    },
                ],
            }
        ],
    }


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--fw-root", type=Path, required=True)
    ap.add_argument("--out-dir", type=Path, required=True)
    args = ap.parse_args()

    targets_dir = args.out_dir / "targets"
    targets_dir.mkdir(parents=True, exist_ok=True)
    for body_key, (model, fw, vtxt, mod_name) in sorted(BODY_META.items()):
        cp = get_cp_path(args.fw_root / body_key)
        if cp is None:
            continue
        site = find_site(cp.read_bytes())
        if site is None:
            print(f"SKIP {model} {fw}: cp_Mount_IsModelIdFiltered not present")
            continue
        out = targets_dir / f"{model}_{fw}.json"
        out.write_text(json.dumps(make_target_json(model, fw, vtxt, mod_name, site), indent=2) + "\n")
        print(f"WROTE {out.name}: VA=0x{site['getter_va']:08x} flag=0x{site['flag_va']:08x}")


if __name__ == "__main__":
    main()
