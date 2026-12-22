"""Build the A7S III 5.01 4-Axis Anamorphic IBIS Roll Lock design (`ibisroll_s3_v1`) and its C header.

  python -B windows/tools/modding/s3/gen_s3_ibisroll.py [--cpapp PATH]

Clean-room verified against A7S III 5.01 cpapp-b.bin (load base 0x108000):
  - 0x009830fa..0x0098315a dispatches Pitch/Yaw optical IBIS (0x0096b340) when [0x01192038+4] in {1,2,3,5},
    Roll IBIS (0x0097e294 -> b.w 0x0097e954) when [0x01192038+0x10] in {1,2,3,5}, and X/Y (0x00963d18).
  - 0x0097e954 is the Roll IBIS filter/integrator: at 0x0097e962 it calls 0x0098547a ([0x01191f00+0x1c]) and
    branches via `beq #0x97ea28` (5ed0) at 0x0097e968. Replacing 5ed0 with `nop` (00bf) sends every call through
    the reset path (0x0097e96a..0x0097ea24), zeroing 0x0145d7d2 (Roll X), 0x0145d7d6 (Roll angle),
    0x0145d7d0, 0x013ba9e4..0x013baa0c (Roll filter state), and 0x014a2d2e..0x014a2d30, then returning
    cleanly via `b.w #0x97f24e`.
  - 0x0097f44e (get_roll_xy -> 0x01192038+0x1c/0x1e via 0x00985642) reads 0x0145d7d2 (ldrh r2,[r2] at 0x0097f456;
    aligned word at 0x0097f454) and 0x0145d7d4 (ldrh r0,[r0] at 0x0097f462; aligned word at 0x0097f460).
    Patching them to `movs r2,#0` (0022) and `movs r0,#0` (0020) guarantees (0, 0) even if 0x0145d7d4 held a
    residual pre-apply value.
  - 0x0097f468 (get_roll_angle_1) and 0x0097f476 (get_roll_angle_2) both execute `ldrsh.w r0,[r0]` (b0f90000)
    from 0x0145d7d6. Replacing those with `mov.w r0,#0` (4ff00000) at 0x0097f470 and 0x0097f47c (+2) locks all
    Roll angle consumers to 0 while leaving Pitch/Yaw and X/Y 4-axis stabilization untouched.

100% volatile RAM-only (OFFLINE-EMULATED ONLY — NOT YET RUN ON PHYSICAL HARDWARE).
"""
import argparse
import hashlib
import json
import os
from pathlib import Path

BASE = 0x108000
EXPECTED_CPAPP_SHA256 = "63122fceaeed8934258dba414bb215e4fc48631860eb6537e1b0c84cbe5d6843"

ROOT = Path(__file__).resolve().parents[4]
DESIGN_OUT = ROOT / "windows/tools/modding/designs/ibisroll_s3_v1.json"
HEADER_OUT = ROOT / "windows/tools/camera_tests/CT6_memory_read_check/helper/expected_words_ibisroll_s3_v1.h"

SITES_SPEC = [
    (0x0097E968, "5ed04df2", "00bf4df2",
     "0x0097e968: beq #0x97ea28 (5ed0) -> nop (00bf); force Roll IBIS filter to run its reset block"),
    (0x0097F454, "45121288", "45120022",
     "0x0097f456: ldrh r2,[r2] (1288) -> movs r2,#0 (0022) in get_roll_xy (aligned word at 0x0097f454, 0x0145d7d2)"),
    (0x0097F460, "45100088", "45100020",
     "0x0097f462: ldrh r0,[r0] (0088) -> movs r0,#0 (0020) in get_roll_xy (aligned word at 0x0097f460, 0x0145d7d4)"),
    (0x0097F470, "b0f90000", "4ff00000",
     "0x0097f470: ldrsh.w r0,[r0] (b0f90000) -> mov.w r0,#0 (4ff00000) in get_roll_angle_1 (0x0145d7d6)"),
    (0x0097F47C, "4510b0f9", "45104ff0",
     "0x0097f47e: ldrsh.w r0,[r0] (b0f90000) -> mov.w r0,#0 (4ff00000) in get_roll_angle_2 (aligned word at 0x0097f47c)"),
]

GUARDS_SPEC = [
    (0x0097E958, 16, "16-byte prologue guard before 0x0097e968 (push.w/sub/mov/bl 0x98547a/cmp r0,#0)"),
    (0x0097E96C, 16, "16-byte reset-block guard after 0x0097e968 (zeroes 0x0145d7d2 and 0x013ba9f4)"),
    (0x0097F444, 16, "16-byte guard before 0x0097f454 (0x0097f444..0x0097f454)"),
    (0x0097F458, 8, "8-byte guard between 0x0097f454 and 0x0097f460 (strh r2,[r0]; movw/movt 0x0145d7d4)"),
    (0x0097F464, 12, "12-byte guard between 0x0097f460 and 0x0097f470 (strh r0,[r1]; bx lr; movw/movt 0x0145d7d6)"),
    (0x0097F474, 8, "8-byte guard between 0x0097f470 and 0x0097f47c (bx lr; movw/movt 0x0145d7d6)"),
    (0x0097F480, 16, "16-byte epilogue guard after 0x0097f47c (0x0097f480..0x0097f490)"),
]


