#!/usr/bin/env python3
"""Build and offline-verify maximapple.desqueeze-multi-ratio (alext/1 choice, 14/16 bodies).

Overrides VDF De-Squeeze Mode 1 (1.3x slot) height/width ratio constants in cpapp-b.bin
across 12 presets (1.33x, 1.3x, 1.5x, 1.6x, 1.8x, 2.0x full-width x 16:9 / 3:2 OpenGate).

- 13 bodies patch BOTH DSQ_CALC (main LCD/EVF/HDMI) and HDMI_MANUAL (2 sites).
- ILME-FX6 6.02 patches DSQ_CALC only (no HDMI_MANUAL helper in FX6 firmware).
- ILCE-7M4 6.02 and ILCE-7RM5 4.00 have no VDF De-Squeeze compiled in.
- 0 B overlap with maximapple.desqueeze-photo-protect and maximapple.desqueeze-af.
- Conflicts with maximapple.hdmi32 (shares Mode 1 ratio constants).

Status: OFFLINE-EMULATED ONLY — not yet tested on physical hardware.
"""
import argparse
import hashlib
import json
import struct
from pathlib import Path

from capstone import Cs, CS_ARCH_ARM, CS_MODE_THUMB
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_HOOK_CODE, UC_HOOK_MEM_UNMAPPED
from unicorn import arm_const as A

CP_BASE = 0x108000
EXT_DIR = Path(__file__).resolve().parents[1]
DEFAULT_PR_C = EXT_DIR.parent if (EXT_DIR.parent / "maximapple.hdmi32").exists() else None
PROTECT_TARGETS = EXT_DIR.parent / "maximapple.desqueeze-photo-protect" / "targets"

# (choice_id, label, help, num, den, lens, base)
CHOICES = [
    ("r133-169", "1.33x (16:9 -> 2.37:1)", "16:9 base, 1.33x lens (4/3): height/width = 27/64 (LCD 720x304).", 27,  64, "1.33x", "16:9"),
    ("r130-169", "1.3x (16:9 -> 2.31:1, stock)", "16:9 base, 1.3x lens (13/10): height/width = 45/104 (LCD 720x312, stock).", 45, 104, "1.3x", "16:9"),
    ("r150-169", "1.5x (16:9 -> 2.67:1)", "16:9 base, 1.5x lens: height/width = 3/8 (LCD 720x272).", 3,    8, "1.5x", "16:9"),
    ("r160-169", "1.6x (16:9 -> 2.84:1)", "16:9 base, 1.6x lens: height/width = 45/128 (LCD 720x252).", 45, 128, "1.6x", "16:9"),
    ("r180-169", "1.8x (16:9 -> 3.20:1)", "16:9 base, 1.8x lens: height/width = 5/16 (LCD 720x224).", 5,   16, "1.8x", "16:9"),
    ("r200-169", "2.0x Full (16:9 -> 3.56:1)", "16:9 base, 2.0x full-width: height/width = 9/32 (LCD 720x204). Mode 2 crop stays 3/8.", 9, 32, "2.0x", "16:9"),
    ("r133-32",  "1.33x (3:2 OG -> 2.00:1)", "3:2 OpenGate base, 1.33x lens (4/3): height/width = 1/2 (LCD 720x360).", 1,  2, "1.33x", "3:2"),
    ("r130-32",  "1.3x (3:2 OG -> 1.95:1)", "3:2 OpenGate base, 1.3x lens (13/10): height/width = 20/39 (LCD 720x368).", 20, 39, "1.3x", "3:2"),
    ("r150-32",  "1.5x (3:2 OG -> 2.25:1)", "3:2 OpenGate base, 1.5x lens: height/width = 4/9 (LCD 720x320).", 4,   9, "1.5x", "3:2"),
    ("r160-32",  "1.6x (3:2 OG -> 2.40:1)", "3:2 OpenGate base, 1.6x lens: height/width = 5/12 (LCD 720x300).", 5,  12, "1.6x", "3:2"),
    ("r180-32",  "1.8x (3:2 OG -> 2.70:1)", "3:2 OpenGate base, 1.8x lens: height/width = 10/27 (LCD 720x268).", 10, 27, "1.8x", "3:2"),
    ("r200-32",  "2.0x Full (3:2 OG -> 3.00:1)", "3:2 OpenGate base, 2.0x full-width: height/width = 1/3 (LCD 720x240). Mode 2 crop stays 3/8.", 1, 3, "2.0x", "3:2"),
]

