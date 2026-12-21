#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 Maximapple
# Based on Arcane Lantern's dsqmenu_c2_v1 / dsqmenu_v7 (https://github.com/ArcaneLantern)
# and ZV-E1 port dsqmenu_zv_v1, GPL-3.0-only.

"""Reproducible Unicorn offline verification harness for De-Squeeze menu ports.

Verifies BOTH:
  1. Thumb-2 cpapp-b.bin: descriptor guards, fit/ratio/layout functions across all 9 states x 6 panels
     x movie/stills x flag=0,1 against the reference dsqmenu_v7/dsqmenu_c2_v1 geometry.
  2. ARM64 menu block (extracted directly from the committed catalogue/cameras/<MODEL>/<FW>/desqueeze-menu.json
     code slot writes, run against real appFw.so and libObj.so bytes): all 9x9 movie+stills commit transitions,
     staging, avail, cond, read-only sony_get diagnostic, forbidden native commit/setter never executed,
     guard failures, DMA failures, label creation/error codes, resource release, callee-saved regs, and
     untouched bytes outside patch sites.

STATUS: OFFLINE-EMULATED ONLY — not yet tested on physical hardware.

Dependencies (src/ only; catalogue/tools and catalogue/tests remain stdlib-only):
  unicorn, capstone, pyelftools, ziglang

Usage:
  python catalogue/features/desqueeze-menu/src/emu_dsq_menu.py --firmware-root DIR
  python catalogue/features/desqueeze-menu/src/emu_dsq_menu.py --firmware-root DIR --body ILCE-7CR/2.01
"""

import argparse
import json
import os
import struct
import sys
from pathlib import Path

import capstone as C
import unicorn as U
import unicorn.arm64_const as A
import unicorn.arm_const as AR

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
REPO = HERE.parents[3]
sys.path.insert(0, str(HERE))
import build_dsq_menu as BM  # noqa: E402

B = BM.CP_BASE
N = BM.N
PANELS = {0: (1024, 768), 1: (720, 480), 2: (1920, 1080), 3: (480, 480), 4: (960, 540), 5: (1024, 540)}
WANT_REAR = [
    (0, 0, 720, 480), (0, 60, 720, 360), (0, 80, 720, 320), (0, 90, 720, 300), (0, 99, 720, 282),
    (90, 0, 540, 480), (120, 0, 480, 480), (135, 0, 450, 480), (149, 0, 422, 480),
]
WANT_EVF_STILLS = [
    (0, 42, 1024, 684), (0, 128, 1024, 512), (0, 157, 1024, 454), (0, 171, 1024, 426), (0, 184, 1024, 400),
    (80, 0, 864, 768), (128, 0, 768, 768), (152, 0, 720, 768), (174, 0, 676, 768),
]
WANT_HDMI_STILLS = [
    (150, 0, 1620, 1080), (0, 60, 1920, 960), (0, 114, 1920, 852), (0, 140, 1920, 800), (0, 164, 1920, 752),
    (353, 0, 1214, 1080), (420, 0, 1080, 1080), (454, 0, 1012, 1080), (484, 0, 952, 1080),
]
CHANGED_PAIRS = [[0, 1], [0, 5], [1, 1], [1, 5], [2, 1], [2, 5], [5, 1]]

# ARM64 emulation memory layout
BLOCK, DATA, STOP = 0x40000000, 0x40100000, 0x40200000
SYSVAR, FAKEFN, MAPVA, LIBOBJ = 0x60000000, 0x61000000, 0x62000000, 0x63000000
FAKE_ID = 0x1000042


# ---------------------------------------------------------------- Thumb-2 cpapp-b.bin verification

def _thumb(img, fn, regs, stack=b""):
    mu = U.Uc(U.UC_ARCH_ARM, U.UC_MODE_THUMB)
    mu.mem_map(B, (len(img) + 0xFFFF) & ~0xFFFF)
    mu.mem_write(B, img)
    mu.mem_map(0x7F000000, 0x10000)
    stop, sp = 0x7F000100, 0x7F00F000
    mu.mem_write(sp, stack)
    for r, v in [(AR.UC_ARM_REG_SP, sp), (AR.UC_ARM_REG_LR, stop | 1)] + list(regs):
        mu.reg_write(r, v)
    mu.emu_start(fn | 1, stop, count=500)
    assert mu.reg_read(AR.UC_ARM_REG_PC) == stop
    return mu


