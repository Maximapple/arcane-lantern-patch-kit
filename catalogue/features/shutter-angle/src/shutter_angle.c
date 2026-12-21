/* SPDX-License-Identifier: GPL-3.0-only
 * Copyright (C) 2026 Maximapple
 *
 * Freestanding position-independent AArch64 Shutter Angle block for the
 * Arcane Lantern loader's code and data slots (docs/extensions/FORMAT.md §3.5).
 *
 * Zero .rela.dyn caves, zero hardcoded .bss addresses, zero inline .text writes.
 * Entered solely through 8-byte `ptr` hooks in appFw.so .data.rel.ro tables:
 *   - FILE_FORMAT Property::set  (hook 0 at +0x20, exact §3.5 layout)
 *   - MOVIE_FPS   Property::set
 *   - SQ_FPS      Property::set
 *   - SHUT_DEC0   shutter dial/button step handler (wrap=0)
 *   - SHUT_DEC1   shutter dial/button step handler (wrap=1)
 *   - VIEW_MP_UPDATE Monitor Preview widget update (optional per body)
 *
 * Sub-hooks from the earlier inline-.text prototype that have NO direct vtable
 * or function-pointer entry in appFw.so (KEY_REMAP_BL C1 toggle, OSD_FORMAT,
 * OSD_LV1/2/3 inline branches, FOOTER_TOUCH_SHUTTER inline branch, and A7 IV
 * bulk sync tail branch) are intentionally omitted rather than patching .text.
 *
 * STATUS: OFFLINE-EMULATED ONLY — not yet tested on physical hardware.
 */
typedef unsigned long u64;
typedef unsigned int u32;
typedef unsigned short u16;
typedef unsigned char u8;
typedef int i32;

#include "body_cfg.h"

#define SA_MAGIC            0x53414C31u /* "SAL1" */
#define SA_DEFAULT_IDX      6u          /* 180 deg */
#define SA_N_ANGLES         19u
#define OSD_RAW_STR_PAT     0x0200A0C2u /* "${v1}" raw string pattern */
#define OSD_HALIGN_CENTER   0x02066026u

/* Exact docs/extensions/FORMAT.md §3.5 header at offset +0x00 of sa-code:
 *   +0x00: b entry (written by builder: b +0x20)
 *   +0x04: magic ("SAL1")
 *   +0x08: appFw.so load base (filled by loader ptr op)
 *   +0x10: sa-data state block (filled by loader ptr op)
 *   +0x18: original FILE_FORMAT Property::set (filled by loader ptr op)
 *   +0x20: hk_ff_sync_entry (hook 0 targets {alloc:"sa-code", off:"0x20"})
 */
struct sa_hdr {
    u32 b_entry;
    u32 magic;
    u64 appfw_base;
    u64 state;
    u64 orig_ff_sync;
};

struct sa_links {
    u64 orig_mfps_sync;
    u64 orig_sqfps_sync;
    u64 orig_shut_dec0;
    u64 orig_shut_dec1;
    u64 orig_view_mp;
};

struct sa_state {
    u32 magic;
    u32 enabled;
    u32 angle_idx;
    u32 tgt_numer;
    u32 tgt_denom;
    u32 act_numer;
    u32 act_denom;
    u32 last_fps_x100;
    u32 mode_ok;
    u32 guard;
    u32 apply_cnt;
    u32 step_cnt;
    u32 sync_cnt;
    u32 osd_cnt;
};

/* Match AArch64 AAPCS64 indirect-return buffer layout for build_valid_list. */
struct bvl_out {
    u64 unk0;
    u64 count;
    u8 pad[0x148];
    u64 entries[96];
};

__attribute__((section(".text.0hdr"), used, visibility("hidden")))
const volatile struct sa_hdr H = { 0x14000008u, SA_MAGIC, 0, 0, 0 };

__attribute__((section(".text.1links"), used, visibility("hidden")))
const volatile struct sa_links L = { 0, 0, 0, 0, 0 };

#define FN(type, off) ((type)(H.appfw_base + (off)))

