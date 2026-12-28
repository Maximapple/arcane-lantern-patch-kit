# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 Arcane Lantern <https://github.com/ArcaneLantern>
# Copyright (C) 2026 Maximapple (contributor; see NOTICE)
"""Generate alext/1 targets for maximapple.pb42k-guard across all 16 BIONZ XR bodies.

Installs a stateless 8-instruction (32-byte) leaf cave inside libmpr.so .rela.dyn
(strictly disjoint from maximapple.xml3x2) hooked from ConvertLibSizeAndFrameRateToMprStreamProperty
(cmp w1, #0x5a0) to return w0 = 0 for any clip with width > 4096 or height > 2560.

Usage:
  python gen_pb42k_alpk.py /path/to/alpk_fw_root /path/to/catalogue/cameras /path/to/extensions/maximapple.xml3x2/targets /path/to/extensions/maximapple.pb42k-guard
"""
import hashlib
import json
import struct
import sys
from pathlib import Path
from unicorn import Uc, UC_ARCH_ARM64, UC_MODE_ARM
from unicorn import arm64_const as A64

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
PROLOGUE = bytes.fromhex("3f801671")  # cmp w1, #0x5a0


def enc_b(src, dst):
    d = dst - src
    assert d % 4 == 0 and -(1 << 27) <= d < (1 << 27), (hex(src), hex(dst))
    return 0x14000000 | ((d // 4) & 0x3FFFFFF)


def rela_range(lm):
    e_shoff = struct.unpack_from("<Q", lm, 0x28)[0]
    e_shentsize, e_shnum, e_shstrndx = struct.unpack_from("<HHH", lm, 0x3A)
    secs = [struct.unpack_from("<IIQQQQIIQQ", lm, e_shoff + i * e_shentsize) for i in range(e_shnum)]
    shstr = secs[e_shstrndx][4]
    def nm(o): return lm[shstr + o:lm.index(b"\0", shstr + o)].decode()
    rela = next(s for s in secs if nm(s[0]) == ".rela.dyn")
    return rela[3], rela[3] + rela[5]


def emu_verify(lm, cave, hook, cave_new, hook_new):
    patched = bytearray(lm)
    patched[cave:cave + 32] = cave_new
    struct.pack_into("<I", patched, hook, hook_new)
    c_pg = cave & ~0xFFF
    h_pg = hook & ~0xFFF
    for w, h, want_block in ((3840, 2160, False), (3840, 2560, False), (4096, 2160, False), (4224, 2816, True), (4097, 2160, True), (3840, 2561, True)):
        mu = Uc(UC_ARCH_ARM64, UC_MODE_ARM)
        mu.mem_map(0, 0x2000)  # sentinel LR page at 0x1000
        mu.mem_map(c_pg, 0x2000)
        mu.mem_write(c_pg, bytes(patched[c_pg:c_pg + 0x2000]))
        if h_pg != c_pg:
            mu.mem_map(h_pg, 0x2000)
            mu.mem_write(h_pg, bytes(patched[h_pg:h_pg + 0x2000]))
        mu.reg_write(A64.UC_ARM64_REG_X1, w)
        mu.reg_write(A64.UC_ARM64_REG_X2, h)
        mu.reg_write(A64.UC_ARM64_REG_X30, 0x1000)
        mu.reg_write(A64.UC_ARM64_REG_X0, 0x1234)
        mu.emu_start(hook, 0x1000 if want_block else hook + 4, count=20)
        if want_block:
            assert mu.reg_read(A64.UC_ARM64_REG_X0) == 0
        else:
            assert mu.reg_read(A64.UC_ARM64_REG_PC) == hook + 4


def main():
    fw_root = Path(sys.argv[1])
    cat_root = Path(sys.argv[2])
    xml_targets = Path(sys.argv[3])
    ext_dir = Path(sys.argv[4])
    tdir = ext_dir / "targets"
    tdir.mkdir(parents=True, exist_ok=True)
    targets = []
    rows = []
    for key in sorted(BODY_MAP):
        model, fw = BODY_MAP[key]
        lm = next((fw_root / key).rglob("libmpr.so")).read_bytes()
        sha = hashlib.sha256(lm).hexdigest()
        vtxt = json.loads((cat_root / model / fw / "platform.json").read_text())["version_txt"]
        rs, re = rela_range(lm)
        xd = json.loads((xml_targets / f"{model}_{fw}.json").read_text())
        xc = [int(op["addr"], 16) for op in xd["modules"][0]["ops"] if op["op"] == "write" and int(op["addr"], 16) < 0x100000]
        xlo, xhi = min(xc), max(xc) + 4
        if model == "ILCE-6700" and fw == "2.00":
            cave = 0x64560  # verified 88B .rela.dyn gap before xml3x2 (0x645b8..0x6460c)
        else:
            cave = (xhi + 0x20 + 0x1F) & ~0x1F
        assert rs <= cave and cave + 32 <= re, (key, hex(cave), hex(rs), hex(re))
        assert cave + 32 <= xlo or cave >= xhi, (key, hex(cave), hex(xlo), hex(xhi))
        hook = lm.find(PROLOGUE)
        assert hook >= 0 and hook % 4 == 0
        cave_words = [
            0x7140043F,  # cmp w1, #1, lsl #12 (w > 4096)
            0x540000A8,  # b.hi +0x14
            0x7128005F,  # cmp w2, #0xa00 (h > 2560)
            0x54000068,  # b.hi +0x0c
            0x7116803F,  # cmp w1, #0x5a0
            enc_b(cave + 20, hook + 4),
            0x52800000,  # mov w0, #0
            0xD65F03C0,  # ret
        ]
        cave_new = b"".join(struct.pack("<I", w) for w in cave_words)
        hook_new = enc_b(hook, cave)
        emu_verify(lm, cave, hook, cave_new, hook_new)

        ops = [
            {"op": "guard", "space": "app", "file": "libmpr.so", "addr": "0x0", "bytes": lm[:16].hex()},
            {"op": "guard", "space": "app", "file": "libmpr.so", "addr": hex(hook + 4), "bytes": lm[hook + 4:hook + 20].hex()},
            {"op": "write", "space": "app", "file": "libmpr.so", "addr": hex(cave), "old": lm[cave:cave + 16].hex(), "new": cave_new[:16].hex()},
            {"op": "write", "space": "app", "file": "libmpr.so", "addr": hex(cave + 16), "old": lm[cave + 16:cave + 32].hex(), "new": cave_new[16:32].hex()},
            {"op": "write", "space": "app", "file": "libmpr.so", "addr": hex(hook), "old": lm[hook:hook + 4].hex(), "new": struct.pack("<I", hook_new).hex()},
        ]
        tfile = f"targets/{model}_{fw}.json"
        tdata = {
            "$schema": "../../../schemas/alext-target.schema.json",
            "model": model,
            "firmware": fw,
            "version_txt": vtxt,
            "core_api_min": 1,
            "modules": [{"name": "pb42k_guard", "kind": "app-code", "ops": ops}],
        }
        (ext_dir / tfile).write_text(json.dumps(tdata, indent=2) + "\n")
        targets.append({
            "model": model,
            "firmware": fw,
            "file": tfile,
            "status": "emulated",
            "evidence": (
                f"libmpr.so cave {hex(cave)}..{hex(cave+32)} (disjoint from xml3x2 {hex(xlo)}..{hex(xhi)}) "
                f"and hook {hex(hook)} verified against stock libmpr.so (sha256 {sha[:12]}...) and "
                f"Unicorn ARM64 emulated on 6 resolutions (3840x2160/2560, 4096x2160 pass; 4224x2816, 4097x2160, 3840x2561 return 0). "
                f"Not yet run on a camera."
            ),
        })
        rows.append(f"| {model} {fw} | `{hex(cave)}..{hex(cave+32)}` | `{hex(xlo)}..{hex(xhi)}` | `{hex(hook)}` |")
        print(f"OK {model:10s} {fw} cave={hex(cave)} hook={hex(hook)}")

    manifest = {
        "$schema": "../../schemas/alext-manifest.schema.json",
        "format": "alext/1",
        "id": "maximapple.pb42k-guard",
        "name": "Stateless 4.2K Playback Guard",
        "version": "1.0.0",
        "category": "recording",
        "summary": "Blocks in-camera playback of >4096x2560 clips in libmpr.so via a stateless 32-byte leaf cave across all 16 BIONZ XR bodies to avoid playback hangs.",
        "authors": [{"name": "Maximapple"}],
        "licence": "GPL-3.0-only",
        "based_on": [{
            "what": "Stateless leaf guard on ConvertLibSizeAndFrameRateToMprStreamProperty in libmpr.so",
            "by": "Maximapple",
            "licence": "GPL-3.0-only",
            "changes": "Generalized cave placement disjoint from maximapple.xml3x2 across all 16 BIONZ XR bodies (ILCE-6700 placed at 0x64560..0x64580).",
        }],
        "class": "code",
        "when": ["session"],
        "routes": ["card", "ram"],
        "targets": targets,
    }
    (ext_dir / "extension.json").write_text(json.dumps(manifest, indent=2) + "\n")
    readme = [
        "# Stateless 4.2K Playback Guard (`maximapple.pb42k-guard`)",
        "",
        "**Status: OFFLINE-EMULATED ONLY — not yet run on physical hardware.**",
        "",
        "Places a stateless 8-instruction (32-byte) leaf cave in `libmpr.so`'s `.rela.dyn` tail (strictly disjoint from `maximapple.xml3x2`) and hooks `ConvertLibSizeAndFrameRateToMprStreamProperty` (`cmp w1, #0x5a0`) to return `w0 = 0` for any clip with `width > 4096` or `height > 2560`.",
        "",
        "| Body | Guard cave | `xml3x2` cave | Hook |",
        "|---|---|---|---|",
        *rows,
        "",
        "## Regenerate & Emulate",
        "",
        "```bash",
        "python src/gen_pb42k_alpk.py /path/to/fw_root catalogue/cameras extensions/maximapple.xml3x2/targets extensions/maximapple.pb42k-guard",
        "```",
        "",
        "All `16/16` targets passed offline Unicorn ARM64 emulation across 6 resolutions. None has run on a camera yet.",
    ]
    (ext_dir / "README.md").write_text("\n".join(readme) + "\n")


if __name__ == "__main__":
    main()