# Body specs:
# (model, fw, sub, vtxt, kind, dsq_entry, m1_main_va, v_dsq, v_fmt, h_entry, h_sites, v_h_dsq, v_h_asp, v_h_fmt, v_h_out, has_flags_arg)
SPECS = [
    # Family A (5 bodies): m1_main = 4f f0 <num> 09 <den> 26; hdmi = <num> 24 <den> 25
    ("ILCE-6700", "2.00", "a6700_200",   "32001_06.2025052401", "A",  0x6ba392, 0x6ba3e8, 0x778, 0x6a8, 0x1f6564, (0x1f659a, 0x1f662e), 0x778, 0x4a8, 0x468, 0x6a8, True),
    ("ZV-E1",     "2.02", "zve1_202",    "32000_08.2025101101", "A",  0x6ba80a, 0x6ba860, 0x778, 0x6a8, 0x1f6250, (0x1f6286, 0x1f631a), 0x778, 0x4a8, 0x468, 0x6a8, True),
    ("ILCE-7CM2", "2.01", "a7c2_201",    "32014_05.2025101101", "A",  0x6ce33e, 0x6ce394, 0x778, 0x6b0, 0x1f9514, (0x1f954a, 0x1f95de), 0x778, 0x4a8, 0x468, 0x6b0, True),
    ("ILCE-7CR",  "2.01", "a7cr_201",    "32013_05.2025101101", "A",  0x6ce556, 0x6ce5ac, 0x778, 0x6b0, 0x1f9534, (0x1f956a, 0x1f95fe), 0x778, 0x4a8, 0x468, 0x6b0, True),
    ("ILCE-9M3",  "4.00", "a9m3_400",    "32005_07.2025101101", "A",  0x7255ae, 0x725604, 0x790, 0x6c0, 0x1fbc40, (0x1fbc76, 0x1fbd0a), 0x790, 0x488, 0x448, 0x6c0, True),
    # Family B (7 bodies): m1_main = 4f f0 <num> 0a <den> 25; hdmi = <num> 25 <den> 24
    ("ILCE-1",    "4.00", "a1_400",      "39185_14.2025110501", "B",  0x1e5928, 0x1e59a8, 0x798, 0x6c8, 0x1e5e3c, (0x1e5e74, 0x1e5f84), 0x798, 0x490, 0x450, 0x6c8, True),
    ("ILCE-1M2",  "4.00", "a1m2_400",    "34023_06.2025100701", "B",  0x1fae78, 0x1faeee, 0x798, 0x6d0, 0x1fb370, (0x1fb3ac, 0x1fb480), 0x798, 0x4c0, 0x480, 0x6d0, True),
    ("ILCE-7SM3", "5.01", "a7s3_501",    "39183_16.2026041504", "B",  0x1e4e50, 0x1e4ed0, 0x798, 0x6c8, 0x1e5364, (0x1e539c, 0x1e54ac), 0x798, 0x490, 0x450, 0x6c8, True),
    ("ZV-E10M2",  "1.02", "zve10m2_102", "33002_03.2025101101", "B",  0x1e0624, 0x1e06a4, 0x798, 0x6c8, 0x1e0b38, (0x1e0b70, 0x1e0c80), 0x798, 0x490, 0x450, 0x6c8, True),
    ("ILME-FX3",  "7.02", "fx3_702",     "39180_21.2025122503", "B",  0x1df680, 0x1df700, 0x758, 0x698, 0x1dfb18, (0x1dfb50, 0x1dfc60), 0x758, 0x468, 0x428, 0x698, False),
    ("ILME-FX3A", "2.02", "fx3a_202",    "39181_05.2025122504", "B",  0x1df680, 0x1df700, 0x758, 0x698, 0x1dfb18, (0x1dfb50, 0x1dfc60), 0x758, 0x468, 0x428, 0x698, False),
    ("ILME-FX30", "6.01", "fx30_601",    "31182_15.2025122501", "B",  0x1e2f10, 0x1e2f90, 0x758, 0x698, 0x1e33a8, (0x1e33e0, 0x1e34f0), 0x758, 0x468, 0x428, 0x698, False),
    # Family B2 (FX2): m1_main = 4f f0 <den> 09 4f f0 <num> 0a (8B); hdmi = <num> 25 <den> 24
    ("ILME-FX2",  "1.01", "fx2_101",     "45002_02.2025101101", "B2", 0x1fa0c0, 0x1fa162, 0x798, 0x688, 0x1fa728, (0x1fa766, 0x1fa876), 0x798, 0x4c0, 0x480, 0x6d0, True),
    # Family C (FX6): m1_main = 4f f0 <num> 0a <den> 26; no HDMI_MANUAL helper
    ("ILME-FX6",  "6.02", "fx6_602",     "49186_18.2026091001", "C",  0x60b2ec, 0x60b35c, 0x708, 0x658, 0,        (),                     0,     0,     0,     0,     False),
]