static const u32 ANGLES_MDEG[SA_N_ANGLES] = {
    360000u, 300000u, 270000u, 240000u, 216000u, 210000u, 180000u, 172800u,
    150000u, 144000u, 120000u, 90000u,  86400u,  72000u,  45000u,  30000u,
    22500u,  11250u,  5600u,
};

/* Fixed 2D table (no pointer array) so zero relocations are emitted. */
static const char ANGLES_OSD[SA_N_ANGLES][12] = {
    "360\xc2\xb0",   "300\xc2\xb0",   "270\xc2\xb0",   "240\xc2\xb0",
    "216\xc2\xb0",   "210\xc2\xb0",   "180\xc2\xb0",   "172.8\xc2\xb0",
    "150\xc2\xb0",   "144\xc2\xb0",   "120\xc2\xb0",   "90\xc2\xb0",
    "86.4\xc2\xb0",  "72\xc2\xb0",    "45\xc2\xb0",    "30\xc2\xb0",
    "22.5\xc2\xb0",  "11.25\xc2\xb0", "5.6\xc2\xb0",
};

#ifndef SA_FLEX_TV_MANUAL_VAL
#define SA_FLEX_TV_MANUAL_VAL 1u
#endif
#ifndef SA_FF_ATTR_VAL
#define SA_FF_ATTR_VAL 0xCu
#endif
#ifndef SA_MFPS_INVALID_VAL
#define SA_MFPS_INVALID_VAL 8u
#endif

#if SA_FPS_KIND == 1 || SA_MFPS_INVALID_VAL == 7u /* a7iv / a7r5: 7=invalid (or unused), 8=2400 */
static const u16 MOVIE_FPS_X100[9] = { 5994, 5000, 2997, 2500, 2398, 11988, 10000, 2398, 2400 };
#else /* modern */
static const u16 MOVIE_FPS_X100[8] = { 5994, 5000, 2997, 2500, 2398, 11988, 10000, 2400 };
#endif

static const u8 SQ_FPS_LIST[16] = { 240, 200, 120, 100, 60, 50, 30, 25, 15, 12, 8, 6, 4, 3, 2, 1 };

typedef u32 *(*u32p_fn)(void);
typedef u32 (*is_sq_fn)(u32);
typedef void (*lock_fn)(void *);
typedef void (*notify_fn)(u32);
typedef u32 (*set_shut_fn)(void *, i32, u32);
typedef struct bvl_out (*bvl_fn)(const void *, u32, u32, u32, u32);
typedef void (*prop_set_fn)(void *);
typedef u32 (*ev_fn)(void *, const void *);
typedef void (*vmp_fn)(void *);
typedef void (*clear_fn)(void *);
typedef void *(*slot_fn)(void *, u32);
typedef void (*set_str_fn)(void *, const char *);
typedef void (*wmode_fn)(void *, u32);

static volatile struct sa_state *sa_get_state(void)
{
    volatile struct sa_state *st = (volatile struct sa_state *)H.state;
    if (st->magic != SA_MAGIC) {
        st->magic = SA_MAGIC;
        st->enabled = 1u;
        st->angle_idx = SA_DEFAULT_IDX;
        st->guard = 0u;
        st->osd_cnt = 0u;
    }
    return st;
}

static u32 sa_is_movie_manual_tv(volatile struct sa_state *st)
{
    u32 ok = 0u;
#if SA_MODE_KIND == 1 /* a7iv: exposure_mode_t 8=Movie S, 9=Movie M, 13=S&Q S, 14=S&Q M, 15/16=Flex */
    u32 em = *FN(u32p_fn, OFF_GET_EXP_MODE)();
    u32 ftv = *FN(u32p_fn, OFF_GET_FLEX_TV_MANUAL)();
    if (em == 8u || em == 9u || em == 13u || em == 14u)
        ok = 1u;
    else if ((em == 15u || em == 16u) && ftv == 1u)
        ok = 1u;
#else /* modern: sysmode 15/16=Movie S/M, 20/21=S&Q S/M, 27/28=Flex */
    u32 sm = *FN(u32p_fn, OFF_GET_SYSMODE)();
    u32 ftv = *FN(u32p_fn, OFF_GET_FLEX_TV_MANUAL)();
    if (sm == 15u || sm == 16u || sm == 20u || sm == 21u)
        ok = 1u;
    else if ((sm == 27u || sm == 28u) && ftv == SA_FLEX_TV_MANUAL_VAL)
        ok = 1u;
#endif
    st->mode_ok = ok;
    return ok;
}

