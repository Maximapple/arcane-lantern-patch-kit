#!/usr/bin/env python3
"""Reproducible builder for maximapple.og-remaintime-300m alext/1 targets (15 bodies).

Builds a 100-byte ARM64 tail-cave stub in libmpr.so that intercepts only the
main-video GetVideoBitrate BL inside MovieRemain::CalcRecordableTime (+0x68),
returning 300,000 kbps strictly for the 11 bumped 300 Mbps Open Gate / HBR
(VideoParamComb, FrameRate, VQuality) tuples and tail-branching to stock
GetVideoBitrate for everything else.

Usage:
    python3 src/build_og_remaintime_300m.py --fw-root <unpacked_fw_root> --out targets
"""

import argparse
import glob
import hashlib
import json
import os
import struct

BUMPED_300M_TUPLES = [
    # (VideoParamComb, FrameRate, VQuality, av_profile_key, label)
    (0, 2, 12, 3, "AVC 4:2:0 8b 25p 100M->300M"),
    (0, 0, 12, 4, "AVC 4:2:0 8b 23.98p 100M->300M"),
    (2, 2, 37, 102501, "AVC 4:2:2 10b 25p 140M->300M"),
    (2, 0, 37, 102600, "AVC 4:2:2 10b 23.98p 140M->300M"),
    (2, 2, 22, 102409, "AVC 4:2:2 10b 25p 200M->300M"),
    (2, 0, 22, 102410, "AVC 4:2:2 10b 23.98p 200M->300M"),
    (2, 0, 12, 102607, "AVC 4:2:2 10b 23.98p 100M->300M"),
    (5, 2, 12, 101901, "HEVC 4:2:0 10b 25p 100M->300M"),
    (5, 0, 12, 102000, "HEVC 4:2:0 10b 23.98p 100M->300M"),
    (7, 2, 37, 101609, "HEVC 4:2:2 10b 25p 140M->300M"),
    (7, 0, 12, 101702, "HEVC 4:2:2 10b 23.98p 100M->300M"),
]

