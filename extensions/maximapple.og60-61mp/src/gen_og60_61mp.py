#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
# Based on Arcane Lantern's helper/readcheck.c and @lynchseattle's a7rv-open-gate-test PR #10 (og60_a7r5_v6, ogfile2560_60p_a7r5_v1, encmem_a7r5_v1).
"""Reproducible generator and Unicorn verifier for maximapple.og60-61mp (alext/1).

Generates targets/ILCE-7RM5_4.00.json and targets/ILCE-7CR_2.01.json from unpacked
firmware binaries and the PR #10 A7R V 4.00 design JSONs, verifies every stock byte
and guard, and executes each body's own cpapp-b.bin drvparam calculator in Unicorn
Thumb (NTSC 60 Hz and PAL 50 Hz, stock and patched) to derive and verify the stored
drive-parameter record for mode 0x820 (index 21).

Usage:
  python -B src/gen_og60_61mp.py --fw-root <dir> --pr10-designs <dir> [--verify-only]

Zero live camera access. OFFLINE-EMULATED ONLY.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import struct
import sys
from pathlib import Path

BASE = 0x108000
HERE = Path(__file__).resolve().parent
EXT_DIR = HERE.parent
TARGETS_DIR = EXT_DIR / "targets"

# Verified firmware SHA-256 digests and structural parameters for both 61MP IMX455 bodies.
BODIES = {
    "ILCE-7RM5_4.00": {
        "model": "ILCE-7RM5",
        "firmware": "4.00",
        "fw_dir": "a7r5_400",
        "version_txt": "31180_08.2025103103",
        "sha256": {
            "cpapp-b.bin": "3269bf62426339791fcfbe8529698cd4accbe6c3d2ea61cd7c368a90ab7ee7c8",
            "av-cam.bin": "640740f3bbd7e20cf49be3288f496415b1d045020c5b9a46ea77fb187699ab04",
            "libmpr.so": "ba1aa289a142c2d0b41d0864a57a0d72a2c796de89c5caf215ebaf124143e9af",
        },
        # cpapp-b.bin drvparam pointer chain: imager -> ctrl -> +ctrl_drvparam -> obj -> +0x10 -> recs
        "imager_ptr": 0x1774E9C,
        "ctrl_drvparam": 0x690,
        "ctor_inline_off": 0x698,
        "ctor_start": 0x95EA60,
        "ctor_end": 0x95EAFA,
        "vt2": 0x9604FE,
        "recs_addr": 0x24D506C,
        "n_modes": 37,
        "rec_size": 0x160,
        "mode_index": 21,
        # 21 cpapp-b.bin site addresses (matches og60_a7r5_v6.json verbatim)
        "cp_addrs": [
            0xD13EE0, 0xD14A98, 0xD2AF08, 0xD2B178, 0xD58478,
            0xDB3914, 0xDB3CA0, 0xDB4214, 0xDB458C, 0xDB4BA8,
            0xEA49E4, 0xEA4F62, 0xEA52E8, 0xEA5542,
            0x11024EC, 0x1102504, 0x1102534, 0x110254C, 0x1102564, 0x110257C, 0x1102DC0,
        ],
        # Picture record (+0x948, +0x94c, +0x950) embedded table pointers
        "pic_ptrs_stock": (0xD2FCA8, 0xD2FE38, 0xD2FFC8),
        "pic_ptrs_new": (0x0, 0xD30158, 0xD30264),
        # av-cam.bin offsets
        "av_delta": 0x0,
        "av_unit": 0x38CEB4,
        "av_clip": 0x38ADD8,
        "av_desc": 0x38CF54,
        "av_cd_table": 0x326020,
        # libmpr.so g_videoParamComb height offsets (L19 prerequisite guards; applied = 0x0a00)
        "lm_comb_heights": [0x2D165E, 0x2D168E, 0x2D16D6, 0x2D1706],
        # Bytes within the stored record that distinguish NTSC/PAL x stock/design (from og60_a7r5_v6)
        "variant_guards": (0xEC, 0xED, 0xF0, 0xF1),
    },
    "ILCE-7CR_2.01": {
        "model": "ILCE-7CR",
        "firmware": "2.01",
        "fw_dir": "a7cr_201",
        "version_txt": "32013_05.2025101101",
        "sha256": {
            "cpapp-b.bin": "2160603247968bb1e620c06f1448bf56fea6e37cb077c780a99b83082c416d67",
            "av-cam.bin": "f14f6f89f6ee075c3b210255f4259bba0c10314ae80e794476b1ce3f6e637412",
            "libmpr.so": "f6f8682705bff072e710c6931b168ea2fb1356364d9956bae7db8ef445804b6c",
        },
        # cpapp-b.bin drvparam pointer chain (33 modes, 0x170-byte stored records)
        "imager_ptr": 0x18AD93C,
        "ctrl_drvparam": 0x684,
        "ctor_inline_off": 0x68C,
        "ctor_start": 0x98BE9A,
        "ctor_end": 0x98BF34,
        "vt2": 0x98D94C,
        "recs_addr": 0x25DBE2C,
        "n_modes": 33,
        "rec_size": 0x170,
        "mode_index": 21,
        # 21 cpapp-b.bin site addresses (relocated for ILCE-7CR 2.01)
        "cp_addrs": [
            0xD564A8, 0xD57060, 0xD6CFF0, 0xD6D260, 0xD9BB34,
            0xDEC1CC, 0xDEC508, 0xDEC9DC, 0xDECCF4, 0xDED270,
            0xEDF300, 0xEDF7E6, 0xEDFAD4, 0xEDFCF6,
            0x10FCBCC, 0x10FCBE4, 0x10FCC14, 0x10FCC2C, 0x10FCC44, 0x10FCC5C, 0x10FD4A0,
        ],
        # Relocated 268-byte ZPD/sub-table pointers (verified byte-identical to R5 0xd30158/0xd30264)
        "pic_ptrs_stock": (0xD71430, 0xD715C0, 0xD71750),
        "pic_ptrs_new": (0x0, 0xD72240, 0xD7234C),
        # av-cam.bin offsets (exact +0x4938 shift from ILCE-7RM5 4.00)
        "av_delta": 0x4938,
        "av_unit": 0x3917EC,
        "av_clip": 0x38F710,
        "av_desc": 0x39188C,
        "av_cd_table": 0x32A730,
        # libmpr.so g_videoParamComb height offsets (0x2cdb08 base; exact 64B match vs R5 0x2d1658)
        "lm_comb_heights": [0x2CDB0E, 0x2CDB3E, 0x2CDB86, 0x2CDBB6],
        # Stored record timing bytes distinguishing all 4 (ntsc/pal x stock/design) states
        "variant_guards": (0xEC, 0xED, 0xF0, 0xF1),
    },
}


def find_bin(fw_root: Path, fw_dir: str, name: str) -> Path:
    matches = list((fw_root / fw_dir).rglob(name))
    if len(matches) != 1:
        raise SystemExit(f"expected 1 {name} under {fw_root / fw_dir}, found {len(matches)}: {matches}")
    return matches[0]


def sha256_bytes(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def run_drvparam_calc(img: bytes, cfg: dict, variant_byte: int, patches: list[tuple[int, bytes, bytes]] | None) -> list[bytes]:
    """Run cpapp-b.bin's own drvparam constructor + vt[2] in Unicorn Thumb."""
    from unicorn import UC_ARCH_ARM, UC_MODE_THUMB, Uc
    from unicorn import arm_const as A

    buf = bytearray(img)
    if patches:
        for addr, old, new in patches:
            got = bytes(buf[addr - BASE : addr - BASE + len(old)])
            assert got == old, f"{cfg['model']} stock mismatch at {hex(addr)}"
            buf[addr - BASE : addr - BASE + len(new)] = new

    mu = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
    # Enable VFP/NEON (CPACR + FPEXC) for floating-point timing math
    mu.reg_write(A.UC_ARM_REG_C1_C0_2, mu.reg_read(A.UC_ARM_REG_C1_C0_2) | 0xF00000)
    mu.reg_write(A.UC_ARM_REG_FPEXC, 0x40000000)
    mu.mem_map(0x100000, 0x2A00000)
    mu.mem_write(BASE, bytes(buf))
    mu.mem_map(0x7000000, 0x100000)

    obj, sp, ret = 0x7001000, 0x70FF000, 0x7000000
    mu.mem_write(ret, b"\x00\xbf\x00\xbf")
    mu.reg_write(A.UC_ARM_REG_R4, obj)
    mu.reg_write(A.UC_ARM_REG_R5, 0)
    mu.reg_write(A.UC_ARM_REG_SP, sp)
    mu.reg_write(A.UC_ARM_REG_LR, ret | 1)
    mu.emu_start(cfg["ctor_start"] | 1, cfg["ctor_end"], count=500_000)

    dobj = obj + cfg["ctor_inline_off"]
    recs_addr = cfg["recs_addr"]
    n_modes = cfg["n_modes"]
    rec_size = cfg["rec_size"]
    mu.mem_write(recs_addr, b"\x00" * (n_modes * rec_size))
    mu.reg_write(A.UC_ARM_REG_R0, dobj)
    mu.reg_write(A.UC_ARM_REG_R1, variant_byte)
    mu.reg_write(A.UC_ARM_REG_R2, 0)
    mu.reg_write(A.UC_ARM_REG_SP, sp)
    mu.reg_write(A.UC_ARM_REG_LR, ret | 1)
    mu.emu_start(cfg["vt2"] | 1, ret, count=5_000_000)
    return [bytes(mu.mem_read(recs_addr + i * rec_size, rec_size)) for i in range(n_modes)]


