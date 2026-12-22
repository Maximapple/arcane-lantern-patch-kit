/* Native 3D-LUT and built-in VFX MLUT reference source.
 *
 * Copyright (C) 2026 Maximapple.
 * Based on Arcane Lantern's work (https://github.com/ArcaneLantern).
 * Licence: GPL-3.0-only.
 *
 * Targets (strictly RAM-only; zero /cert/lut, zero flash writes):
 *   1. ILCE-7SM3 5.01 (mlut_s3_v1, space "cp", core API 4):
 *      Guards GetVfxMlutLookname (0x438c6c, 0x438c7c, 32 B) and writes
 *      the built-in lookname override byte at 0x145f3bd inside the
 *      32-bit word 0x145f3bc with strict 00000000 sibling-byte guard:
 *        s709=0x19, vintage709=0x10, aces=0x16, tando=0x1a.
 *   2. ILCE-7M4 6.02 (lut3d_a7iv_v1 + lut3d_a7iv_cp_v1, core API 4):
 *      AP appFw.so: 215 RX writes, 9 RW writes, 11 relative ptrs.
 *      CP cpapp-b.bin: 5244 B vfx_mlut payload at 0x1044200, disable
 *      byte 0x143c9f5 (ff -> 00), 9 runtime hooks (boot hook 0x150a66
 *      is intentionally isolated/excluded).
 *
 * Status: OFFLINE-EMULATED ONLY — not yet tested on physical hardware.
 */
.syntax unified
.thumb