TARGETS = [
    # --- Wave 26F (existing 6 targets) ---
    {
        "dir": "a7iv_602",
        "wave": "26f",
        "model": "ILCE-7M4",
        "firmware": "6.02",
        "version_txt": "30181_18.2026041801",
        "sha256_prefix": "1a7a8007828810f9",
        "module": "og_rt300_a7iv",
        "calc_va": 0x12C250,
        "hook_va": 0x12C2B8,
        "gvb_plt": 0x07CA80,
        "gvb_va": 0x2C9270,
        "gvb_tbl": 0x2E8F70,
        "cave_va": 0x2E9E44,
    },
    {
        "dir": "a7c2_201",
        "wave": "26f",
        "model": "ILCE-7CM2",
        "firmware": "2.01",
        "version_txt": "32014_05.2025101101",
        "sha256_prefix": "4fb6d886c1ac6203",
        "module": "og_rt300_a7c2",
        "calc_va": 0x12B0E8,
        "hook_va": 0x12B150,
        "gvb_plt": 0x07CAD0,
        "gvb_va": 0x2C3B54,
        "gvb_tbl": 0x2E3628,
        "cave_va": 0x2E4700,
    },
    {
        "dir": "fx2_101",
        "wave": "26f",
        "model": "ILME-FX2",
        "firmware": "1.01",
        "version_txt": "45002_02.2025101101",
        "sha256_prefix": "c749bfaf0bf66421",
        "module": "og_rt300_fx2",
        "calc_va": 0x12B284,
        "hook_va": 0x12B2EC,
        "gvb_plt": 0x07CAD0,
        "gvb_va": 0x2C3CAC,
        "gvb_tbl": 0x2E3788,
        "cave_va": 0x2E4800,
    },
    {
        "dir": "zve1_202",
        "wave": "26f",
        "model": "ZV-E1",
        "firmware": "2.02",
        "version_txt": "32000_08.2025101101",
        "sha256_prefix": "e45dde41291cf45d",
        "module": "og_rt300_zve1",
        "calc_va": 0x116B70,
        "hook_va": 0x116BD8,
        "gvb_plt": 0x074AC0,
        "gvb_va": 0x2A8E9C,
        "gvb_tbl": 0x2C71C0,
        "cave_va": 0x2C7EE0,
    },
    {
        "dir": "a7s3_501",
        "wave": "26f",
        "model": "ILCE-7SM3",
        "firmware": "5.01",
        "version_txt": "39183_16.2026041504",
        "sha256_prefix": "59ea134f5a401663",
        "module": "og_rt300_a7s3",
        "calc_va": 0x12C8B8,
        "hook_va": 0x12C920,
        "gvb_plt": 0x07CD30,
        "gvb_va": 0x2CA3B4,
        "gvb_tbl": 0x2EA0D0,
        "cave_va": 0x2EAF9C,
    },
    {
        "dir": "fx3_702",
        "wave": "26f",
        "model": "ILME-FX3",
        "firmware": "7.02",
        "version_txt": "39180_21.2025122503",
        "sha256_prefix": "9aeef3b9edb3d011",
        "module": "og_rt300_fx3",
        "calc_va": 0x12A18C,
        "hook_va": 0x12A1F4,
        "gvb_plt": 0x07CF70,
        "gvb_va": 0x2C0CE0,
        "gvb_tbl": 0x2E0A70,
        "cave_va": 0x2E1930,
    },
    # --- Wave 28B (5 targets) ---
    {
        "dir": "fx3a_202",
        "wave": "28b",
        "model": "ILME-FX3A",
        "firmware": "2.02",
        "version_txt": "39181_05.2025122504",
        "sha256_prefix": "db4e1734f0f40f73",
        "module": "og_rt300_fx3a",
        "calc_va": 0x12A18C,
        "hook_va": 0x12A1F4,
        "gvb_plt": 0x07CF70,
        "gvb_va": 0x2C0CE0,
        "gvb_tbl": 0x2E0A70,
        "cave_va": 0x2E1930,
    },
    {
        "dir": "fx30_601",
        "wave": "28b",
        "model": "ILME-FX30",
        "firmware": "6.01",
        "version_txt": "31182_15.2025122501",
        "sha256_prefix": "2ba4e927c2f9eef1",
        "module": "og_rt300_fx30",
        "calc_va": 0x12A18C,
        "hook_va": 0x12A1F4,
        "gvb_plt": 0x07CF70,
        "gvb_va": 0x2C0D0C,
        "gvb_tbl": 0x2E0AA0,
        "cave_va": 0x2E195C,
    },
    {
        "dir": "zve10m2_102",
        "wave": "28b",
        "model": "ZV-E10M2",
        "firmware": "1.02",
        "version_txt": "33002_03.2025101101",
        "sha256_prefix": "8adab656b6ee3e2c",
        "module": "og_rt300_zve10m2",
        "calc_va": 0x112928,
        "hook_va": 0x112990,
        "gvb_plt": 0x074240,
        "gvb_va": 0x29E204,
        "gvb_tbl": 0x2BC228,
        "cave_va": 0x2BCF54,
    },
    {
        "dir": "a6700_200",
        "wave": "28b",
        "model": "ILCE-6700",
        "firmware": "2.00",
        "version_txt": "32001_06.2025052401",
        "sha256_prefix": "95756ae25a7ca0fb",
        "module": "og_rt300_a6700",
        "calc_va": 0x107FC0,
        "hook_va": 0x108028,
        "gvb_plt": 0x070A30,
        "gvb_va": 0x27649C,
        "gvb_tbl": 0x2908B8,
        "cave_va": 0x291484,
    },
    {
        "dir": "a7r5_400",
        "wave": "28b",
        "model": "ILCE-7RM5",
        "firmware": "4.00",
        "version_txt": "31180_08.2025103103",
        "sha256_prefix": "ba1aa289a142c2d0",
        "module": "og_rt300_a7r5",
        "calc_va": 0x12BA1C,
        "hook_va": 0x12BA84,
        "gvb_plt": 0x07CD30,
        "gvb_va": 0x2C760C,
        "gvb_tbl": 0x2E73D0,
        "cave_va": 0x2E82A4,
    },
    # --- 16-body expansion (4 targets) ---
    {
        "dir": "a1_400",
        "wave": "exp15",
        "model": "ILCE-1",
        "firmware": "4.00",
        "version_txt": "39185_14.2025110501",
        "sha256_prefix": "bf2bb4f92dbec60c",
        "module": "og_rt300_a1",
        "calc_va": 0x1281E4,
        "hook_va": 0x12824C,
        "gvb_plt": 0x07C2E0,
        "gvb_va": 0x2C35EC,
        "gvb_tbl": 0x2E31C8,
        "cave_va": 0x2E40A4,
    },
    {
        "dir": "a1m2_400",
        "wave": "exp15",
        "model": "ILCE-1M2",
        "firmware": "4.00",
        "version_txt": "34023_06.2025100701",
        "sha256_prefix": "a19209d3e40fbfac",
        "module": "og_rt300_a1m2",
        "calc_va": 0x12D3F8,
        "hook_va": 0x12D460,
        "gvb_plt": 0x07DA20,
        "gvb_va": 0x2C8C58,
        "gvb_tbl": 0x2E8940,
        "cave_va": 0x2E9814,
    },
    {
        "dir": "a7cr_201",
        "wave": "exp15",
        "model": "ILCE-7CR",
        "firmware": "2.01",
        "version_txt": "32013_05.2025101101",
        "sha256_prefix": "f6f8682705bff072",
        "module": "og_rt300_a7cr",
        "calc_va": 0x12B0E8,
        "hook_va": 0x12B150,
        "gvb_plt": 0x07CAD0,
        "gvb_va": 0x2C3B54,
        "gvb_tbl": 0x2E3628,
        "cave_va": 0x2E4534,
    },
    {
        "dir": "a9m3_400",
        "wave": "exp15",
        "model": "ILCE-9M3",
        "firmware": "4.00",
        "version_txt": "32005_07.2025101101",
        "sha256_prefix": "b06e09a6bccb70e5",
        "module": "og_rt300_a9m3",
        "calc_va": 0x129798,
        "hook_va": 0x129800,
        "gvb_plt": 0x07C2F0,
        "gvb_va": 0x2C4014,
        "gvb_tbl": 0x2E3F38,
        "cave_va": 0x2E4DD4,
    },
]