def coalesce_writes(old: bytes, new: bytes, base_off: int) -> list[tuple[int, bytes, bytes]]:
    """Group changed bytes into minimal contiguous (offset, old, new) runs."""
    runs: list[tuple[int, bytes, bytes]] = []
    i = 0
    n = len(old)
    while i < n:
        if old[i] == new[i]:
            i += 1
            continue
        j = i
        while j < n and old[j] != new[j]:
            j += 1
        runs.append((base_off + i, old[i:j], new[i:j]))
        i = j
    return runs


def build_target(key: str, cfg: dict, fw_root: Path, og60: dict, ogf: dict, enc: dict) -> dict:
    cp = find_bin(fw_root, cfg["fw_dir"], "cpapp-b.bin").read_bytes()
    av = find_bin(fw_root, cfg["fw_dir"], "av-cam.bin").read_bytes()
    lm = find_bin(fw_root, cfg["fw_dir"], "libmpr.so").read_bytes()

    # Check pinned SHA-256 digests when generating ILCE-7RM5; record/verify ILCE-7CR.
    if cfg["sha256"]:
        for name, buf in (("cpapp-b.bin", cp), ("av-cam.bin", av), ("libmpr.so", lm)):
            got = sha256_bytes(buf)
            assert got == cfg["sha256"][name], f"{key} {name} sha256 mismatch: {got}"

    # Verify relocated 268-byte picture-record tables match R5 byte-for-byte on ILCE-7CR.
    if key == "ILCE-7CR_2.01":
        r5_cp = find_bin(fw_root, "a7r5_400", "cpapp-b.bin").read_bytes()
        for r5_t, cr_t in ((0xD30158, 0xD72240), (0xD30264, 0xD7234C)):
            assert r5_cp[r5_t - BASE : r5_t - BASE + 0x10C] == cp[cr_t - BASE : cr_t - BASE + 0x10C]

    # Build and verify 21 cpapp-b.bin site patches.
    cp_patches: list[tuple[int, bytes, bytes]] = []
    for i, (p, addr) in enumerate(zip(og60["patches"], cfg["cp_addrs"])):
        old = bytearray(bytes.fromhex(p["old"]))
        new = bytearray(bytes.fromhex(p["new"]))
        if i in (0, 1):
            struct.pack_into("<III", old, 0x948, *cfg["pic_ptrs_stock"])
            struct.pack_into("<III", new, 0x948, *cfg["pic_ptrs_new"])
        assert cp[addr - BASE : addr - BASE + len(old)] == bytes(old), f"{key} cp site #{i} @ {hex(addr)} mismatch"
        cp_patches.append((addr, bytes(old), bytes(new)))

    # Unicorn-emulate cpapp-b.bin's own drvparam calculator for NTSC (0) and PAL (1).
    rec_idx = cfg["mode_index"]
    rec_size = cfg["rec_size"]
    records: dict[str, tuple[bytes, bytes]] = {}
    for vname, vbyte in (("ntsc", 0), ("pal", 1)):
        st_all = run_drvparam_calc(cp, cfg, vbyte, None)
        dn_all = run_drvparam_calc(cp, cfg, vbyte, cp_patches)
        changed = [idx for idx in range(cfg["n_modes"]) if st_all[idx] != dn_all[idx]]
        assert changed == [rec_idx], f"{key} {vname}: unexpected modes changed {changed}"
        st, dn = st_all[rec_idx], dn_all[rec_idx]
        # 2x2 -> 3x3 sampling must match stock 0xb20 (index 15).
        assert st[4:8] == b"\x02\x01\x02\x01" and dn[4:8] == b"\x03\x01\x03\x01" == st_all[15][4:8]
        if key == "ILCE-7RM5_4.00":
            sr = og60["stored_records"]["0x820"][vname]
            assert st == bytes.fromhex(sr["stock"]), f"R5 {vname} stock stored record mismatch"
            assert dn == bytes.fromhex(sr["design"]), f"R5 {vname} design stored record mismatch"
        records[vname] = (st, dn)

    # Confirm the 4 variant_guards bytes distinguish all 4 (ntsc/pal x stock/design) states.
    vg = cfg["variant_guards"]
    sigs = {bytes(rec[k] for k in vg) for pair in records.values() for rec in pair}
    assert len(sigs) == 4, f"{key} variant_guards {vg} do not uniquely identify all 4 states"

    # Build sensor module ops: table guards + resolve + region variant guards BEFORE any write.
    sensor_ops: list[dict] = []
    for idx in (4, 5, 7, 8, 14, 20):
        a, old, _ = cp_patches[idx]
        sensor_ops.append({"op": "guard", "space": "cp", "addr": hex(a), "bytes": old.hex()})

    rec_base = rec_idx * rec_size
    sensor_ops.append({
        "op": "resolve",
        "space": "cp",
        "addr": hex(cfg["imager_ptr"]),
        "reg": 0,
        "offsets": [cfg["ctrl_drvparam"], 0x10],
    })
    for vname in ("ntsc", "pal"):
        st, _ = records[vname]
        cond = {"option": "region", "is": vname}
        for g_off in vg:
            sensor_ops.append({
                "op": "guard",
                "if": cond,
                "space": "cp",
                "reg": 0,
                "addr": hex(rec_base + g_off),
                "bytes": bytes([st[g_off]]).hex(),
            })

    for a, old, new in cp_patches:
        sensor_ops.append({"op": "write", "space": "cp", "addr": hex(a), "old": old.hex(), "new": new.hex()})

    for vname in ("ntsc", "pal"):
        st, dn = records[vname]
        cond = {"option": "region", "is": vname}
        for off, o_run, n_run in coalesce_writes(st, dn, rec_base):
            sensor_ops.append({
                "op": "write",
                "if": cond,
                "space": "cp",
                "reg": 0,
                "addr": hex(off),
                "old": o_run.hex(),
                "new": n_run.hex(),
            })

    # Verify av-cam.bin unit/clip/descriptors/one-core flag and build ogfile_60p ops.
    av_delta = cfg["av_delta"]
    av_unit = cfg["av_unit"]
    av_clip = cfg["av_clip"]
    av_desc = cfg["av_desc"]
    assert struct.unpack_from("<4I", av, av_unit + 0x20) == (0x486, 0x474, 0x477, 0x47A)
    assert struct.unpack_from("<4I", av, av_unit + 0x30) == (0x0, 0x473, 0x476, 0x479)
    assert struct.unpack_from("<4I", av, av_clip + 0x50) == (1, 3840, 2160, 23)
    assert struct.unpack_from("<I", av, cfg["av_cd_table"])[0] == 0x470
    for d in ogf["descriptors"]:
        assert av[av_desc + d["descriptor"] * 0x90 + 0x7A] == 1, f"{key} desc {d['descriptor']} +0x7a != 1"
        assert struct.unpack_from("<I", av, av_desc + d["descriptor"] * 0x90 + 0x28)[0] == d["profile_key"]

    # Prerequisite guards hold the applied bytes left by an encoder step (L19 / open-gate-menu).
    ogfile_ops: list[dict] = [
        {"op": "guard", "space": "avcam", "addr": hex(av_unit + 0x20), "bytes": av[av_unit + 0x20 : av_unit + 0x30].hex()},
        {"op": "guard", "space": "avcam", "addr": hex(av_unit + 0x30), "bytes": struct.pack("<4I", 0x486, 0x474, 0x477, 0x47A).hex()},
        {"op": "guard", "space": "avcam", "addr": hex(av_clip + 0x50), "bytes": struct.pack("<4I", 1, 3840, 2560, 23).hex()},
    ]
    for lm_off in cfg["lm_comb_heights"]:
        assert lm[lm_off : lm_off + 2] == b"\x70\x08", f"{key} libmpr COMB {hex(lm_off)} != 2160"
        ogfile_ops.append({"op": "guard", "space": "app", "file": "libmpr.so", "addr": hex(lm_off), "bytes": "000a"})
    for p in ogf["patches"]:
        off = int(p["file_off"], 16) + av_delta
        old = bytes.fromhex(p["old"])
        new = bytes.fromhex(p["new"])
        assert av[off : off + len(old)] == old, f"{key} ogf patch mismatch at {hex(off)}"
        ogfile_ops.append({"op": "write", "space": "avcam", "addr": hex(off), "old": old.hex(), "new": new.hex()})

    # encmem (XAVC HS 4K 4:2:2 10-bit 59.94p/50p LD block id 0x474 -> 0x486, on top of L19).
    (ep,) = enc["patches"]
    enc_off = int(ep["file_off"], 16) + av_delta
    assert enc_off == av_unit + 0x34
    assert struct.unpack_from("<I", av, enc_off)[0] == 0x473
    enc_ops: list[dict] = [
        {"op": "guard", "space": "avcam", "addr": hex(av_unit + 0x20), "bytes": av[av_unit + 0x20 : av_unit + 0x30].hex()},
        {"op": "guard", "space": "avcam", "addr": hex(av_unit + 0x30), "bytes": struct.pack("<I", 0x486).hex()},
        {"op": "guard", "space": "avcam", "addr": hex(av_unit + 0x38), "bytes": struct.pack("<2I", 0x477, 0x47A).hex()},
        {"op": "write", "space": "avcam", "addr": hex(enc_off), "old": ep["old"], "new": ep["new"]},
    ]

    return {
        "$schema": "../../../schemas/alext-target.schema.json",
        "model": cfg["model"],
        "firmware": cfg["firmware"],
        "version_txt": cfg["version_txt"],
        "core_api_min": 4,
        "modules": [
            {
                "name": "og60_sensor",
                "kind": "patchset",
                "write_set": [
                    {"space": "cp", "base": hex(rec_base), "len": hex(rec_size)},
                ],
                "ops": sensor_ops,
            },
            {
                "name": "ogfile_60p",
                "kind": "patchset",
                "ops": ogfile_ops,
            },
            {
                "name": "encmem_hs422",
                "kind": "patchset",
                "if": {"option": "hs422", "is": True},
                "ops": enc_ops,
            },
        ],
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--fw-root", required=True, type=Path, help="directory holding unpacked a7r5_400 and a7cr_201 firmwares")
    ap.add_argument("--pr10-designs", required=True, type=Path, help="directory holding og60_a7r5_v6.json, ogfile2560_60p_a7r5_v1.json, encmem_a7r5_v1.json")
    ap.add_argument("--verify-only", action="store_true", help="verify generated targets without rewriting them")
    args = ap.parse_args(argv)

    og60 = json.loads((args.pr10_designs / "og60_a7r5_v6.json").read_text(encoding="utf8"))
    ogf = json.loads((args.pr10_designs / "ogfile2560_60p_a7r5_v1.json").read_text(encoding="utf8"))
    enc = json.loads((args.pr10_designs / "encmem_a7r5_v1.json").read_text(encoding="utf8"))

    TARGETS_DIR.mkdir(parents=True, exist_ok=True)
    for key, cfg in BODIES.items():
        tgt = build_target(key, cfg, args.fw_root, og60, ogf, enc)
        out = TARGETS_DIR / f"{key}.json"
        text = json.dumps(tgt, indent=2) + "\n"
        if args.verify_only:
            assert out.read_text(encoding="utf8") == text, f"{out.name} differs from regenerated output"
            print(f"OK (verify-only): {out.name} (modules={len(tgt['modules'])}, ops={[len(m['ops']) for m in tgt['modules']]})")
        else:
            with out.open("w", encoding="utf8", newline="\n") as f:
                f.write(text)
            print(f"WROTE: {out.name} (modules={len(tgt['modules'])}, ops={[len(m['ops']) for m in tgt['modules']]})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
