/* HFR 50p/60p/120p 16:9 Auto-Fallback reference source (hfr_fallback_*_v3).
 *
 * Copyright (C) 2026 Maximapple.
 * Based on Arcane Lantern's work (https://github.com/ArcaneLantern).
 * Licence: GPL-3.0-only.
 *
 * Two modules per target (ZV-E1 2.02, ILCE-7SM3 5.01, ILME-FX3 7.02, ILME-FX3A 2.02):
 *   1. hfr_cp_<cam> (cpapp-b.bin, space "cp", core API 4, XN=0):
 *      Places Thumb-2 trampolines in a verified .text-tail zero cave, then
 *      commits 4 atomic 4-byte-aligned branch hooks (CP-size3, CP-lcdfill,
 *      CP-25p30p-mode, CP-50p60p-mode).
 *   2. hfr_mpr_<cam> (libmpr.so, space "app", core API 4):
 *      Places AArch64 trampolines in post-relocation .rela.dyn, then commits
 *      7 atomic 4-byte hooks (L2-lvl-avc, MPR-sq-norm, MPR-comb-1/2,
 *      MPR-clip-info, MPR-l2-mp4, MPR-nrt-xml) for automatic 3:2/16:9
 *      fallback and NRT XML metadata consistency.
 *
 * Status: OFFLINE-EMULATED ONLY — not yet tested on physical hardware.
 */
.syntax unified
.thumb