def find_cp(fw_root: Path, sub: str) -> Path:
    for rel in ("0700_part_image/dev/nflasha8/cpapp-b.bin", "0700_part_image/dev/nflasha8_unpacked/cpapp-b.bin"):
        p = fw_root / sub / rel
        if p.exists():
            return p
    raise FileNotFoundError(sub)


def encode_m1(kind: str, num: int, den: int):
    assert 1 <= num <= 255 and 1 <= den <= 255
    if kind == "A":
        return bytes([0x4f, 0xf0, num, 0x09, den, 0x26]), bytes([num, 0x24, den, 0x25])
    if kind == "B":
        return bytes([0x4f, 0xf0, num, 0x0a, den, 0x25]), bytes([num, 0x25, den, 0x24])
    if kind == "B2":
        return bytes([0x4f, 0xf0, den, 0x09, 0x4f, 0xf0, num, 0x0a]), bytes([num, 0x25, den, 0x24])
    if kind == "C":
        return bytes([0x4f, 0xf0, num, 0x0a, den, 0x26]), b""
    raise ValueError(kind)


def verify_capstone(md, kind, main_b, hdmi_b, num, den, m1_main_va, h_sites):
    ins_m = list(md.disasm(main_b, m1_main_va))
    assert len(ins_m) == 2, (kind, ins_m)
    if kind == "A":
        assert ins_m[0].mnemonic == "mov.w" and ins_m[0].op_str == f"sb, #{hex(num) if num >= 10 else num}"
        assert ins_m[1].mnemonic == "movs" and ins_m[1].op_str == f"r6, #{hex(den) if den >= 10 else den}"
    elif kind == "B":
        assert ins_m[0].mnemonic == "mov.w" and ins_m[0].op_str == f"sl, #{hex(num) if num >= 10 else num}"
        assert ins_m[1].mnemonic == "movs" and ins_m[1].op_str == f"r5, #{hex(den) if den >= 10 else den}"
    elif kind == "B2":
        assert ins_m[0].mnemonic == "mov.w" and ins_m[0].op_str == f"sb, #{hex(den) if den >= 10 else den}"
        assert ins_m[1].mnemonic == "mov.w" and ins_m[1].op_str == f"sl, #{hex(num) if num >= 10 else num}"
    elif kind == "C":
        assert ins_m[0].mnemonic == "mov.w" and ins_m[0].op_str == f"sl, #{hex(num) if num >= 10 else num}"
        assert ins_m[1].mnemonic == "movs" and ins_m[1].op_str == f"r6, #{hex(den) if den >= 10 else den}"
    if hdmi_b:
        ins_h = list(md.disasm(hdmi_b, h_sites[0]))
        assert len(ins_h) == 2
        if kind == "A":
            assert ins_h[0].op_str == f"r4, #{hex(num) if num >= 10 else num}"
            assert ins_h[1].op_str == f"r5, #{hex(den) if den >= 10 else den}"
        else:
            assert ins_h[0].op_str == f"r5, #{hex(num) if num >= 10 else num}"
            assert ins_h[1].op_str == f"r4, #{hex(den) if den >= 10 else den}"