TARGET_KBPS = 300000  # 0x000493e0


def enc_b(from_va: int, to_va: int, link: bool = False) -> int:
    diff = to_va - from_va
    assert (diff & 3) == 0, f"unaligned branch 0x{from_va:x} -> 0x{to_va:x}"
    imm26 = diff >> 2
    assert -(1 << 25) <= imm26 < (1 << 25), f"branch out of range: {diff}"
    op = 0x94000000 if link else 0x14000000
    return op | (imm26 & 0x03FFFFFF)


def enc_b_cond(from_va: int, to_va: int, cond: int) -> int:
    diff = to_va - from_va
    assert (diff & 3) == 0
    imm19 = diff >> 2
    assert -(1 << 18) <= imm19 < (1 << 18)
    return 0x54000000 | ((imm19 & 0x7FFFF) << 5) | (cond & 0xF)


def enc_adr(rd: int, from_va: int, to_va: int) -> int:
    diff = to_va - from_va
    assert -(1 << 20) <= diff < (1 << 20)
    immlo = diff & 3
    immhi = (diff >> 2) & 0x7FFFF
    return 0x10000000 | (immlo << 29) | (immhi << 5) | (rd & 0x1F)


def enc_ldp_w_uoff(rt: int, rt2: int, rn: int, off: int) -> int:
    assert (off & 3) == 0 and -256 <= off <= 252
    imm7 = (off >> 2) & 0x7F
    return 0x29400000 | (imm7 << 15) | ((rt2 & 0x1F) << 10) | ((rn & 0x1F) << 5) | (rt & 0x1F)


def enc_orr_w(rd: int, rn: int, rm: int, shift_type: int = 0, imm6: int = 0) -> int:
    return (
        0x2A000000
        | ((shift_type & 3) << 22)
        | ((rm & 0x1F) << 16)
        | ((imm6 & 0x3F) << 10)
        | ((rn & 0x1F) << 5)
        | (rd & 0x1F)
    )


def enc_tst_w_fff0(rn: int) -> int:
    # ANDS wzr, wN, #0xfffffff0
    return 0x72000000 | (28 << 16) | (27 << 10) | ((rn & 0x1F) << 5) | 31


