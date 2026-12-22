/* De-Squeeze AF & Tracking Frame Box Fix (in-place XN=0 reference source).
 *
 * Copyright (C) 2026 Maximapple.
 * Based on Arcane Lantern's work (https://github.com/ArcaneLantern).
 * Licence: GPL-3.0-only.
 *
 * Replaces the bounds check bodies of cpActAfWindow and cpActTrackingFrame
 * in cpapp-b.bin in place (0 tail bytes, 0 cave bytes on in-place bodies):
 *   1. Gate:   branch both AF and TRK gates to their stock return-true exits.
 *   2. Body:   write d_hook_af + d_check_common_m1 into cpActAfWindow body,
 *              and d_hook_trk + check_hdmi + check_2b into cpActTrackingFrame body.
 *   3. Commit: branch both gates to d_hook_af / d_hook_trk.
 *
 * Status: OFFLINE-EMULATED ONLY — not yet tested on physical hardware.
 * Target-specific addresses (tbl_af_rects, tbl_trk_rects, tbl_dsq_map, exits)
 * are filled per firmware; see targets/*.json and README.md.
 */
.syntax unified
.thumb
.fpu vfpv3-d16

/* cpActAfWindow body: */
/* d_hook_af: sets r6=panel, r2=tbl_af_rects, calls d_check_common_m1, exits. */
/* d_check_common_m1: computes scaled (x, y, w, h) in pixels (640x480 base), */
/*   routes panel==2 (HDMI) to check_hdmi, LCD/EVF to table delta +-5 px     */
/*   (with fallback to check_2b for 3:2/2B window geometry).                */

/* cpActTrackingFrame body: */
/* d_hook_trk: sets r6=panel, r1=dsq_idx, r2=tbl_trk_rects, calls           */
/*   d_check_common_m1, stores result in r5, exits.                         */
/* check_hdmi: 0 <= x,y (tol -5), w>=160, h>=160, x+w<=645, y+h<=485.       */
/* check_2b:   accepts valid 2B de-squeeze window bounds.                   */