static u32 sa_get_fps_x100(void)
{
    u64 lk[2] = { 0, 0 };
    lock_fn lock_acq = FN(lock_fn, OFF_LOCK_ACQUIRE);
    lock_fn lock_rel = FN(lock_fn, OFF_LOCK_RELEASE);
    u32 mode_val, ff;

    lock_acq(lk);
#if SA_FPS_KIND == 1 /* a7iv */
    mode_val = *FN(u32p_fn, OFF_GET_EXP_MODE)();
    ff = *FN(u32p_fn, OFF_GET_FILE_FORMAT)();
#else /* modern */
    mode_val = *FN(u32p_fn, OFF_GET_SYSMODE)();
    ff = *FN(u32p_fn, OFF_GET_FILE_FORMAT)();
    if (ff == SA_FF_ATTR_VAL)
        ff = *FN(u32p_fn, OFF_GET_FILE_FORMAT_ATTR)();
#endif
    lock_rel(lk);

    if (FN(is_sq_fn, OFF_SYSMODE_IS_SQ)(mode_val) & 0xFFu) {
        u32 idx;
        lock_acq(lk);
        {
            u32 *p = FN(u32p_fn, OFF_GET_SQ_FPS)();
            idx = p[0];
#if SA_FPS_KIND != 1
            if (idx == 16u)
                idx = p[2];
#endif
        }
        lock_rel(lk);
        if (idx > 15u)
            return 2398u;
        return (u32)SQ_FPS_LIST[idx] * 100u;
    }

#if SA_FPS_KIND == 1 /* a7iv */
    {
        u32 slot, ridx;
        if (ff == 11u)
            return 2398u;
        else if (ff == 12u)
            slot = 6u;
        else if (ff >= 5u && ff <= 10u)
            slot = ff - 5u;
        else
            return 2398u;
        lock_acq(lk);
        {
            u8 *base = (u8 *)FN(u32p_fn, OFF_GET_MOVIE_FPS_BASE)();
            ridx = *(u32 *)(base + slot * 0x28u + 0x2Cu);
        }
        lock_rel(lk);
        if (ridx > 8u)
            return 2398u;
        return MOVIE_FPS_X100[ridx];
    }
#else /* modern */
    {
        u32 slot, ridx;
#if SA_FF_ATTR_VAL == 0xBu
        if (ff == 12u)
            slot = 6u;
        else if (ff >= 5u && ff <= 10u)
            slot = ff - 5u;
        else
            return 2398u;
#else
        if (ff < 5u || ff > 11u)
            return 2398u;
        slot = ff - 5u;
#endif
        lock_acq(lk);
        {
            u8 *base = (u8 *)FN(u32p_fn, OFF_GET_MOVIE_FPS_BASE)();
            u32 *p = (u32 *)(base + slot * 0x28u);
            ridx = p[0];
            if (ridx == SA_MFPS_INVALID_VAL)
                ridx = p[2];
        }
        lock_rel(lk);
#if SA_MFPS_INVALID_VAL == 7u
        if (ridx > 8u)
            return 2398u;
#else
        if (ridx > 7u)
            return 2398u;
#endif
        return MOVIE_FPS_X100[ridx];
    }
#endif
}

