/* SPDX-License-Identifier: GPL-3.0-only
 * Copyright (C) 2026 Maximapple
 *
 * Inline AArch64 instruction patch for libmpr.so
 * RateCheck::GetMediaTransferRateInh (inhibit bitmask stores).
 *
 * At each speed-class check failure branch in GetMediaTransferRateInh:
 *   mov w0, #<inh_bit>    // 0x800, 0x1000 (Site 1) or 0x2000, 0x4000, 0x8000 (Site 2)
 *   str w0, [x19]         // old = 600200b9
 *
 * Replacing `str w0, [x19]` with `nop` leaves *out_inh (zeroed in the prologue
 * by `str wzr, [x3]`) equal to 0 for valid modes while keeping the invalid-mode
 * fallback (`mov w0, #0x400; str w0, [x19]`) intact.
 */
.text
.align 2
old_store_inh:
    str w0, [x19]          /* little-endian bytes: 60 02 00 b9 */
new_nop_inh:
    nop                    /* little-endian bytes: 1f 20 03 d5 */