def resolve_cpapp(cli_path):
    candidates = []
    if cli_path:
        candidates.append(Path(cli_path))
    elif os.environ.get("A7S3_CPAPP_B"):
        candidates.append(Path(os.environ["A7S3_CPAPP_B"]))
    elif os.environ.get("A7S3_FW_DIR"):
        fw_dir = Path(os.environ["A7S3_FW_DIR"])
        candidates.extend([
            fw_dir / "cpapp-b.bin",
            fw_dir / "nflasha8/cpapp-b.bin",
            fw_dir / "nflasha8_unpacked/cpapp-b.bin",
        ])
    candidates.extend([
        ROOT / "windows/work/extracted/a7s3_501/0700_part_image/dev/nflasha8/cpapp-b.bin",
        ROOT / "windows/work/extracted/a7s3_501/0700_part_image/dev/nflasha8_unpacked/cpapp-b.bin",
    ])
    for cand in candidates:
        if cand.is_file():
            data = cand.read_bytes()
            sha = hashlib.sha256(data).hexdigest()
            if sha != EXPECTED_CPAPP_SHA256:
                raise SystemExit(f"cpapp-b.bin sha256 mismatch at {cand}: got {sha}, expected {EXPECTED_CPAPP_SHA256}")
            return data
    raise SystemExit("A7S III 5.01 cpapp-b.bin not found; pass --cpapp or set A7S3_CPAPP_B / A7S3_FW_DIR")


def build_design(cpapp):
    sites = []
    for addr, old_hex, new_hex, what in SITES_SPEC:
        old = bytes.fromhex(old_hex)
        new = bytes.fromhex(new_hex)
        assert addr % 4 == 0 and (addr & 63) <= 60
        assert len(old) == len(new) == 4 and old != new
        actual = cpapp[addr - BASE:addr - BASE + 4]
        assert actual == old, f"{addr:#x}: cpapp has {actual.hex()}, expected {old_hex}"
        sites.append({"ram_address": hex(addr), "old": old_hex, "new": new_hex, "what": what})

    guards = []
    for addr, length, what in GUARDS_SPEC:
        assert 0 < length <= 16
        b = cpapp[addr - BASE:addr - BASE + length]
        for s_addr, _, _, _ in SITES_SPEC:
            assert not (addr < s_addr + 4 and s_addr < addr + length), f"guard {addr:#x} overlaps site {s_addr:#x}"
        guards.append({"ram_address": hex(addr), "bytes": b.hex(), "what": what})

    return {
        "design": "ibisroll_s3_v1",
        "build": "a7s3_501",
        "camera": "A7S III, firmware 5.01",
        "kind": "ram_words",
        "title": "4-Axis Anamorphic IBIS Roll Lock (disable Roll axis compensation, preserve Pitch/Yaw/X/Y)",
        "artifact_sha256": EXPECTED_CPAPP_SHA256,
        "generated_by": "windows/tools/modding/s3/gen_s3_ibisroll.py",
        "status": "OFFLINE-EMULATED ONLY — NOT YET RUN ON PHYSICAL HARDWARE",
        "sites": sites,
        "guards": guards,
        "restore": "put back all 5 words to stock (r17 / ibis-roll-lock-putback), or cold boot (battery out for 10 seconds)",
    }


def render_header(design):
    hx = lambda b: ", ".join("0x%02x" % x for x in b)
    sites = [(int(s["ram_address"], 16), bytes.fromhex(s["old"]), bytes.fromhex(s["new"])) for s in design["sites"]]
    guards = [(int(g["ram_address"], 16), bytes.fromhex(g["bytes"])) for g in design["guards"]]
    out = [
        "/* Generated by windows/tools/modding/s3/gen_s3_ibisroll.py from modding/designs/ibisroll_s3_v1.json (A7S III 5.01). Do not edit. */",
        "/* Words of the coprocessor's RAM tables (cpapp-b.bin 5.01): %d site(s), %d guard(s). */" % (len(sites), len(guards)),
        '#define WORDS_DESIGN "ibisroll_s3_v1"',
        "struct ram_word { u32 address; u8 stock[4]; u8 changed[4]; };",
        "static const struct ram_word ram_words[] = {",
    ]
    out += ["    { 0x%x, { %s }, { %s } }," % (a, hx(o), hx(n)) for a, o, n in sites]
    out += [
        "};",
        "/* bytes beside the sites that must be as listed before anything is written */",
        "struct ram_guard { u32 address; u32 len; u8 bytes[16]; };",
        "static const struct ram_guard ram_guards[] = {",
    ]
    out += ["    { 0x%x, %d, { %s } }," % (a, len(b), hx(b + b"\0" * (16 - len(b)))) for a, b in guards]
    out += ["};"]
    return "\n".join(out) + "\n"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--cpapp", help="path to unpacked A7S III 5.01 cpapp-b.bin")
    args = ap.parse_args()
    cpapp = resolve_cpapp(args.cpapp)
    design = build_design(cpapp)
    DESIGN_OUT.write_bytes((json.dumps(design, indent=1) + "\n").encode("utf8"))
    HEADER_OUT.write_bytes(render_header(design).encode("utf8"))
    print(f"Wrote {DESIGN_OUT.relative_to(ROOT)} and {HEADER_OUT.relative_to(ROOT)} ({len(design['sites'])} sites, {len(design['guards'])} guards)")


if __name__ == "__main__":
    main()
