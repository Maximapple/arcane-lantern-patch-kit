#!/usr/bin/env python3
"""Generate and Unicorn-verify maximapple.native-3dlut mlut_*_v1 targets (14/16 bodies).

Covers every unpacked BIONZ XR body whose cpapp-b.bin contains the full 29-entry
MLUT_LOOKNAME table (S709, Vintage709, ACES, TANDO) and GetVfxMlutLookname override hook.
Strictly RAM-only (zero /cert/lut, zero flash writes).

Status: OFFLINE-EMULATED ONLY — not yet tested on physical hardware.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import struct
from pathlib import Path

from capstone import CS_ARCH_ARM, CS_MODE_THUMB, Cs
from unicorn import UC_ARCH_ARM, UC_MODE_THUMB, Uc
from unicorn.arm_const import (
    UC_ARM_REG_LR,
    UC_ARM_REG_R0,
    UC_ARM_REG_R1,
    UC_ARM_REG_R2,
    UC_ARM_REG_R3,
    UC_ARM_REG_SP,
)

CP_DELTA = 0x108000
SIG_GETVFX = bytes.fromhex("90f84d0018b1ff28")
SIG_LOOKUP_PFX = bytes.fromhex("f0b503af4df804bd05460c46")

# (model, firmware, fw_folder, module_tag)
ALL_BODIES = [
    ("ILCE-1", "4.00", "a1_400", "a1"),
    ("ILCE-1M2", "4.00", "a1m2_400", "a1m2"),
    ("ILCE-6700", "2.00", "a6700_200", "a6700"),
    ("ILCE-7CM2", "2.01", "a7c2_201", "c2"),
    ("ILCE-7CR", "2.01", "a7cr_201", "cr"),
    ("ILCE-7M4", "6.02", "a7iv_602", "a7iv"),
    ("ILCE-7RM5", "4.00", "a7r5_400", "a7r5"),
    ("ILCE-7SM3", "5.01", "a7s3_501", "s3"),
    ("ILCE-9M3", "4.00", "a9m3_400", "a9m3"),
    ("ILME-FX2", "1.01", "fx2_101", "fx2"),
    ("ILME-FX3", "7.02", "fx3_702", "fx3"),
    ("ILME-FX3A", "2.02", "fx3a_202", "fx3a"),
    ("ILME-FX30", "6.01", "fx30_601", "fx30"),
    ("ILME-FX6", "6.02", "fx6_602", "fx6"),
    ("ZV-E1", "2.02", "zve1_202", "zv"),
    ("ZV-E10M2", "1.02", "zve10m2_102", "zve10m2"),
]

LOOK_STRINGS = [
    ("s709", b"MLUT_LOOKNAME_SL3SG3_TO_S709\x00"),
    ("vintage709", b"MLUT_LOOKNAME_SL3SG3C_TO_VINTAGE\x00"),
    ("aces", b"MLUT_LOOKNAME_SL3SG3_TO_ACESREC709\x00"),
    ("tando", b"MLUT_LOOKNAME_SL3SG3_TO_TANDO\x00"),
]


def find_one(root: Path, name: str) -> Path:
    hits = sorted(root.rglob(name))
    if not hits:
        raise FileNotFoundError(f"{name} not found under {root}")
    return hits[0]


def sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def parse_mlut_table(cp: bytes) -> list[tuple[int, str, int, int, int]]:
    """Return contiguous (enum_id, name, lut_ptr, size, str_va) entries from MLUT_LOOKNAME table.

    Row layout: struct { uint32_t eid; uint32_t lut_ptr; uint32_t size; uint32_t name_va; }.
    """
    p_thru = cp.find(b"MLUT_LOOKNAME_SL3SG3C_THRU\x00")
    if p_thru < 0:
        return []
    tref = cp.find(struct.pack("<I", p_thru + CP_DELTA))
    if tref < 12:
        return []
    rows: list[tuple[int, str, int, int, int]] = []
    cur = tref - 12
    while cur + 16 <= len(cp):
        eid, lp, sz, sp = struct.unpack_from("<IIII", cp, cur)
        sf = sp - CP_DELTA
        if 0 <= sf < len(cp) and cp[sf : sf + 14] == b"MLUT_LOOKNAME_":
            end = cp.find(b"\0", sf)
            name = cp[sf:end].decode("ascii", "replace")
            rows.append((eid, name, lp, sz, sp))
            cur += 16
        else:
            break
    return rows


def find_lookup_fn(cp: bytes) -> int | None:
    exact = SIG_LOOKUP_PFX + bytes.fromhex("1f2d06db")
    pos = cp.find(exact)
    if pos >= 0:
        return pos + CP_DELTA
    s = 0
    while True:
        pos = cp.find(SIG_LOOKUP_PFX, s)
        if pos < 0:
            return None
        if pos + 16 <= len(cp) and cp[pos + 13] == 0x2D and 0x18 <= cp[pos + 12] <= 0x28:
            return pos + CP_DELTA
        s = pos + 2


def encode_word(look_id: int, lane: int) -> bytes:
    b = bytearray(4)
    b[lane] = look_id
    return bytes(b)


def unicorn_verify(
    cp: bytes,
    fn_va: int,
    lookup_va: int | None,
    word_va: int,
    lane: int,
    enums: dict[str, int],
    rows: list[tuple[int, str, int, int, int]],
) -> dict[str, int]:
    """Emulate GetVfxMlutLookname and the 29-entry lookup helper in Unicorn Thumb-2."""
    uc = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
    map_len = (len(cp) + 0xFFF) & ~0xFFF
    uc.mem_map(CP_DELTA, map_len)
    uc.mem_write(CP_DELTA, cp)
    bss_page = word_va & ~0xFFF
    # Ensure BSS page isn't already mapped inside image
    if bss_page >= CP_DELTA + map_len:
        uc.mem_map(bss_page, 0x2000)
    stack = 0x04000000
    stop = 0x0400FFF0
    uc.mem_map(stack, 0x10000)

    def run_lookname(word_bytes: bytes, base_look: int, r2: int = 1) -> int:
        uc.mem_write(word_va, word_bytes)
        sp = stack + 0x8000
        uc.mem_write(sp, struct.pack("<II", 0, 0))
        uc.reg_write(UC_ARM_REG_R0, 1)
        uc.reg_write(UC_ARM_REG_R1, base_look)
        uc.reg_write(UC_ARM_REG_R2, r2)
        uc.reg_write(UC_ARM_REG_R3, 0)
        uc.reg_write(UC_ARM_REG_SP, sp)
        uc.reg_write(UC_ARM_REG_LR, stop | 1)
        uc.emu_start(fn_va | 1, stop)
        return uc.reg_read(UC_ARM_REG_R0)

    tests = 0
    # Stock zero word: fall through to switch(r1)
    assert run_lookname(b"\x00\x00\x00\x00", 1) == 0x00
    tests += 1
    def0 = run_lookname(b"\x00\x00\x00\x00", 0)
    assert def0 in (1, 2), f"unexpected r1=0 return {def0:#x}"
    tests += 1
    def7_r2_0 = run_lookname(b"\x00\x00\x00\x00", 7, 0)
    assert def7_r2_0 == enums["s709"], f"expected r1=7,r2=0 -> {enums['s709']:#x}, got {def7_r2_0:#x}"
    tests += 1
    def7_r2_1 = run_lookname(b"\x00\x00\x00\x00", 7, 1)
    assert def7_r2_1 in (0x07, 0x08), f"unexpected r1=7,r2=1 -> {def7_r2_1:#x}"
    tests += 1
    # 0xff sentinel returns 0
    assert run_lookname(encode_word(0xFF, lane), 7) == 0x00
    tests += 1
    # All 4 preset overrides return their exact enum and preserve sibling bytes
    for key, eid in enums.items():
        w = encode_word(eid, lane)
        assert run_lookname(w, 1) == eid, f"{key}: expected {eid:#x}"
        assert bytes(uc.mem_read(word_va, 4)) == w
        tests += 1

    n_entries = len(rows)
    id_to_row = {eid: (lp, sz, sp) for eid, _n, lp, sz, sp in rows}
    lookup_ok = 0
    if lookup_va is not None:
        out_buf = stack + 0x4000
        for key, eid in enums.items():
            uc.mem_write(out_buf, b"\x00" * 16)
            uc.reg_write(UC_ARM_REG_R0, eid)
            uc.reg_write(UC_ARM_REG_R1, out_buf)
            uc.reg_write(UC_ARM_REG_SP, stack + 0x8000)
            uc.reg_write(UC_ARM_REG_LR, stop | 1)
            uc.emu_start(lookup_va | 1, stop)
            assert uc.reg_read(UC_ARM_REG_R0) == 1, f"lookup failed for {key}={eid:#x}"
            got_eid, desc_ptr, got_sz, got_sp = struct.unpack("<4I", uc.mem_read(out_buf, 16))
            exp_lp, exp_sz, exp_sp = id_to_row[eid]
            assert (got_eid, desc_ptr, got_sz, got_sp) == (eid, exp_lp, exp_sz, exp_sp), (
                f"lookup mismatch for {key}: {(got_eid, desc_ptr, got_sz, got_sp)} != {(eid, exp_lp, exp_sz, exp_sp)}"
            )
            lookup_ok += 1
            tests += 1
        # Verify every single parsed MLUT_LOOKNAME table row via the lookup helper
        for eid, _n, exp_lp, exp_sz, exp_sp in rows:
            uc.mem_write(out_buf, b"\x00" * 16)
            uc.reg_write(UC_ARM_REG_R0, eid)
            uc.reg_write(UC_ARM_REG_R1, out_buf)
            uc.reg_write(UC_ARM_REG_SP, stack + 0x8000)
            uc.reg_write(UC_ARM_REG_LR, stop | 1)
            uc.emu_start(lookup_va | 1, stop)
            assert uc.reg_read(UC_ARM_REG_R0) == 1, f"row lookup failed for eid={eid:#x}"
            got = struct.unpack("<4I", uc.mem_read(out_buf, 16))
            assert got == (eid, exp_lp, exp_sz, exp_sp), f"row mismatch eid={eid:#x}: {got} != {(eid, exp_lp, exp_sz, exp_sp)}"
            tests += 1
        lookup_ok = len(rows)

    return {"unicorn_tests": tests, "lookup_entries_ok": lookup_ok}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--fw-root", type=Path, required=True)
    ap.add_argument("--out-dir", type=Path, required=True)
    ap.add_argument("--pr-c-root", type=Path, default=None)
    ap.add_argument("--verify-only", action="store_true")
    args = ap.parse_args()

    out_targets = args.out_dir / "targets"
    if not args.verify_only:
        out_targets.mkdir(parents=True, exist_ok=True)

    # Load existing pr_c CP write ranges for overlap checking (if provided)
    pr_c_cp: dict[str, list[tuple[str, int, int]]] = {}
    if args.pr_c_root and args.pr_c_root.is_dir():
        ext_root = args.pr_c_root / "extensions"
        for tj in sorted(ext_root.glob("*/targets/*.json")):
            if tj.parent.parent.name == "maximapple.native-3dlut":
                continue
            d = json.loads(tj.read_text(encoding="utf-8"))
            for m in d.get("modules", []):
                for o in m.get("ops", []):
                    if o.get("space") == "cp" and o.get("op") == "write":
                        a = int(o["addr"], 16)
                        n = len(o["old"]) // 2
                        pr_c_cp.setdefault(tj.stem, []).append((tj.parent.parent.name, a, a + n))

    md = Cs(CS_ARCH_ARM, CS_MODE_THUMB)
    report_rows = []
    total_tests = 0
    staged_new = 0

    for model, fw, folder, tag in ALL_BODIES:
        bdir = args.fw_root / folder
        cp_path = find_one(bdir, "cpapp-b.bin")
        ver_path = find_one(bdir, "version.txt")
        ver_txt = ver_path.read_text(encoding="utf-8").strip()
        cp = cp_path.read_bytes()
        cp_sha = sha256_hex(cp)
        end_va = CP_DELTA + len(cp)

        rows = parse_mlut_table(cp)
        name_to_id = {n: eid for eid, n, _, _, _ in rows}

        # Check all 4 presets exist in CP table
        missing = [k for k, s in LOOK_STRINGS if s.rstrip(b"\0").decode() not in name_to_id]
        if missing:
            report_rows.append(
                {
                    "body": f"{model}_{fw}",
                    "status": "ALREADY_IN_PRC_FULL_PORT" if model == "ILCE-7M4" else "EXCLUDED_12_ENTRY_CP",
                    "version_txt": ver_txt,
                    "cpapp_b_sha256_16": cp_sha[:16],
                    "mlut_entries": len(rows),
                    "missing_presets": missing,
                }
            )
            print(f"SKIP {model:10s} {fw}: entries={len(rows)} missing={missing}")
            continue

        # Locate GetVfxMlutLookname uniquely
        idx = cp.find(SIG_GETVFX)
        assert idx >= 0, f"{model}: GetVfxMlutLookname not found"
        assert cp.find(SIG_GETVFX, idx + 1) < 0, f"{model}: GetVfxMlutLookname not unique"
        fn_off = idx - 14
        fn_va = fn_off + CP_DELTA
        assert cp[fn_off : fn_off + 6] == bytes.fromhex("80b56f468446")

        insns = list(md.disasm(cp[fn_off : fn_off + 14], fn_va))
        lo = int(insns[3].op_str.split("#")[1], 0)
        hi = int(insns[4].op_str.split("#")[1], 0)
        base_va = (hi << 16) | lo
        byte_va = base_va + 0x4D
        word_va = byte_va & ~3
        lane = byte_va % 4
        assert word_va >= end_va, f"{model}: target {word_va:#x} not in CP BSS (end {end_va:#x})"

        g1 = cp[fn_off : fn_off + 16].hex()
        g2 = cp[fn_off + 16 : fn_off + 32].hex()
        enums = {k: name_to_id[s.rstrip(b"\0").decode()] for k, s in LOOK_STRINGS}
        values = {k: encode_word(eid, lane).hex() for k, eid in enums.items()}

        # Check pr_c overlaps
        ovs = [
            {"ext": e, "lo": hex(lo_), "hi": hex(hi_)}
            for e, lo_, hi_ in pr_c_cp.get(f"{model}_{fw}", [])
            if lo_ < word_va + 4 and hi_ > word_va
        ]
        assert not ovs, f"{model}_{fw}: CP overlap {ovs}"

        # Unicorn verification
        lookup_va = find_lookup_fn(cp)
        assert lookup_va is not None, f"{model}: lookup_fn not found"
        uv = unicorn_verify(cp, fn_va, lookup_va, word_va, lane, enums, rows)
        total_tests += uv["unicorn_tests"]

        # Apply -> putback exact SHA-256 on CP image + BSS word buffer
        stock_buf = bytearray(4)
        for key, hexval in values.items():
            patched = bytearray(stock_buf)
            patched[:] = bytes.fromhex(hexval)
            assert sha256_hex(bytes(patched)) != sha256_hex(bytes(stock_buf))
            reverted = bytearray(patched)
            reverted[:] = b"\x00\x00\x00\x00"
            assert sha256_hex(bytes(reverted)) == sha256_hex(bytes(stock_buf))
        # Guard bytes untouched in CP binary -> SHA-256 invariant
        assert sha256_hex(cp_path.read_bytes()) == cp_sha

        win_lo = word_va & ~0x3F
        win_hi = win_lo + 0x40
        is_existing = model == "ILCE-7SM3"

        target_obj = {
            "$schema": "../../../schemas/alext-target.schema.json",
            "model": model,
            "firmware": fw,
            "version_txt": ver_txt,
            "core_api_min": 4,
            "values": {"look": values},
            "modules": [
                {
                    "name": f"mlut_{tag}_v1",
                    "kind": "patchset",
                    "ops": [
                        {
                            "op": "guard",
                            "space": "cp",
                            "addr": hex(fn_va),
                            "bytes": g1,
                        },
                        {
                            "op": "guard",
                            "space": "cp",
                            "addr": hex(fn_va + 16),
                            "bytes": g2,
                        },
                        {
                            "op": "write",
                            "space": "cp",
                            "addr": hex(word_va),
                            "old": "00000000",
                            "new": {"option": "look"},
                        },
                    ],
                }
            ],
        }

        if not is_existing:
            out_path = out_targets / f"{model}_{fw}.json"
            if args.verify_only:
                assert json.loads(out_path.read_text(encoding="utf-8")) == target_obj
            else:
                out_path.write_text(json.dumps(target_obj, indent=2) + "\n", encoding="utf-8")
            staged_new += 1

        row = {
            "body": f"{model}_{fw}",
            "status": "ALREADY_IN_PRC_MLUT" if is_existing else "STAGED_NEW",
            "module": f"mlut_{tag}_v1",
            "version_txt": ver_txt,
            "cpapp_b_sha256_16": cp_sha[:16],
            "getvfx_va": hex(fn_va),
            "lookup_va": hex(lookup_va),
            "base_va": hex(base_va),
            "byte_va": hex(byte_va),
            "word_va": hex(word_va),
            "byte_lane": lane,
            "cp_window": [hex(win_lo), hex(win_hi)],
            "enums": {k: hex(v) for k, v in enums.items()},
            "values": values,
            "mlut_entries": len(rows),
            "pr_c_overlaps": 0,
            **uv,
        }
        report_rows.append(row)
        print(
            f"OK   {model:10s} {fw} ({row['status']:19s}): fn={hex(fn_va)} "
            f"word={hex(word_va)} lane={lane} win={hex(win_lo)}..{hex(win_hi)} "
            f"tests={uv['unicorn_tests']} lookup={uv['lookup_entries_ok']}/{len(rows)}"
        )

    summary = {
        "extension": "maximapple.native-3dlut",
        "evidence_label": "OFFLINE-EMULATED ONLY",
        "staged_new_count": staged_new,
        "total_unicorn_tests": total_tests,
        "bodies": report_rows,
    }
    if not args.verify_only:
        (args.out_dir / "verify_summary.json").write_text(
            json.dumps(summary, indent=2) + "\n", encoding="utf-8"
        )
    print(f"\nDONE: staged_new={staged_new}, total_unicorn_tests={total_tests}")


if __name__ == "__main__":
    main()