def cp_layout(cp_img, T, panel, picture, w, h, flag=0):
    cpd = T["cp"]
    mu = _thumb(cp_img, cpd["fit"], [(AR.UC_ARM_REG_R0, panel), (AR.UC_ARM_REG_R1, picture)])
    fit = mu.reg_read(AR.UC_ARM_REG_R0)
    out = 0x7F008000
    stack = struct.pack("<II", fit, out) if T["shared_ratio"] else struct.pack("<III", fit, flag, out)
    mu = _thumb(cp_img, cpd["ratio"],
                [(AR.UC_ARM_REG_R0, 0), (AR.UC_ARM_REG_R1, h << 16 | w),
                 (AR.UC_ARM_REG_R2, panel), (AR.UC_ARM_REG_R3, picture)],
                stack)
    return fit, struct.unpack("<4H", mu.mem_read(out, 8))


def state_cp_image(T, cp, cand, movie, stills):
    img = bytearray(cp)
    for name, first, nw, _g in T["lines"]:
        is_movie = name in ("A",) or (name.startswith("T") and not name.startswith("ST")) or name == "B"
        w = cand[name][movie if is_movie else stills]
        struct.pack_into("<%dI" % nw, img, first - B, *w)
    return bytes(img)


def verify_cpapp(model_fw, T, cp):
    cpd = T["cp"]
    cand = BM.candidates(T, cp)
    md = C.Cs(C.CS_ARCH_ARM, C.CS_MODE_THUMB)
    # Check layout calls fit -> (on_check -> calc ->) ratio
    win = [i for i in md.disasm(cp[cpd["layout"] + 0x200 - B:cpd["layout"] + 0x340 - B], cpd["layout"] + 0x200) if i.mnemonic == "bl"]
    targets = [int(i.op_str.lstrip("#"), 16) for i in win]
    if T["shared_ratio"]:
        assert cpd["fit"] in targets and cpd["ratio"] in targets and targets.index(cpd["fit"]) < targets.index(cpd["ratio"]), targets
    else:
        want = [cpd["fit"], cpd["on_check"], cpd["calculator"], cpd["ratio"]]
        assert [t for t in targets if t in want] == want, targets
    # Emulate all 9 states across all 6 panels (movie & stills)
    for k in range(N):
        img = state_cp_image(T, cp, cand, k, k)
        movie_only = state_cp_image(T, cp, cand, k, 0)
        fit_m, rear_m = cp_layout(img, T, 1, 2, 720, 480)
        assert fit_m == BM.FITS[k] and rear_m == WANT_REAR[k], (model_fw, k, "movie", fit_m, rear_m)
        fit_s, rear_s = cp_layout(img, T, 1, 1, 720, 480)
        assert fit_s == (0 if k == 0 else BM.FITS[k]) and rear_s == WANT_REAR[k], (model_fw, k, "stills", fit_s, rear_s)
        assert cp_layout(img, T, 0, 1, 1024, 768)[1] == WANT_EVF_STILLS[k], (model_fw, k, "evf")
        assert cp_layout(img, T, 2, 1, 1920, 1080)[1] == WANT_HDMI_STILLS[k], (model_fw, k, "hdmi")
        if not T["shared_ratio"]:
            changed = []
            for p, (w, h) in PANELS.items():
                for pic in range(6):
                    if cp_layout(img, T, p, pic, w, h)[1] != cp_layout(movie_only, T, p, pic, w, h)[1]:
                        changed.append([p, pic])
            assert changed == ([] if k == 0 else CHANGED_PAIRS), (model_fw, k, changed)
        # Flag=1 (100/235 path) never broken
        _f, _r = cp_layout(img, T, 1, 2, 720, 480, flag=1)
        assert _r[2] > 0 and _r[3] > 0
    # Shortcut alone (SS=SS_ON) is harmless for equal pairs
    ss_img = bytearray(cp)
    struct.pack_into("<I", ss_img, cpd["SS"] - B, BM.SS_ON)
    for p, (w, h) in PANELS.items():
        assert cp_layout(bytes(ss_img), T, p, p, w, h)[1] == (0, 0, w, h), (model_fw, "SS", p)


