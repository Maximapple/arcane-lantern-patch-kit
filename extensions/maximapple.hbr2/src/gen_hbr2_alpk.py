# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 Arcane Lantern <https://github.com/ArcaneLantern>
# Copyright (C) 2026 Maximapple (contributor; see NOTICE)
"""Generate alext/1 targets for maximapple.hbr2 across 15/16 BIONZ XR bodies (ILME-FX6 excluded).

Raises 33 high-tier 4K Long-GOP av-cam.bin profiles (6 HEVC 380M, 11 HEVC 240M, 6 AVC 450M,
10 AVC 300M) to Level 6.1 (0xb7 HEVC / 0x3d AVC). Matches stock 16:9 av-cam.bin level bytes.

Usage:
  python gen_hbr2_alpk.py /path/to/alpk_fw_root /path/to/catalogue/cameras /path/to/extensions/maximapple.hbr2
"""
import hashlib
import json
import struct
import sys
from pathlib import Path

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
    "zve1_202": ("ZV-E1", "2.02"),
    "zve10m2_102": ("ZV-E10M2", "1.02"),
}
TIERS = {
    "hevc_240": (8, 14647, 9, 8239, 7, 131835),
    "hevc_380": (9, 11596, 9, 13122, 7, 209960),
    "avc_300":  (2, 1171874, 9, 10374, 7, 166014),
    "avc_450":  (9, 13732, 9, 15258, 7, 244140),
}


