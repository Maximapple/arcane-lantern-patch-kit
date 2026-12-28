# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 Arcane Lantern <https://github.com/ArcaneLantern>
# Copyright (C) 2026 Maximapple (contributor; see NOTICE)
"""Generate alext/1 target for maximapple.ceiui (ZV-E1 2.02).

CRITICAL ASLR SAFETY:
  - tbl1 (0x5855040) and tbl2 (0x58487a0) hold a relocated pointer in bytes +0x00..+0x0f;
    only the non-pointer tail bytes at +0x10 (0x5855050, 0x58487b0, 28 bytes) are written.
  - ptr1 (0x59babf8) and ptr2 (0x59bb970) use op: "ptr" (ASLR-safe relative offsets).
  - cave (0x17d5000, 216B) is placed before hook (0x1f7c718 LAST).

Usage:
  python gen_ceiui_alpk.py /path/to/zve1_appFw.so /path/to/ceiui_zv_v1.json /path/to/catalogue/cameras /path/to/extensions/maximapple.ceiui
"""
import hashlib
import json
import sys
from pathlib import Path


def fo(va):
    return va - 0x10000 if va >= 0x4B0A8F8 else va


def main():
    ap = Path(sys.argv[1]).read_bytes()
    src = json.loads(Path(sys.argv[2]).read_text())
    cat_root = Path(sys.argv[3])
    ext_dir = Path(sys.argv[4])
    tdir = ext_dir / "targets"
    tdir.mkdir(parents=True, exist_ok=True)
    sha = hashlib.sha256(ap).hexdigest()
    assert sha == src["artifact_sha256"]["appFw.so"], sha
    vtxt = json.loads((cat_root / "ZV-E1" / "2.02" / "platform.json").read_text())["version_txt"]

    by_kind = {p["kind"]: p for p in src["patches"]}
    cave = by_kind["cave"]
    tbl1 = by_kind["tbl1"]
    tbl2 = by_kind["tbl2"]
    slot1 = by_kind["slot1"]
    slot2 = by_kind["slot2"]
    ptr1 = by_kind["ptr1"]
    ptr2 = by_kind["ptr2"]
    hook = by_kind["hook"]

    # Confirm non-pointer tail bytes at +0x10 (first 16 bytes identical)
    for t in (tbl1, tbl2):
        assert t["old"][:32] == t["new"][:32], "pointer prefix changed!"

    ops = [
        {"op": "guard", "space": "app", "file": "appFw.so", "addr": "0x0", "bytes": ap[:16].hex()},
        {"op": "guard", "space": "app", "file": "appFw.so", "addr": "0x1f7c71c", "bytes": ap[fo(0x1F7C71C):fo(0x1F7C71C) + 16].hex()},
        {"op": "guard", "space": "app", "file": "appFw.so", "addr": "0x3bb06d0", "bytes": ap[fo(0x3BB06D0):fo(0x3BB06D0) + 16].hex()},
        # Cave first (216 B inside .rela.dyn)
        {"op": "write", "space": "app", "file": "appFw.so", "addr": cave["va"], "old": cave["old"], "new": cave["new"]},
        # Non-pointer tile rect/id tails only (ASLR-safe)
        {"op": "write", "space": "app", "file": "appFw.so", "addr": hex(int(tbl1["va"], 16) + 0x10), "old": tbl1["old"][32:], "new": tbl1["new"][32:]},
        {"op": "write", "space": "app", "file": "appFw.so", "addr": hex(int(tbl2["va"], 16) + 0x10), "old": tbl2["old"][32:], "new": tbl2["new"][32:]},
        # Slot enables
        {"op": "write", "space": "app", "file": "appFw.so", "addr": slot1["va"], "old": slot1["old"], "new": slot1["new"]},
        {"op": "write", "space": "app", "file": "appFw.so", "addr": slot2["va"], "old": slot2["old"], "new": slot2["new"]},
        # ASLR-safe pointer swaps
        {
            "op": "ptr", "space": "app", "file": "appFw.so", "addr": ptr1["va"],
            "old": {"file": "appFw.so", "off": ptr1["old_rel"]},
            "new": {"file": "appFw.so", "off": ptr1["new_rel"]},
        },
        {
            "op": "ptr", "space": "app", "file": "appFw.so", "addr": ptr2["va"],
            "old": {"file": "appFw.so", "off": ptr2["old_rel"]},
            "new": {"file": "appFw.so", "off": ptr2["new_rel"]},
        },
        # Hook LAST
        {"op": "write", "space": "app", "file": "appFw.so", "addr": hook["va"], "old": hook["old"], "new": hook["new"]},
    ]
    tfile = "targets/ZV-E1_2.02.json"
    tdata = {
        "$schema": "../../../schemas/alext-target.schema.json",
        "model": "ZV-E1",
        "firmware": "2.02",
        "version_txt": vtxt,
        "core_api_min": 1,
        "modules": [{"name": "ceiui", "kind": "app-code", "ops": ops}],
    }
    (ext_dir / tfile).write_text(json.dumps(tdata, indent=2) + "\n")

    manifest = {
        "$schema": "../../schemas/alext-manifest.schema.json",
        "format": "alext/1",
        "id": "maximapple.ceiui",
        "name": "Cine EI UI Enhancements (Main 1 + Wheel Right)",
        "version": "1.0.0",
        "category": "display",
        "summary": "Adds Main 1 Base ISO/EI dashboard tiles and Control Wheel Right shortcut cave in appFw.so for ZV-E1 2.02. Conflicts with button-hooked shutterangle3 at 0x1f7c718.",
        "authors": [{"name": "Maximapple"}],
        "licence": "GPL-3.0-only",
        "based_on": [{
            "what": "ZV-E1 2.02 Cine EI UI cave (0x17d5000) and Main 1 dashboard tile updates (ceiui_zv_v1)",
            "by": "Maximapple",
            "licence": "GPL-3.0-only",
            "changes": "Converted tbl1/tbl2 to tail-only non-pointer writes (+0x10) and ptr1/ptr2 to ASLR-safe ptr records.",
        }],
        "class": "code",
        "when": ["session"],
        "routes": ["card", "ram"],
        "targets": [{
            "model": "ZV-E1",
            "firmware": "2.02",
            "file": tfile,
            "status": "emulated",
            "evidence": (
                f"All guards, cave (0x17d5000..0x17d50d8), tail-only tbl1/tbl2 (+0x10), slot1/slot2, "
                f"ASLR-safe ptr1/ptr2, and hook (0x1f7c718) verified against stock ZV-E1 2.02 appFw.so "
                f"(sha256 {sha[:12]}...); source ceiui_zv_v1 passed 23/23 Unicorn ARM64 emulation checks. "
                f"Not yet run on a camera."
            ),
        }],
    }
    (ext_dir / "extension.json").write_text(json.dumps(manifest, indent=2) + "\n")
    readme = [
        "# Cine EI UI Enhancements (`maximapple.ceiui`)",
        "",
        "**Status: OFFLINE-EMULATED ONLY — not yet run on physical hardware.**",
        "",
        "Adds Main 1 Base ISO and Exposure Index dashboard tiles plus a Control Wheel Right shortcut cave (`0x17d5000..0x17d50d8`, hooked at `0x1f7c718`) in `appFw.so` for Sony ZV-E1 (firmware 2.02).",
        "",
        "## ASLR Safety & Notes",
        "- `tbl1` (`0x5855050`) and `tbl2` (`0x58487b0`) write only the 28-byte non-pointer tail (leaving the relocated pointer prefix untouched).",
        "- `ptr1` (`0x59babf8`) and `ptr2` (`0x59bb970`) use `op: \"ptr\"` records for ASLR safety.",
        "- **Conflict:** Shares hook `appFw.so+0x1f7c718` with button-hooked `shutterangle3`. Do not install both together.",
        "- **Scope:** Ships `ZV-E1 2.02` only; other BIONZ XR bodies have different Main 1 tile tables and presenter IDs and have not yet been verified.",
        "- **Runtime EI index normalization:** Initial EI index normalization (`0x7e4b1a0`/`0x7e4b1d8`) is performed by the USB kit helper `c50` (`ceiui_zv_v1`), not in this static `alext/1` target.",
        "",
        "## Regenerate",
        "",
        "```bash",
        "python src/gen_ceiui_alpk.py /path/to/zve1_appFw.so /path/to/ceiui_zv_v1.json catalogue/cameras extensions/maximapple.ceiui",
        "```",
    ]
    (ext_dir / "README.md").write_text("\n".join(readme) + "\n")
    print("OK ZV-E1 2.02 maximapple.ceiui")


if __name__ == "__main__":
    main()