# ---------------------------------------------------------------- ARM64 menu block verification

def load_block_from_catalogue(model_fw):
    model, fw = model_fw.split("/", 1)
    doc = json.loads((REPO / "catalogue" / "cameras" / model / fw / "desqueeze-menu.json").read_text(encoding="utf-8"))
    img = bytearray(8192)
    max_end = 0
    for op in doc["target"]["modules"][0]["ops"]:
        if op["op"] == "write" and op.get("alloc") == "code":
            a = int(op["addr"], 16)
            b = bytes.fromhex(op["new"])
            img[a:a + len(b)] = b
            max_end = max(max_end, a + len(b))
    e_avail, e_get, e_set, e_commit, rows_off, nrows, e_cond = struct.unpack_from("<7I", img, 0x18)
    assert nrows == N
    return bytes(img[:max_end]), dict(avail=e_avail, get=e_get, set=e_set, commit=e_commit, cond=e_cond), rows_off


class BlockEmu:
    def __init__(self, T, e, lib, cp, image, rows, aliases, state=0, still=None, sysmode=3,
                 fail=None, staged=0, native=0, s16=True, sony_code_ok=True, lib_cfg=None):
        self.T, self.e, self.lib, self.cp_file, self.rows, self.aliases = T, e, lib, cp, rows, aliases
        self.cand = BM.candidates(T, cp)
        self.fail = fail or {}
        self.native = native
        self.lib_cfg = dict({"dlsym": True, "guard": True, "impl": True, "table": True,
                             "id": FAKE_ID, "open": True, "short": False, "fail_at": None}, **(lib_cfg or {}))
        self.next_id = FAKE_ID
        self.calls, self.fds, self.maps, self.pw, self.forbidden = [], set(), [], [], []
        self.phys = 0x4C0001000
        self.mu = mu = U.Uc(U.UC_ARCH_ARM64, U.UC_MODE_ARM)

        f = T["funcs"]
        pages = {a & ~0xFFF for a in f.values()} | {(r + o) & ~0xFFF for r in rows.values() for o in (0, T["row_bytes"] - 1)}
        for p in sorted(pages):
            mu.mem_map(p, 0x1000)
            mu.mem_write(p, e.at(p, 0x1000).ljust(0x1000, b"\0"))
        if not sony_code_ok:
            mu.mem_write(f["sony_get"] + 8, b"\0\0\0\0")

        mu.mem_map(SYSVAR, 0x1000)
        mu.mem_write(SYSVAR, struct.pack("<I", sysmode))
        mu.mem_map(FAKEFN, 0x1000)
        mu.mem_map(MAPVA, 0x2000)
        mu.mem_map(0x70000000, 0x100000)
        mu.mem_map(BLOCK, (len(image) + 0xFFF) & ~0xFFF)
        img = bytearray(image)
        struct.pack_into("<QQ", img, 8, 0, DATA)
        mu.mem_write(BLOCK, bytes(img))
        mu.mem_map(DATA, 0x1000)
        mu.mem_write(DATA, struct.pack("<I", staged))
        mu.mem_map(STOP, 0x1000)

        lo = T["libobj"]
        mu.mem_map(LIBOBJ, 0x300000)
        mu.mem_write(LIBOBJ + lo["inst"], lib.at(lo["inst"], 28))
        mu.mem_write(LIBOBJ + lo["mktext"], lib.at(lo["mktext"], 32))
        if not self.lib_cfg["guard"]:
            mu.mem_write(LIBOBJ + lo["mktext"] + 12, b"\0\0\0\0")
        impl, table = LIBOBJ + 0x2E0000, LIBOBJ + 0x2F0000
        mu.mem_write(LIBOBJ + lo["impl"], struct.pack("<Q", impl if self.lib_cfg["impl"] else 0))
        mu.mem_write(impl + 0x20, struct.pack("<Q", table if self.lib_cfg["table"] else 0))
        self.table = table

        # Coprocessor 64-byte cache-line model
        self.cp = {}
        st_state = state if still is None else still
        cp0 = bytearray(state_cp_image(T, cp, self.cand, state, st_state))
        if not s16 and state == 0:
            struct.pack_into("<I", cp0, T["cp"]["A"] - B, 3)
            for t in T["cp"]["T"]:
                struct.pack_into("<4H", cp0, t - B, *BM.STOCK_T)
        for _nm, first, _nw, _g in T["lines"]:
            ln = BM.line_of(first)
            if ln not in self.cp:
                self.cp[ln] = bytearray(cp0[ln - B:ln - B + 64])
        self.base_cp = {k: bytes(v) for k, v in self.cp.items()}

        mu.hook_add(U.UC_HOOK_INTR, self.svc)
        self.stubs = {
            f["dlsym"]: self.h_dlsym,
            f["system_mode"]: self.h_sysmode,
            f["vdf_layout"]: self.h_layout,
            f["sony_get"]: self.h_sget,
            f["sony_commit"]: self.h_forbid,
            f["sony_set"]: self.h_forbid,
            FAKEFN + 0x10: self.h_alloc,
            FAKEFN + 0x20: self.h_free,
            FAKEFN + 0x30: self.h_xfer,
            LIBOBJ + lo["mktext"]: self.h_mktext,
        }
        mu.hook_add(U.UC_HOOK_CODE, self.dispatch)

    def r(self, k):
        return self.mu.reg_read(getattr(A, "UC_ARM64_REG_X%d" % k))

    def ret(self, v=None):
        if v is not None:
            self.mu.reg_write(A.UC_ARM64_REG_X0, v)
        self.mu.reg_write(A.UC_ARM64_REG_PC, self.mu.reg_read(A.UC_ARM64_REG_X30))

    def cstr(self, a):
        b = bytearray()
        while True:
            c = bytes(self.mu.mem_read(a, 1))
            if c == b"\0":
                return b.decode("ascii")
            b += c
            a += 1

    def dispatch(self, mu, a, _s, _u):
        fn = self.stubs.get(a)
        if fn:
            fn(mu, a)

    def h_dlsym(self, _mu, _a):
        name = self.cstr(self.r(1))
        self.calls.append(("dlsym", name))
        if self.fail.get("dlsym") == name:
            return self.ret(0)
        mp = {"_Z9dmm_allocjPj": FAKEFN + 0x10, "_Z8dmm_freej": FAKEFN + 0x20, "sen_dma_transfer": FAKEFN + 0x30}
        if name == "_ZN2ux6resmgr15ResourceManager15sys_getInstanceEv":
            return self.ret(LIBOBJ + self.T["libobj"]["inst"] if self.lib_cfg["dlsym"] else 0)
        self.ret(mp[name])

    def h_sysmode(self, _mu, _a):
        self.ret(SYSVAR)

    def h_layout(self, _mu, _a):
        self.calls.append(("layout",))
        self.ret()

    def h_sget(self, _mu, _a):
        self.calls.append(("sony_get", self.native))
        self.ret(self.native)

    def h_forbid(self, _mu, a):
        self.forbidden.append(a)
        self.ret()

    def h_alloc(self, mu, _a):
        self.calls.append(("alloc", self.r(0)))
        mu.mem_write(self.r(1), struct.pack("<I", 0x77))
        self.ret(0 if self.fail.get("alloc") else self.phys)

    def h_free(self, _mu, _a):
        self.calls.append(("free", self.r(0)))
        self.ret(0)

    def h_xfer(self, mu, _a):
        d, src, dst, n = self.r(0) & 0xFFFFFFFF, self.r(1), self.r(2), self.r(3) & 0xFFFFFFFF
        self.calls.append(("xfer", d, src, dst, n))
        if self.fail.get("xfer") == (d, src if d == 0 else dst):
            return self.ret(1)
        va = lambda phys: MAPVA + (phys & 0xFFF)
        if d == 0:
            assert dst == self.phys and n == 64 and src in self.cp, hex(src)
            mu.mem_write(va(dst), bytes(self.cp[src]))
        else:
            assert src == self.phys and n == 64 and dst in self.cp, hex(dst)
            if not self.fail.get("lost"):
                self.cp[dst][:] = bytes(mu.mem_read(va(src), 64))
        self.ret(0)

    def h_mktext(self, mu, _a):
        text = self.cstr(self.r(1))
        self.calls.append(("mktext", text, self.r(2)))
        k = sum(1 for c in self.calls if c[0] == "mktext")
        if self.lib_cfg["id"] == -1 or (self.lib_cfg["fail_at"] is not None and k == self.lib_cfg["fail_at"]):
            return self.ret(0xFFFFFFFF)
        if self.lib_cfg["id"] != FAKE_ID:
            return self.ret(self.lib_cfg["id"])
        mu.mem_write(self.r(2), struct.pack("<QQ", 0x64000010 + 0x20 * k, 0x64000000))
        self.next_id += 1
        self.ret(self.next_id - 1)

    def svc(self, mu, _intno, _u):
        n = self.r(8)
        X0 = A.UC_ARM64_REG_X0
        if n == 56:
            path = self.cstr(self.r(1))
            if path == "/proc/self/mem":
                if not self.lib_cfg["open"]:
                    return mu.reg_write(X0, (-13) & 0xFFFFFFFFFFFFFFFF)
                self.fds.add(10)
                return mu.reg_write(X0, 10)
            assert path == "/dev/mem" and self.r(2) == 0x101002
            self.fds.add(9)
            return mu.reg_write(X0, 9)
        if n == 222:
            self.maps.append(MAPVA)
            return mu.reg_write(X0, MAPVA)
        if n == 215:
            self.maps.remove(self.r(0))
            return mu.reg_write(X0, 0)
        if n == 57:
            self.fds.discard(self.r(0))
            return mu.reg_write(X0, 0)
        if n == 68:
            fd, buf, cnt, off = self.r(0), self.r(1), self.r(2), self.r(3)
            assert fd == 10
            if self.lib_cfg["short"]:
                return mu.reg_write(X0, 0)
            mu.mem_write(off, bytes(mu.mem_read(buf, cnt)))
            self.pw.append((off, cnt))
            return mu.reg_write(X0, cnt)
        raise AssertionError("unexpected syscall %d" % n)

    def call(self, off, *args):
        mu = self.mu
        for k, v in enumerate(args):
            mu.reg_write(getattr(A, "UC_ARM64_REG_X%d" % k), v)
        keep = {k: 0x1100 + k for k in range(19, 30)}
        for k, v in keep.items():
            mu.reg_write(getattr(A, "UC_ARM64_REG_X%d" % k), v)
        mu.reg_write(A.UC_ARM64_REG_SP, 0x70080000)
        mu.reg_write(A.UC_ARM64_REG_X30, STOP)
        mu.emu_start(BLOCK + off, STOP, count=500000)
        assert mu.reg_read(A.UC_ARM64_REG_PC) == STOP
        assert mu.reg_read(A.UC_ARM64_REG_SP) == 0x70080000
        assert all(self.r(k) == v for k, v in keep.items()), "callee-saved reg clobbered"
        return self.r(0) & 0xFFFFFFFF

    def desc(self, name):
        return next(d for d in self.T["lines"] if d[0] == name)

    def words(self, name):
        _, first, nw, _ = self.desc(name)
        ln, o = BM.line_of(first), first & 0x3F
        return struct.unpack_from("<%dI" % nw, self.cp[ln], o)

    def state_of(self, names):
        for k in range(N):
            if all(self.words(n) == tuple(self.cand[n][k]) for n in names):
                return k
        return None

    def picture(self):
        if self.T["shared_ratio"]:
            if self.words("SJ") == tuple(self.cand["SJ"][0]):
                return 0 if self.words("A") == (0,) else None
            return self.state_of(("A", "SK"))
        return self.state_of(("A", "B"))

    def still(self):
        names = ["SS", "SK", "SJ"]
        for d in self.T["lines"]:
            if d[0].startswith("SF") or d[0].startswith("ST"):
                names.append(d[0])
        return self.state_of(names)

    def rest_same(self):
        sites = {}
        for _nm, first, nw, _ in self.T["lines"]:
            sites.setdefault(BM.line_of(first), []).append((first & 0x3F, 4 * nw))
        for ln, b in self.cp.items():
            ref, got = bytearray(self.base_cp[ln]), bytearray(b)
            for o, n in sites.get(ln, []):
                ref[o:o + n] = got[o:o + n] = bytes(n)
            if ref != got:
                return False
        return True

    def data_words(self):
        return struct.unpack("<8I", self.mu.mem_read(DATA, 32))

    def n(self, kind):
        return sum(1 for c in self.calls if c[0] == kind)

    def writes(self):
        return [c[3] for c in self.calls if c[0] == "xfer" and c[1] == 1]

    def released(self):
        return not self.maps and not self.fds and self.n("alloc") == self.n("free")