def enc_lsl_w(rd: int, rn: int, shift: int) -> int:
    immr = (-shift) & 31
    imms = 31 - shift
    return 0x53000000 | (immr << 16) | (imms << 10) | ((rn & 0x1F) << 5) | (rd & 0x1F)


def enc_movz_w(rd: int, imm16: int, hw: int = 0) -> int:
    return 0x52800000 | ((hw & 3) << 21) | ((imm16 & 0xFFFF) << 5) | (rd & 0x1F)


def enc_movk_w(rd: int, imm16: int, hw: int = 0) -> int:
    return 0x72800000 | ((hw & 3) << 21) | ((imm16 & 0xFFFF) << 5) | (rd & 0x1F)


def enc_ldrh_post(rt: int, rn: int, imm9: int) -> int:
    return 0x78400400 | ((imm9 & 0x1FF) << 12) | ((rn & 0x1F) << 5) | (rt & 0x1F)


def enc_cmp_w(rn: int, rm: int) -> int:
    return 0x6B000000 | ((rm & 0x1F) << 16) | ((rn & 0x1F) << 5) | 31


def enc_subs_w_imm(rd: int, rn: int, imm12: int) -> int:
    return 0x71000000 | ((imm12 & 0xFFF) << 10) | ((rn & 0x1F) << 5) | (rd & 0x1F)


def build_cave(cave_va: int, gvb_plt: int, tuples=BUMPED_300M_TUPLES) -> bytes:
    """Assemble the 100-byte ARM64 stub + 11x uint16 tuple table + 2 B pad."""
    n = len(tuples)
    assert n == 11, f"expected 11 tuples, got {n}"
    tbl_va = cave_va + 19 * 4
    loop_va = cave_va + 10 * 4
    stock_va = cave_va + 15 * 4
    hit_va = cave_va + 16 * 4

    insns = [
        enc_ldp_w_uoff(9, 10, 26, 0x0C),          # 0: ldp  w9, w10, [x26, #0xc]  (comb, fps)
        enc_orr_w(11, 9, 10),                      # 1: orr  w11, w9, w10
        enc_orr_w(11, 11, 0, shift_type=1, imm6=4),# 2: orr  w11, w11, w0, lsr #4
        enc_tst_w_fff0(11),                        # 3: tst  w11, #0xfffffff0
        enc_b_cond(cave_va + 16, stock_va, 1),     # 4: b.ne .stock
        enc_lsl_w(9, 9, 12),                       # 5: lsl  w9, w9, #12
        enc_orr_w(9, 9, 10, shift_type=0, imm6=8), # 6: orr  w9, w9, w10, lsl #8
        enc_orr_w(9, 9, 0),                        # 7: orr  w9, w9, w0
        enc_adr(12, cave_va + 32, tbl_va),         # 8: adr  x12, .tbl
        enc_movz_w(10, n),                         # 9: mov  w10, #11
        enc_ldrh_post(11, 12, 2),                  # 10: ldrh w11, [x12], #2
        enc_cmp_w(9, 11),                          # 11: cmp  w9, w11
        enc_b_cond(cave_va + 48, hit_va, 0),       # 12: b.eq .hit
        enc_subs_w_imm(10, 10, 1),                 # 13: subs w10, w10, #1
        enc_b_cond(cave_va + 56, loop_va, 1),      # 14: b.ne .loop
        enc_b(stock_va, gvb_plt, link=False),      # 15: b    <GetVideoBitrate_PLT>
        enc_movz_w(0, TARGET_KBPS & 0xFFFF, 0),    # 16: movz w0, #0x93e0
        enc_movk_w(0, TARGET_KBPS >> 16, 1),       # 17: movk w0, #4, lsl #16
        0xD65F03C0,                                # 18: ret
    ]
    code = b"".join(struct.pack("<I", w) for w in insns)
    keys = [((c << 12) | (f << 8) | v) for c, f, v, _, _ in tuples]
    tbl = b"".join(struct.pack("<H", k) for k in keys) + b"\x00\x00"
    blob = code + tbl
    assert len(blob) == 100, f"unexpected blob len {len(blob)}"
    return blob


