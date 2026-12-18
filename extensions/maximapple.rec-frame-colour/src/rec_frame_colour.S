/* SPDX-License-Identifier: GPL-3.0-only
 * Copyright (C) 2026 Maximapple
 *
 * Inline AArch64 immediate patch for appFw.so view_rec_frame::draw.
 *
 * Stock instructions initialize temporary stella::CColor channels:
 *   mov w1, #0x00   // 01008052 : Blue  = 0x00
 *   mov w1, #0x11   // 21028052 : Green = 0x11
 *   mov w1, #0xba   // 41178052 : Red   = 0xba  (#BA1100 crimson red)
 *
 * Each MOVZ W1, #imm8 encodes as little-endian u32(0x52800001 | (imm8 << 5)),
 * while Alpha (0x88 / 0xbb) and all four border rectangle calls remain unchanged.
 */
.text
.align 2
stock_b: mov w1, #0x00     /* 01 00 80 52 */
stock_g: mov w1, #0x11     /* 21 02 80 52 */
stock_r: mov w1, #0xba     /* 41 17 80 52 */
amber_b: mov w1, #0x00     /* 01 00 80 52 */
amber_g: mov w1, #0x99     /* 21 13 80 52 */
amber_r: mov w1, #0xff     /* e1 1f 80 52 */
