/* Clean 3:2 HDMI and Cinema OSD (hdmi32 + hdmi32_pro reference source).
 *
 * Copyright (C) 2026 Maximapple.
 * Based on Arcane Lantern's work (https://github.com/ArcaneLantern).
 * Licence: GPL-3.0-only.
 *
 * Two disjoint modules in cpapp-b.bin (space "cp", core API 4, XN=0):
 *   1. hdmi32:
 *      Two-phase ordered picture_ratio writes (eliminating torn intermediate
 *      branch states) plus HDMI anamorphic de-squeeze ratio and 4:3 centre
 *      crop adjustments where applicable for each body.
 *   2. hdmi32_pro (optional via the "osd" switch, default on):
 *      Places a small Thumb-2 cave strictly below .rodata (XN=0) and hooks
 *      the OSD / panel-query call sites with bl instructions so Cinema OSD
 *      and aspect framing stay aligned on 3:2 HDMI output.
 *
 * Status: OFFLINE-EMULATED ONLY — not yet tested on physical hardware.
 * Target-specific cave/hook addresses and exact bytes live in targets/*.json.
 */
.syntax unified
.thumb