static void sa_apply_shutter(volatile struct sa_state *st)
{
    u64 lk[2] = { 0, 0 };
    u64 clk[2] = { 0, 0 };
    u8 cur_copy[32];
    struct bvl_out out;
    u32 fps, idx, mdeg, exp_mode, limit_mode;
    u32 cur_n, cur_d;
    u64 num, den, cur_norm, cur_hi, cur_lo;
    u64 best_err = 0x7FFFFFFFFFFFFFFFULL;
    u64 cur_err = 0x7FFFFFFFFFFFFFFFULL;
    i32 cur_idx = -1, near_idx = -1;
    u32 best_idx = 0;

    if (st->guard || !st->enabled)
        return;
    if (!sa_is_movie_manual_tv(st))
        return;

    st->guard = 1u;

    fps = sa_get_fps_x100();
    st->last_fps_x100 = fps;

    idx = st->angle_idx;
    if (idx >= SA_N_ANGLES) {
        idx = SA_DEFAULT_IDX;
        st->angle_idx = idx;
    }
    mdeg = ANGLES_MDEG[idx];
    num = (u64)fps * 3600ULL;
    den = (u64)mdeg;
    st->tgt_numer = 1u;
    st->tgt_denom = (u32)((num + (den >> 1)) / den);

    FN(lock_fn, OFF_LOCK_ACQUIRE)(lk);
    {
        const u8 *src = (const u8 *)FN(u32p_fn, OFF_GET_CUR_SHUTTER)();
        for (u32 i = 0; i < 32u; i++)
            cur_copy[i] = src[i];
        cur_n = *(const u32 *)(cur_copy + 0);
        cur_d = *(const u32 *)(cur_copy + 4);
        exp_mode = *FN(u32p_fn, OFF_GET_EXP_MODE)();
        limit_mode = *FN(u32p_fn, OFF_GET_LIMIT_MODE)();
    }
    FN(lock_fn, OFF_LOCK_RELEASE)(lk);

    cur_norm = 0ULL;
    if (cur_n != 0xFFFFu && cur_d != 0u) {
        if ((cur_n * 3u) <= cur_d)
            cur_norm = ((u64)cur_n << 32) | (u64)cur_d;
        else
            cur_norm = (((u64)cur_n * 10ULL) / (u64)cur_d) << 32 | 10ULL;
    }

    out = FN(bvl_fn, OFF_BUILD_VALID_LIST)(cur_copy, exp_mode, limit_mode, 0u, 0u);
    if (out.count == 0ULL)
        goto done;
    if (out.count > 96ULL)
        out.count = 96ULL;

    cur_hi = cur_norm >> 32;
    cur_lo = cur_norm & 0xFFFFFFFFULL;

    for (u64 i = 0; i < out.count; i++) {
        u64 entry = out.entries[i];
        u64 en = entry >> 32;
        u64 ed = entry & 0xFFFFFFFFULL;
        u64 a, b, hi, lo, err;

        if (entry == cur_norm)
            cur_idx = (i32)i;

        a = en * num;
        b = ed * den;
        if (!a || !b)
            continue;
        hi = a >= b ? a : b;
        lo = a >= b ? b : a;
        err = (hi * 10000ULL) / lo;
        if (err < best_err) {
            best_err = err;
            best_idx = (u32)i;
            st->act_numer = (u32)en;
            st->act_denom = (u32)ed;
        }

        a = en * cur_lo;
        b = ed * cur_hi;
        if (!a || !b)
            continue;
        hi = a >= b ? a : b;
        lo = a >= b ? b : a;
        err = (hi * 10000ULL) / lo;
        if (err < cur_err) {
            cur_err = err;
            near_idx = (i32)i;
        }
    }

    if (cur_idx < 0)
        cur_idx = near_idx;
    if (cur_idx >= 0) {
        i32 step = (i32)best_idx - cur_idx;
        if (step != 0) {
            FN(lock_fn, OFF_CTRL_LOCK)(clk);
            FN(set_shut_fn, OFF_SET_SHUT_SEQ)(clk, step, 0u);
            FN(lock_fn, OFF_CTRL_UNLOCK)(clk);
            st->apply_cnt++;
        }
    }

done:
    FN(notify_fn, OFF_MODEL_NOTIFY)(SA_KEY_CUR_SHUTTER);
    st->guard = 0u;
}