def verify_block(model_fw, T, e, lib, cp):
    rows, aliases = BM.row_map(e, T)
    image, E, _rows_off = load_block_from_catalogue(model_fw)
    lab = [(rows[a], e.u32(rows[a] + T["row_text"]), e.u32(rows[a] + T["row_help"]), text, a)
           for _, a, text in BM.make_labels(T, rows)]
    cases = 0

    def chk(cond, msg):
        nonlocal cases
        cases += 1
        assert cond, f"{model_fw}: {msg}"

    # 1. get in movie & stills (all 9 states)
    for s in range(N):
        em = BlockEmu(T, e, lib, cp, image, rows, aliases, state=s, sysmode=3)
        chk(em.call(E["get"]) == s and not em.writes() and em.released() and not em.forbidden and not em.n("sony_get"), f"get movie {s}")
        es = BlockEmu(T, e, lib, cp, image, rows, aliases, state=s, sysmode=2)
        chk(es.call(E["get"]) == s and not es.writes() and es.released() and not es.forbidden and not es.n("sony_get"), f"get stills {s}")

    # 2. staged get + set bounds
    es = BlockEmu(T, e, lib, cp, image, rows, aliases, state=1, staged=7, sysmode=2)
    chk(es.call(E["get"]) == 6 and es.n("alloc") == 0, "staged get")
    es = BlockEmu(T, e, lib, cp, image, rows, aliases, state=0, sysmode=2)
    es.call(E["set"], 5)
    chk(es.data_words()[0] == 6, "set(5)")
    es.call(E["set"], N)
    chk(es.data_words()[0] == 6, "set(N) ignored")

    # 3. Full 9x9 transitions in both movie (3) and stills (2)
    for mode in (3, 2):
        for s in range(N):
            for t in range(N):
                em = BlockEmu(T, e, lib, cp, image, rows, aliases, state=s, staged=t + 1, sysmode=mode)
                r = em.call(E["commit"], aliases[t])
                chk(r == 1 and em.picture() == t and em.still() == t and em.n("layout") == (1 if s != t else 0)
                    and em.data_words()[0] == 0 and em.released() and em.rest_same()
                    and not em.forbidden and em.n("sony_get") == 1 and em.data_words()[6] == 0,
                    f"commit mode={mode} {s}->{t}")

    # 4. avail, cond, playback refused, unknown alias refused
    chk([BlockEmu(T, e, lib, cp, image, rows, aliases, sysmode=m).call(E["avail"]) for m in (3, 2, 4, 0, 6)] == [0, 0, 1, 1, 1], "avail")
    em = BlockEmu(T, e, lib, cp, image, rows, aliases, sysmode=3)
    chk(em.call(E["cond"]) == 1 and not em.calls, "cond")
    em = BlockEmu(T, e, lib, cp, image, rows, aliases, sysmode=4, native=1)
    chk(em.call(E["commit"], aliases[1]) == 0 and em.n("alloc") == 0 and not em.n("sony_get") and em.data_words()[6] == 4, "playback commit")
    em = BlockEmu(T, e, lib, cp, image, rows, aliases, sysmode=2, native=1)
    chk(em.call(E["commit"], 0) == 0 and em.n("alloc") == 0 and not em.n("sony_get"), "unknown alias")

    # 5. Native De-Squeeze diagnostic (read-only; never calls commit/set)
    for mode in (3, 2):
        em = BlockEmu(T, e, lib, cp, image, rows, aliases, state=0, sysmode=mode, native=1)
        chk(em.call(E["commit"], aliases[2]) == 1 and not em.forbidden and em.n("sony_get") == 1
            and em.data_words()[6:8] == (1, 1) and em.picture() == 2 and em.still() == 2, f"native on mode={mode}")
    em = BlockEmu(T, e, lib, cp, image, rows, aliases, state=0, sysmode=3, native=1, sony_code_ok=False)
    chk(em.call(E["commit"], aliases[3]) == 1 and not em.n("sony_get") and em.data_words()[6] == 2 and em.picture() == 3, "sony guard mismatch")

    # 6. Guard failure + DMA failure + lost write + dlsym failure
    em = BlockEmu(T, e, lib, cp, image, rows, aliases, state=0, sysmode=3)
    _, first, _nw, g = em.desc("A")
    ln = BM.line_of(first)
    struct.pack_into("<I", em.cp[ln], (first & 0x3F) + 4 * g[-1], BM.cp_u32(cp, first + 4 * g[-1]) ^ 0x10000)
    chk(em.call(E["commit"], aliases[1]) == 0 and em.picture() == 0, "line A guard mismatch")
    em = BlockEmu(T, e, lib, cp, image, rows, aliases, state=0, fail={"lost": 1})
    chk(em.call(E["commit"], aliases[1]) == 0 and em.released(), "lost write")
    for fname, fcfg in (("dlsym alloc", {"dlsym": "_Z9dmm_allocjPj"}), ("dlsym xfer", {"dlsym": "sen_dma_transfer"}), ("alloc", {"alloc": 1})):
        em = BlockEmu(T, e, lib, cp, image, rows, aliases, state=1, fail=fcfg)
        chk(em.call(E["commit"], aliases[2]) == 0 and em.picture() == 1 and not em.maps and not em.fds, fname)

    # 7. Labels: success, idempotency, row mismatch, libObj guard mismatch, short write
    em = BlockEmu(T, e, lib, cp, image, rows, aliases, state=1, sysmode=2)
    em.call(E["avail"])
    mk = [c[1] for c in em.calls if c[0] == "mktext"]
    chk(mk == [x[3] for x in lab] and em.data_words()[4] == 1 and len(em.pw) == 2 * len(lab) and not em.fds, "labels ok")
    em.call(E["get"])
    chk(sum(1 for c in em.calls if c[0] == "mktext") == len(lab), "labels once")
    for cfg, want_code in (({"guard": False}, 2), ({"impl": False}, 3), ({"table": False}, 3),
                           ({"id": 0x21C6E1B}, 3), ({"open": False}, 5), ({"short": True}, 5)):
        em = BlockEmu(T, e, lib, cp, image, rows, aliases, state=1, lib_cfg=cfg)
        rv = em.call(E["avail"])
        chk(rv == 0 and em.data_words()[4] == want_code and not em.fds, f"label error {want_code}")
    return cases


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--firmware-root", default=os.environ.get("AL_FIRMWARE_ROOT"), required=False)
    ap.add_argument("--body", action="append", help="MODEL/FW to verify (default: all bodies in BM.BODIES)")
    a = ap.parse_args()
    if not a.firmware_root:
        ap.error("pass --firmware-root DIR or set AL_FIRMWARE_ROOT")
    targets = a.body or list(BM.BODIES)
    for m in targets:
        T = BM.BODIES[m]
        e, lib, cp = BM.load_body_files(a.firmware_root, T)
        verify_cpapp(m, T, cp)
        n_cases = verify_block(m, T, e, lib, cp)
        print(f"PASS  {m}: Thumb-2 cpapp-b.bin (9 states x 6 panels) + ARM64 menu block ({n_cases} cases) [OFFLINE-EMULATED ONLY]")


if __name__ == "__main__":
    main()
