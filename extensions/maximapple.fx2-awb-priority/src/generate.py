#!/usr/bin/env python3
"""Generate alext/1 target files for maximapple.fx2-awb-priority from unpacked CPAPP-B.BIN files.

Method: Erlla/sony-a7m4-custom-firmware Method 10 (AWB priority read-site override).
Overrides the two LDRB.W instructions reading BK4 record 0x02A40000 offsets +0x930 (White)
and +0x931 (Ambience) with flag-preserving MOV.W immediates in volatile CP RAM code.
Does NOT modify BK4 backup record 0x02A40000, colour item 0x02A4000D, or flash storage.

Presets:
  - erlla-97:     Ambience=-1 (0xFF), Standard=0, White=97 (0x61) -> local coeffs 254/256/450
  - fx2-stock-88: Ambience=-1 (0xFF), Standard=0, White=88 (0x58) -> local coeffs 254/256/432

Note: Official ILME-FX2 1.01 BK4 stock is Ambience=-1, Standard=0, White=88 (not 97).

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

BODY_META = {
    "a1_400":      ("ILCE-1",     "4.00", "39185_14.2025110501", "fx2awb_a1"),
    "a1m2_400":    ("ILCE-1M2",   "4.00", "34023_06.2025100701", "fx2awb_a1m2"),
    "a6700_200":   ("ILCE-6700",  "2.00", "32001_06.2025052401", "fx2awb_a6700"),
    "a7c2_201":    ("ILCE-7CM2",  "2.01", "32014_05.2025101101", "fx2awb_a7cm2"),
    "a7cr_201":    ("ILCE-7CR",   "2.01", "32013_05.2025101101", "fx2awb_a7cr"),
    "a7iv_602":    ("ILCE-7M4",   "6.02", "30181_18.2026041801", "fx2awb_a7m4"),
    "a7r5_400":    ("ILCE-7RM5",  "4.00", "31180_08.2025103103", "fx2awb_a7rm5"),
    "a7s3_501":    ("ILCE-7SM3",  "5.01", "39183_16.2026041504", "fx2awb_a7sm3"),
    "a9m3_400":    ("ILCE-9M3",   "4.00", "32005_07.2025101101", "fx2awb_a9m3"),
    "fx30_601":    ("ILME-FX30",  "6.01", "31182_15.2025122501", "fx2awb_fx30"),
    "fx3_702":     ("ILME-FX3",   "7.02", "39180_21.2025122503", "fx2awb_fx3"),
    "fx3a_202":    ("ILME-FX3A",  "2.02", "39181_05.2025122504", "fx2awb_fx3a"),
    "fx6_602":     ("ILME-FX6",   "6.02", "49186_18.2026091001", "fx2awb_fx6"),
    "zve10m2_102": ("ZV-E10M2",   "1.02", "33002_03.2025101101", "fx2awb_zve10m2"),
    "zve1_202":    ("ZV-E1",      "2.02", "32000_08.2025101101", "fx2awb_zve1"),
}

# Match:
#   +0x00: ldrb.w rD, [rB, #0x930]   (9<B> f8 30 <D>9)
#   +0x04: ldrb.w rE, [rB, #0x932]   (9<B> f8 32 <E>9)
#   +0x08: b +0x0c                   (06 e0)
#   +0x0a: ldrb.w rD, [rB, #0x931]   (9<B> f8 31 <D>9)
#   +0x0e: ldrb.w rE, [rB, #0x933]   (9<B> f8 33 <E>9)
#   +0x12: b +0x02                   (01 e0)
#   +0x14: movs rD, #0; movs rE, #0  (00 2<D> 00 2<E>)
AWB_SIG = re.compile(
    rb"([\x90-\x9f])\xf8\x30([\x00-\xff])"
    rb"\1\xf8\x32([\x00-\xff])"
    rb"\x06\xe0"
    rb"\1\xf8\x31\2"
    rb"\1\xf8\x33\3"
    rb"\x01\xe0"
    rb"\x00([\x20-\x27])\x00([\x20-\x27])",
    re.DOTALL,
)


def encode_movw_imm8(rd: int, imm8: int) -> bytes:
    """Encode Thumb-2 flag-preserving MOV.W rD, #imm8 (4f f0 <imm8> 0<rd>)."""
    if not (0 <= rd <= 12) or not (0 <= imm8 <= 0xFF):
        raise ValueError(f"Invalid MOV.W args: r{rd}, #{imm8}")
    hw1 = 0xF04F
    hw2 = (rd << 8) | imm8
    return struct.pack("<HH", hw1, hw2)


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


def find_site(data: bytes) -> dict | None:
    hits = list(AWB_SIG.finditer(data))
    if len(hits) != 1:
        return None
    m = hits[0]
    off = m.start()
    base = get_base(data)
    base_reg = data[off] & 0x0F
    dst_reg = (data[off + 3] >> 4) & 0x0F
    sec_reg = (data[off + 7] >> 4) & 0x0F
    if (data[off + 21] & 0x07) != dst_reg or (data[off + 23] & 0x07) != sec_reg:
        return None
    return {
        "base": base,
        "white_off": off,
        "white_va": base + off,
        "amb_off": off + 0x0A,
        "amb_va": base + off + 0x0A,
        "std_off": off + 0x14,
        "std_va": base + off + 0x14,
        "base_reg": f"r{base_reg}",
        "dst_reg": dst_reg,
        "sec_reg": sec_reg,
        "white_old_hex": data[off : off + 4].hex(),
        "amb_old_hex": data[off + 0x0A : off + 0x0E].hex(),
        "std_guard_hex": data[off + 0x14 : off + 0x18].hex(),
        "white_97_new_hex": encode_movw_imm8(dst_reg, 97).hex(),
        "white_88_new_hex": encode_movw_imm8(dst_reg, 88).hex(),
        "amb_m1_new_hex": encode_movw_imm8(dst_reg, 0xFF).hex(),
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
                        "addr": f"0x{site['std_va']:x}",
                        "bytes": site["std_guard_hex"],
                    },
                    {
                        "op": "write",
                        "if": {"option": "preset", "is": "erlla-97"},
                        "space": "cp",
                        "addr": f"0x{site['white_va']:x}",
                        "old": site["white_old_hex"],
                        "new": site["white_97_new_hex"],
                    },
                    {
                        "op": "write",
                        "if": {"option": "preset", "is": "erlla-97"},
                        "space": "cp",
                        "addr": f"0x{site['amb_va']:x}",
                        "old": site["amb_old_hex"],
                        "new": site["amb_m1_new_hex"],
                    },
                    {
                        "op": "write",
                        "if": {"option": "preset", "is": "fx2-stock-88"},
                        "space": "cp",
                        "addr": f"0x{site['white_va']:x}",
                        "old": site["white_old_hex"],
                        "new": site["white_88_new_hex"],
                    },
                    {
                        "op": "write",
                        "if": {"option": "preset", "is": "fx2-stock-88"},
                        "space": "cp",
                        "addr": f"0x{site['amb_va']:x}",
                        "old": site["amb_old_hex"],
                        "new": site["amb_m1_new_hex"],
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
            raise RuntimeError(f"AWB priority site not uniquely matched on {model} {fw}")
        out = targets_dir / f"{model}_{fw}.json"
        out.write_text(json.dumps(make_target_json(model, fw, vtxt, mod_name, site), indent=2) + "\n")
        print(f"WROTE {out.name}: W=0x{site['white_va']:08x} A=0x{site['amb_va']:08x} r{site['dst_reg']}=[{site['base_reg']},#0x930/931]")


if __name__ == "__main__":
    main()