static void sa_step_angle(volatile struct sa_state *st, i32 delta)
{
    i32 idx = (i32)st->angle_idx;
    if (idx < 0 || idx >= (i32)SA_N_ANGLES)
        idx = (i32)SA_DEFAULT_IDX;
    if (delta > 0) {
        if (delta > (i32)(SA_N_ANGLES - 1u))
            delta = (i32)(SA_N_ANGLES - 1u);
        idx += delta;
        if (idx >= (i32)SA_N_ANGLES)
            idx = (i32)(SA_N_ANGLES - 1u);
    } else if (delta < 0) {
        i32 mag = -delta;
        if (mag > (i32)(SA_N_ANGLES - 1u))
            mag = (i32)(SA_N_ANGLES - 1u);
        idx = idx > mag ? idx - mag : 0;
    }
    st->angle_idx = (u32)idx;
    st->step_cnt++;
    sa_apply_shutter(st);
}

static void sa_on_sync(void)
{
    volatile struct sa_state *st = sa_get_state();
    st->sync_cnt++;
    if (st->enabled)
        sa_apply_shutter(st);
}

/* Hook 0 entry: exact offset +0x20 per docs/extensions/FORMAT.md §3.5. */
__attribute__((section(".text.0entry"), used, visibility("hidden")))
void hk_ff_sync_entry(void *arg)
{
    ((prop_set_fn)H.orig_ff_sync)(arg);
    sa_on_sync();
}

__attribute__((visibility("hidden")))
void hk_mfps_sync(void *arg)
{
    ((prop_set_fn)L.orig_mfps_sync)(arg);
    sa_on_sync();
}

__attribute__((visibility("hidden")))
void hk_sqfps_sync(void *arg)
{
    ((prop_set_fn)L.orig_sqfps_sync)(arg);
    sa_on_sync();
}

__attribute__((visibility("hidden")))
u32 hk_shut_dec0(void *self, const void *ev)
{
    volatile struct sa_state *st = sa_get_state();
    if (!st->enabled || st->guard || !sa_is_movie_manual_tv(st))
        return ((ev_fn)L.orig_shut_dec0)(self, ev);
    {
        i32 d = *(const i32 *)((const u8 *)ev + 0x10);
        if (d != 0)
            sa_step_angle(st, d > 0 ? 1 : -1);
    }
    return 1u;
}

__attribute__((visibility("hidden")))
u32 hk_shut_dec1(void *self, const void *ev)
{
    volatile struct sa_state *st = sa_get_state();
    if (!st->enabled || st->guard || !sa_is_movie_manual_tv(st))
        return ((ev_fn)L.orig_shut_dec1)(self, ev);
    {
        i32 d = *(const i32 *)((const u8 *)ev + 0x10);
        if (d != 0)
            sa_step_angle(st, d > 0 ? 1 : -1);
    }
    return 1u;
}

__attribute__((visibility("hidden")))
void hk_view_mp(void *self)
{
    ((vmp_fn)L.orig_view_mp)(self);
    {
        volatile struct sa_state *st = sa_get_state();
        if (!st->enabled || !sa_is_movie_manual_tv(st))
            return;
        {
            u32 idx = st->angle_idx;
            u8 *wid = (u8 *)self;
            u8 *desc = wid + OFF_VMP_DESC;
            u8 *child = wid + OFF_VMP_CHILD;
            void *slot;
            if (idx >= SA_N_ANGLES)
                idx = SA_DEFAULT_IDX;
            *(u32 *)(desc + 0x30) = OSD_RAW_STR_PAT;
            *(u32 *)(desc + 0x4C) = OSD_HALIGN_CENTER;
            if (*(u32 *)(wid + 0x294) < 480u)
                *(u32 *)(desc + 0x20) = 94u;
            FN(clear_fn, OFF_TOKEN_LIST_CLEAR)(desc + 0x58);
            slot = FN(slot_fn, OFF_OSD_TOKEN_SLOT)(desc + 0x58, 0u);
            FN(set_str_fn, OFF_OSD_TOKEN_SET_STR)(slot, ANGLES_OSD[idx]);
            FN(wmode_fn, OFF_WIDGET_SET_MODE)(child, 3u);
            FN(clear_fn, OFF_VMP_REFRESH)(child);
            st->osd_cnt++;
        }
    }
}