def build_target_json(t: dict, fw_root: str) -> dict:
    hits = glob.glob(os.path.join(fw_root, t["dir"], "**", "libmpr.so"), recursive=True)
    if not hits:
        raise FileNotFoundError(f"libmpr.so not found for {t['dir']} under {fw_root}")
    data = open(hits[0], "rb").read()
    sha = hashlib.sha256(data).hexdigest()
    assert sha.startswith(t["sha256_prefix"]), f"{t['dir']} sha mismatch: {sha}"

    elf_hdr = data[0:16]
    hook_va = t["hook_va"]
    cave_va = t["cave_va"]
    calc_va = t["calc_va"]
    assert hook_va == calc_va + 0x68

    stock_bl = data[hook_va : hook_va + 4]
    expected_stock_bl = struct.pack("<I", enc_b(hook_va, t["gvb_plt"], link=True))
    assert stock_bl == expected_stock_bl, (
        f"{t['dir']} stock BL mismatch @ 0x{hook_va:x}: "
        f"{stock_bl.hex()} != {expected_stock_bl.hex()}"
    )

    new_bl = struct.pack("<I", enc_b(hook_va, cave_va, link=True))
    cave_blob = build_cave(cave_va, t["gvb_plt"])
    cave_old = data[cave_va : cave_va + len(cave_blob)]
    assert cave_old == b"\x00" * len(cave_blob), f"{t['dir']} cave @ 0x{cave_va:x} is not all zeros"

    guard_off = calc_va + 0x24
    guard_len = 0x44
    guard_bytes = data[guard_off : guard_off + guard_len]

    tbl = t["gvb_tbl"]
    for vq, exp in ((12, 100000), (37, 140000), (22, 200000), (16, 300000)):
        got, = struct.unpack_from("<I", data, tbl + (vq - 2) * 4)
        assert got == exp, f"{t['dir']} VQ={vq} table mismatch: {got} != {exp}"

    return {
        "$schema": "../../../schemas/alext-target.schema.json",
        "model": t["model"],
        "firmware": t["firmware"],
        "version_txt": t["version_txt"],
        "core_api_min": 1,
        "modules": [
            {
                "name": t["module"],
                "kind": "app-code",
                "ops": [
                    {
                        "op": "guard",
                        "space": "app",
                        "file": "libmpr.so",
                        "addr": "0x0",
                        "bytes": elf_hdr.hex(),
                    },
                    {
                        "op": "guard",
                        "space": "app",
                        "file": "libmpr.so",
                        "addr": hex(guard_off),
                        "bytes": guard_bytes.hex(),
                    },
                    {
                        "op": "write",
                        "space": "app",
                        "file": "libmpr.so",
                        "addr": hex(cave_va),
                        "old": cave_old.hex(),
                        "new": cave_blob.hex(),
                    },
                    {
                        "op": "write",
                        "space": "app",
                        "file": "libmpr.so",
                        "addr": hex(hook_va),
                        "old": stock_bl.hex(),
                        "new": new_bl.hex(),
                    },
                ],
            }
        ],
    }


def main() -> None:
    ap = argparse.ArgumentParser(description="Build maximapple.og-remaintime-300m alext/1 targets")
    ap.add_argument("--fw-root", required=True, help="Root directory containing unpacked camera firmwares")
    ap.add_argument("--out", default="targets", help="Output directory for target JSON files")
    ap.add_argument("--only-wave", default="", help="Optional filter (e.g. '28b')")
    args = ap.parse_args()

    os.makedirs(args.out, exist_ok=True)
    for t in TARGETS:
        if args.only_wave and t["wave"] != args.only_wave:
            continue
        doc = build_target_json(t, args.fw_root)
        out_path = os.path.join(args.out, f"{t['model']}_{t['firmware']}.json")
        with open(out_path, "w", encoding="utf-8") as f:
            json.dump(doc, f, indent=2)
            f.write("\n")
        print(
            f"wrote {out_path}  wave={t['wave']}  hook=0x{t['hook_va']:06x}  "
            f"cave=0x{t['cave_va']:06x}..0x{t['cave_va']+100:06x} (100 B)  plt=0x{t['gvb_plt']:06x}"
        )


if __name__ == "__main__":
    main()