def main():
    fw_root = Path(sys.argv[1])
    cat_root = Path(sys.argv[2])
    ext_dir = Path(sys.argv[3])
    tdir = ext_dir / "targets"
    tdir.mkdir(parents=True, exist_ok=True)
    targets = []
    rows = []
    for key in sorted(BODY_MAP):
        model, fw = BODY_MAP[key]
        av = next((fw_root / key).rglob("av-cam.bin")).read_bytes()
        sha = hashlib.sha256(av).hexdigest()
        vtxt = json.loads((cat_root / model / fw / "platform.json").read_text())["version_txt"]
        hits = [i for i in range(0, len(av) - 4, 2) if av[i:i + 4] == b"\x00\x0f\x70\x08"]
        is_88 = sum(1 for a, b in zip(hits, hits[1:]) if b - a == 0x88) > 100
        wh_off = 0x76 if is_88 else 0x7E
        cands = [
            h - wh_off for h in hits
            if h >= wh_off
            and struct.unpack_from("<I", av, h - wh_off)[0] in (0x04, 0x0E)
            and struct.unpack_from("<I", av, h - wh_off + 4)[0] == 0
            and struct.unpack_from("<I", av, h - wh_off + 8)[0] <= 8
        ]
        prof_by_key = {}
        pos = 0
        while True:
            idx = av.find(b"\x00\x0f\x70\x08", pos)
            if idx < 0: break
            po = idx - 4
            if po >= 0 and po + 0xC0 <= len(av) and struct.unpack_from("<II", av, po + 0x34) == (3840, 2160):
                k = struct.unpack_from("<I", av, po + 0x20)[0]
                if 0 < k < 2000000:
                    prof_by_key.setdefault(k, []).append(po)
            pos = idx + 4

        counts = {"hevc_380": 0, "hevc_240": 0, "avc_450": 0, "avc_300": 0}
        ops = []
        guard_addrs = []
        profs = []
        for doff in cands:
            codec, d4, fps = struct.unpack_from("<III", av, doff)
            if fps in (6, 8): continue
            pk = struct.unpack_from("<I", av, doff + 0x28)[0]
            ps = prof_by_key.get(pk, [])
            if len(ps) != 1: continue
            po = ps[0]
            br_rel, lvl_rel, new_lvl = (0xAC, 0x9E, 0xB7) if codec == 0x0E else (0xB0, 0xA7, 0x3D)
            old_br = struct.unpack_from("<6I", av, po + br_rel)
            sh, val = old_br[0], old_br[1]
            if sh > 16: continue
            mbps = (((val << 6) + 0x40) << sh) // 1_000_000
            if codec == 0x0E:
                if fps <= 1 and mbps > 144: tier = "hevc_380"
                elif mbps >= 95: tier = "hevc_240"
                else: continue
            else:
                if fps <= 1 and mbps >= 135: tier = "avc_450"
                elif mbps >= 95: tier = "avc_300"
                else: continue
            counts[tier] += 1
            profs.append((po, br_rel, lvl_rel, new_lvl, old_br, TIERS[tier]))
            guard_addrs.append(po + 0x20)
        assert counts == {"hevc_380": 6, "hevc_240": 11, "avc_450": 6, "avc_300": 10}, (key, counts)
        # 3 representative 16B guards on distinct profile headers (+0x20..+0x30, untouched)
        for ga in sorted(set(guard_addrs))[:3]:
            ops.append({"op": "guard", "space": "avcam", "addr": hex(ga), "bytes": av[ga:ga + 16].hex()})
        for po, br_rel, lvl_rel, new_lvl, old_br, new_br in profs:
            ob = struct.pack("<6I", *old_br)
            nb = struct.pack("<6I", *new_br)
            ops.append({"op": "write", "space": "avcam", "addr": hex(po + br_rel), "old": ob.hex(), "new": nb.hex()})
            ops.append({"op": "write", "space": "avcam", "addr": hex(po + lvl_rel), "old": av[po + lvl_rel:po + lvl_rel + 1].hex(), "new": bytes([new_lvl]).hex()})

        tfile = f"targets/{model}_{fw}.json"
        tdata = {
            "$schema": "../../../schemas/alext-target.schema.json",
            "model": model,
            "firmware": fw,
            "version_txt": vtxt,
            "core_api_min": 4,
            "modules": [{"name": "hbr2", "kind": "patchset", "ops": ops}],
        }
        (ext_dir / tfile).write_text(json.dumps(tdata, indent=2) + "\n")
        targets.append({
            "model": model,
            "firmware": fw,
            "file": tfile,
            "status": "test",
            "evidence": (
                f"All 33 high-tier 4K Long-GOP profiles (6 HEVC 380M, 11 HEVC 240M, 6 AVC 450M, 10 AVC 300M) "
                f"and 3x16B guards verified byte-for-byte against stock av-cam.bin (sha256 {sha[:12]}..., "
                f"stride {'0x88' if is_88 else '0x90'}). Matches stock 16:9 level bytes. Not yet run on a camera."
            ),
        })
        rows.append(f"| {model} {fw} | `{'0x88' if is_88 else '0x90'}` | 33 (6/11/6/10) | `{sha[:12]}...` |")
        print(f"OK {model:10s} {fw} stride={'0x88' if is_88 else '0x90'} ops={len(ops)}")

    manifest = {
        "$schema": "../../schemas/alext-manifest.schema.json",
        "format": "alext/1",
        "id": "maximapple.hbr2",
        "name": "High Bitrate v2 (4K Long-GOP 240-450M)",
        "version": "1.0.0",
        "category": "recording",
        "summary": "Raises 33 high-tier 4K Long-GOP profiles (incl. 50p/60p) to HEVC 240/380M and AVC 300/450M Level 6.1 in av-cam.bin RAM (Core API 4) across 15 BIONZ XR bodies.",
        "authors": [{"name": "Maximapple"}],
        "licence": "GPL-3.0-only",
        "based_on": [{
            "what": "Per-camera av-cam.bin bitrate and Level 6.1 table expansion (240/380M HEVC, 300/450M AVC)",
            "by": "Maximapple",
            "licence": "GPL-3.0-only",
            "changes": "Verified descriptor-to-profile resolution across 15 BIONZ XR bodies (both 0x88 and 0x90 descriptor strides).",
        }],
        "class": "data",
        "when": ["session"],
        "routes": ["card", "ram"],
        "targets": targets,
    }
    (ext_dir / "extension.json").write_text(json.dumps(manifest, indent=2) + "\n")
    readme = [
        "# High Bitrate v2 (`maximapple.hbr2`)",
        "",
        "**Status: UNTESTED ON HARDWARE (byte-verified against stock `av-cam.bin` across 15/16 bodies).**",
        "",
        "Data-only extension (`space: \"avcam\"`, Core API 4) raising 33 high-tier 4K Long-GOP profiles (including 50p/60p) to:",
        "- `hevc_380`: 6 profiles (`0xb7`, Level 6.1)",
        "- `hevc_240`: 11 profiles (`0xb7`, Level 6.1)",
        "- `avc_450`: 6 profiles (`0x3d`, Level 6.1)",
        "- `avc_300`: 10 profiles (`0x3d`, Level 6.1)",
        "",
        "> **Card requirement & stacking note:** Use a V60/V90 SD card for sustained 240-450 Mbps writes. Because `alext/1` `write` records hold fixed `old` bytes, these targets match **stock 16:9** `av-cam.bin` level bytes. `ILME-FX6 6.02` is excluded because its cinema encoder uses a different descriptor table layout.",
        "",
        "| Body | Descriptor stride | Profiles (H380/H240/A450/A300) | `av-cam.bin` SHA-256 |",
        "|---|---|---|---|",
        *rows,
        "",
        "## Regenerate",
        "",
        "```bash",
        "python src/gen_hbr2_alpk.py /path/to/fw_root catalogue/cameras extensions/maximapple.hbr2",
        "```",
    ]
    (ext_dir / "README.md").write_text("\n".join(readme) + "\n")


if __name__ == "__main__":
    main()