def expected_rect(w, h, num, den):
    oh = ((w * num + 2 * den) // den) & 0xFFFC
    oy = (h - oh) // 2
    return [0, oy, w, oh]


def emu_dsq_m1(cp_bytes, entry_va, w, h, v_dsq, v_fmt, has_flags_arg):
    uc = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
    uc.mem_map(0x100000, 0x1600000)
    uc.mem_map(0x2000000, 0x100000)
    uc.mem_write(CP_BASE, cp_bytes)
    RET, STK, CTX, OUT, VTBL = 0x20F0000, 0x20E0000, 0x2010000, 0x2020000, 0x2030000
    STUB_DSQ, STUB_FMT, MODE_BUF = 0x2040000, 0x2040100, 0x2050000
    uc.mem_write(MODE_BUF, bytes([1, 1, 0, 0]))
    uc.mem_write(CTX, struct.pack("<I", VTBL))
    uc.mem_write(VTBL + v_dsq, struct.pack("<I", STUB_DSQ | 1))
    uc.mem_write(VTBL + v_fmt, struct.pack("<I", STUB_FMT | 1))
    uc.mem_write(OUT, b"\xAA" * 8)
    unmapped = []
    uc.hook_add(UC_HOOK_MEM_UNMAPPED, lambda u, acc, ad, sz, v, _: (unmapped.append((hex(ad), hex(u.reg_read(A.UC_ARM_REG_PC)))), False)[1])
    uc.hook_add(UC_HOOK_CODE, lambda u, ad, sz, _: (u.reg_write(A.UC_ARM_REG_R0, MODE_BUF), u.reg_write(A.UC_ARM_REG_PC, u.reg_read(A.UC_ARM_REG_LR))), begin=STUB_DSQ, end=STUB_DSQ)
    uc.hook_add(UC_HOOK_CODE, lambda u, ad, sz, _: (u.reg_write(A.UC_ARM_REG_R0, 0), u.reg_write(A.UC_ARM_REG_R1, 0), u.reg_write(A.UC_ARM_REG_PC, u.reg_read(A.UC_ARM_REG_LR))), begin=STUB_FMT, end=STUB_FMT)
    stack = [3, 0, OUT, CTX, 1] if has_flags_arg else [3, OUT, CTX, 1]
    for i, v in enumerate(stack):
        uc.mem_write(STK + 4 * i, struct.pack("<I", v))
    uc.reg_write(A.UC_ARM_REG_R0, 0)
    uc.reg_write(A.UC_ARM_REG_R1, (w & 0xFFFF) | ((h & 0xFFFF) << 16))
    uc.reg_write(A.UC_ARM_REG_R2, 1)
    uc.reg_write(A.UC_ARM_REG_R3, 2)  # aspect = 2 (16:9)
    uc.reg_write(A.UC_ARM_REG_SP, STK)
    uc.reg_write(A.UC_ARM_REG_LR, RET | 1)
    uc.emu_start(entry_va | 1, RET, count=5000)
    assert not unmapped, unmapped
    return list(struct.unpack("<4H", bytes(uc.mem_read(OUT, 8))))


def emu_hdmi_m1(cp_bytes, h_entry, w, h, v_dsq, v_asp, v_fmt, v_out, dev_mode):
    uc = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
    uc.mem_map(0x100000, 0x1600000)
    uc.mem_map(0x2000000, 0x100000)
    uc.mem_write(CP_BASE, cp_bytes)
    RET, STK, CTX, RECT, VTBL = 0x20F0000, 0x20E0000, 0x2010000, 0x2020000, 0x2030000
    S_DSQ, S_ASP, S_FMT, S_OUT, MODE_BUF = 0x2040000, 0x2040100, 0x2040200, 0x2040300, 0x2050000
    uc.mem_write(MODE_BUF, bytes([1, 1, 0, 0]))
    uc.mem_write(CTX, struct.pack("<I", VTBL))
    uc.mem_write(VTBL + v_dsq, struct.pack("<I", S_DSQ | 1))
    uc.mem_write(VTBL + v_asp, struct.pack("<I", S_ASP | 1))
    uc.mem_write(VTBL + v_fmt, struct.pack("<I", S_FMT | 1))
    uc.mem_write(VTBL + v_out, struct.pack("<I", S_OUT | 1))
    uc.mem_write(RECT, struct.pack("<4H", 0, 0, w, h))
    unmapped = []
    uc.hook_add(UC_HOOK_MEM_UNMAPPED, lambda u, acc, ad, sz, v, _: (unmapped.append((hex(ad), hex(u.reg_read(A.UC_ARM_REG_PC)))), False)[1])
    uc.hook_add(UC_HOOK_CODE, lambda u, ad, sz, _: (u.reg_write(A.UC_ARM_REG_R0, MODE_BUF), u.reg_write(A.UC_ARM_REG_PC, u.reg_read(A.UC_ARM_REG_LR))), begin=S_DSQ, end=S_DSQ)
    uc.hook_add(UC_HOOK_CODE, lambda u, ad, sz, _: (u.reg_write(A.UC_ARM_REG_R0, dev_mode), u.reg_write(A.UC_ARM_REG_PC, u.reg_read(A.UC_ARM_REG_LR))), begin=S_ASP, end=S_ASP)
    uc.hook_add(UC_HOOK_CODE, lambda u, ad, sz, _: (u.reg_write(A.UC_ARM_REG_R0, 2), u.reg_write(A.UC_ARM_REG_PC, u.reg_read(A.UC_ARM_REG_LR))), begin=S_FMT, end=S_FMT)
    uc.hook_add(UC_HOOK_CODE, lambda u, ad, sz, _: (u.reg_write(A.UC_ARM_REG_R0, 0), u.reg_write(A.UC_ARM_REG_PC, u.reg_read(A.UC_ARM_REG_LR))), begin=S_OUT, end=S_OUT)
    uc.mem_write(STK, struct.pack("<I", CTX))
    uc.reg_write(A.UC_ARM_REG_R0, 0)
    uc.reg_write(A.UC_ARM_REG_R1, 0)
    uc.reg_write(A.UC_ARM_REG_R2, (w & 0xFFFF) | ((h & 0xFFFF) << 16))
    uc.reg_write(A.UC_ARM_REG_R3, RECT)
    uc.reg_write(A.UC_ARM_REG_SP, STK)
    uc.reg_write(A.UC_ARM_REG_LR, RET | 1)
    uc.emu_start(h_entry | 1, RET, count=5000)
    assert not unmapped, unmapped
    return list(struct.unpack("<4H", bytes(uc.mem_read(RECT, 8))))


def check_overlaps(model, fw, writes, pr_c_ext: Path = None):
    ov = []
    # Check against ALL sibling extensions except hdmi32 (declared in conflicts)
    if pr_c_ext is not None and pr_c_ext.exists():
        for tf in sorted(pr_c_ext.glob("*/targets/*.json")):
            ext = tf.parents[1].name
            if ext == "maximapple.hdmi32" or tf.name != f"{model}_{fw}.json":
                continue
            d = json.loads(tf.read_text())
            for mod in d.get("modules", []):
                for op in mod.get("ops", []):
                    if op.get("space") != "cp" or op["op"] not in ("write", "load"):
                        continue
                    ha = int(op["addr"], 16)
                    raw = op.get("new", op.get("blob", ""))
                    if isinstance(raw, dict):
                        vals = d.get("values", {}).get(raw.get("option", ""), {})
                        ln = max((len(bytes.fromhex(v)) for v in vals.values()), default=0)
                    else:
                        ln = len(bytes.fromhex(raw))
                    hb = ha + ln
                    for wa, wb in writes:
                        if wa < hb and ha < wb:
                            ov.append((ext, hex(wa), hex(wb), hex(ha), hex(hb)))
    # Also check against expanded desqueeze-photo-protect!
    pt = PROTECT_TARGETS / f"{model}_{fw}.json"
    if pt.exists():
        d = json.loads(pt.read_text())
        for mod in d.get("modules", []):
            for op in mod.get("ops", []):
                if op.get("space") != "cp" or op["op"] != "write":
                    continue
                ha = int(op["addr"], 16)
                hb = ha + len(bytes.fromhex(op["new"]))
                for wa, wb in writes:
                    if wa < hb and ha < wb:
                        ov.append(("maximapple.desqueeze-photo-protect(23A)", hex(wa), hex(wb), hex(ha), hex(hb)))
    return ov


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--fw-root", type=Path, required=True)
    ap.add_argument("--pr-c-ext", type=Path, default=DEFAULT_PR_C, help="Optional extensions dir for overlap checks")
    ap.add_argument("--build", action="store_true")
    args = ap.parse_args()

    md = Cs(CS_ARCH_ARM, CS_MODE_THUMB)
    tdir = EXT_DIR / "targets"
    tdir.mkdir(parents=True, exist_ok=True)
    targets_manifest = []
    summary = []
    total_emu = 0

    for (model, fw, sub, vtxt, kind, dsq_entry, m1_main_va, v_dsq, v_fmt,
         h_entry, h_sites, v_h_dsq, v_h_asp, v_h_fmt, v_h_out, has_flags_arg) in SPECS:
        cp = find_cp(args.fw_root, sub).read_bytes()
        sha = hashlib.sha256(cp).hexdigest()
        stock_m1, stock_h = encode_m1(kind, 45, 104)
        assert cp[m1_main_va - CP_BASE : m1_main_va - CP_BASE + len(stock_m1)] == stock_m1, (model, "m1 stock mismatch")
        for hs in h_sites:
            assert cp[hs - CP_BASE : hs - CP_BASE + len(stock_h)] == stock_h, (model, hex(hs), "hdmi stock mismatch")

        writes = [(m1_main_va, m1_main_va + len(stock_m1))] + [(hs, hs + len(stock_h)) for hs in h_sites]
        ov = check_overlaps(model, fw, writes, args.pr_c_ext)
        assert not ov, f"Overlap on {model}: {ov}"

        # Build ops (guards + per-choice conditional writes, skipping no-op stock 1.3x 16:9!)
        ops = [{"op": "guard", "space": "cp", "addr": hex(m1_main_va), "bytes": stock_m1.hex()}]
        for hs in h_sites:
            ops.append({"op": "guard", "space": "cp", "addr": hex(hs), "bytes": stock_h.hex()})
        for cid, _, _, num, den, _, _ in CHOICES:
            mb, hb = encode_m1(kind, num, den)
            verify_capstone(md, kind, mb, hb, num, den, m1_main_va, h_sites)
            if mb != stock_m1:
                ops.append({
                    "op": "write",
                    "if": {"option": "ratio", "is": cid},
                    "space": "cp",
                    "addr": hex(m1_main_va),
                    "old": stock_m1.hex(),
                    "new": mb.hex(),
                })
            for hs in h_sites:
                if hb != stock_h:
                    ops.append({
                        "op": "write",
                        "if": {"option": "ratio", "is": cid},
                        "space": "cp",
                        "addr": hex(hs),
                        "old": stock_h.hex(),
                        "new": hb.hex(),
                    })

        # Verify ALL 12 choices in fresh Unicorn (DSQ_CALC + both HDMI_MANUAL paths!)
        for cid, _, _, num, den, _, _ in CHOICES:
            mb, hb = encode_m1(kind, num, den)
            patched = bytearray(cp)
            patched[m1_main_va - CP_BASE : m1_main_va - CP_BASE + len(mb)] = mb
            for hs in h_sites:
                patched[hs - CP_BASE : hs - CP_BASE + len(hb)] = hb
            # Verify LCD (720x480) & FHD (1920x1080) on DSQ_CALC
            r_lcd = emu_dsq_m1(bytes(patched), dsq_entry, 720, 480, v_dsq, v_fmt, has_flags_arg)
            assert r_lcd == expected_rect(720, 480, num, den), (model, cid, "LCD", r_lcd)
            r_fhd = emu_dsq_m1(bytes(patched), dsq_entry, 1920, 1080, v_dsq, v_fmt, has_flags_arg)
            assert r_fhd == expected_rect(1920, 1080, num, den), (model, cid, "FHD", r_fhd)
            total_emu += 2
            # Verify BOTH HDMI_MANUAL paths (dev_mode=3 -> h_sites[0], dev_mode=7 -> h_sites[1])
            if h_sites:
                r_h1 = emu_hdmi_m1(bytes(patched), h_entry, 1920, 1080, v_h_dsq, v_h_asp, v_h_fmt, v_h_out, 3)
                assert r_h1 == expected_rect(1920, 1080, num, den), (model, cid, "HDMI1", r_h1)
                r_h2 = emu_hdmi_m1(bytes(patched), h_entry, 1920, 1080, v_h_dsq, v_h_asp, v_h_fmt, v_h_out, 7 if kind == "A" else 8)
                assert r_h2 == expected_rect(1920, 1080, num, den), (model, cid, "HDMI2", r_h2)
                total_emu += 2
            # Putback SHA-256 exact
            patched[m1_main_va - CP_BASE : m1_main_va - CP_BASE + len(stock_m1)] = stock_m1
            for hs in h_sites:
                patched[hs - CP_BASE : hs - CP_BASE + len(stock_h)] = stock_h
            assert hashlib.sha256(patched).hexdigest() == sha

        tj = {
            "$schema": "../../../schemas/alext-target.schema.json",
            "model": model,
            "firmware": fw,
            "version_txt": vtxt,
            "core_api_min": 4,
            "modules": [{"name": "desqueeze_multi_ratio", "kind": "patchset", "ops": ops}],
        }
        if args.build:
            (tdir / f"{model}_{fw}.json").write_text(json.dumps(tj, indent=2) + "\n")

        hdmi_note = f"HDMI={[hex(x) for x in h_sites]}" if h_sites else "DSQ_CALC only (no HDMI_MANUAL on FX6)"
        targets_manifest.append({
            "model": model,
            "firmware": fw,
            "file": f"targets/{model}_{fw}.json",
            "status": "emulated",
            "evidence": f"OFFLINE-EMULATED ONLY — not yet tested on physical hardware. Verified against cpapp-b.bin sha256={sha[:16]}: Capstone+fresh Unicorn passed all 12 ratios (DSQ_CALC 720x480 & 1920x1080; {hdmi_note}); 0 B overlap w/ desqueeze-photo-protect & desqueeze-af; conflicts w/ hdmi32; putback SHA-256 exact.",
        })
        summary.append({
            "model": model, "fw": fw, "family": kind, "sha16": sha[:16],
            "m1_main": hex(m1_main_va), "hdmi_sites": [hex(x) for x in h_sites],
            "choices_verified": len(CHOICES), "overlap_non_hdmi32": 0,
        })
        print(f"PASS [Fam{kind:2s}] {model:10s} {fw} sha={sha[:16]} m1={m1_main_va:#x} {hdmi_note} (12/12 ratios)")

    if args.build:
        manifest = {
            "$schema": "../../schemas/alext-manifest.schema.json",
            "format": "alext/1",
            "id": "maximapple.desqueeze-multi-ratio",
            "name": "De-Squeeze Multi-Ratio Selector (16:9 & 3:2)",
            "version": "1.0.0",
            "category": "display",
            "summary": "Overrides VDF De-Squeeze Mode 1 height/width ratio (1.33x-2.0x full-width, 16:9 or 3:2 OpenGate) in cpapp-b.bin (14 bodies, RAM-only, core API 4; conflicts w/ hdmi32).",
            "authors": [{"name": "Maximapple"}],
            "licence": "GPL-3.0-only",
            "based_on": [
                {
                    "what": "VDF de-squeeze dynamic ratio instruction sites (0x6ba3e8 / 0x1f659a / 0x1f662e on ILCE-6700 2.00) and ratio table",
                    "by": "Himpq and Pilot/FireHydrant contributors",
                    "url": "https://github.com/Himpq/Pilot",
                    "licence": "MIT",
                    "changes": "Ported Mode 1 ratio overrides across 14 BIONZ XR firmwares (Family A/B/B2/C) as a declarative alext/1 choice extension with Capstone and Unicorn verification."
                },
                {
                    "what": "alext/1 extension format and core API 4 cp space",
                    "by": "Arcane Lantern",
                    "url": "https://github.com/ArcaneLantern",
                    "licence": "GPL-3.0-only",
                    "changes": "Packaged verified CP-RAM ratio patches as an alext/1 choice extension."
                }
            ],
            "class": "code",
            "when": ["session", "wake"],
            "routes": ["card", "ram"],
            "requires": {"core_api": 4},
            "conflicts": ["maximapple.hdmi32"],
            "options": [
                {
                    "id": "ratio",
                    "label": "De-Squeeze Ratio (Mode 1)",
                    "help": "Height/width ratio for VDF De-Squeeze Mode 1 (1.3x slot). 2.0x crop (Mode 2) stays stock 3/8 (2.67:1 on both 16:9 and 3:2). Pair with desqueeze-photo-protect.",
                    "type": "choice",
                    "default": "r150-169",
                    "choices": [{"id": cid, "label": lbl, "help": hlp} for cid, lbl, hlp, *_ in CHOICES],
                }
            ],
            "targets": targets_manifest,
        }
        (EXT_DIR / "extension.json").write_text(json.dumps(manifest, indent=2) + "\n")
        (EXT_DIR.parent.parent / "multi_ratio_verify_summary.json").write_text(json.dumps(summary, indent=2) + "\n")

    print(f"\nALL 14/16 BODIES x 12 RATIOS VERIFIED ({total_emu} fresh Unicorn runs, 0 non-hdmi32 overlaps).")


if __name__ == "__main__":
    main()
