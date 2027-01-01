/* SPDX-License-Identifier: GPL-3.0-only
 * Copyright (C) 2026 Arcane Lantern <https://github.com/ArcaneLantern>
 *
 * hotpixel_a1.S: compact BIN2 + STUB copying routine for ILCE-1 4.00.
 *
 * Identical contract and pixel math to hotpixel.S + hotpixel.c (BIN2 + STUB),
 * hand-assembled in Thumb-2 so ddxcopy_a1 (<= 364 B at 0xb11d90), focus32_a1
 * (56 B at 0xb11f0c), and ddxbase_a1 (156 B at 0xb11f54) all fit with 16-byte
 * zero guards inside the sole 641-byte code cave at 0xb11d7f..0xb12000.
 * Uses 80 bytes of stack (9 saved regs + 0x2c locals), no locks, no calls.
 */
    .syntax unified
    .thumb
    .text
    .global entry
    .thumb_func
entry:
    ldr     r2, [r0, #4]                /* STUB: original instructions at 0x7d63f0..0x7d63fa */
    ldr     r3, [r0, #0xc]
    mov     r0, r10
    stm.w   sp, {r5, r8, r9, r11}
    bl      1f
    b.w     sony_back
1:  ldr.w   r12, [sp, #DESC * 4]
    sub.w   r12, r12, #FRAME
    cmp     sp, r12
    bne     2f
    cbz     r3, 2f
    mov     r3, sp
    b.n     .Lhotpixel
2:  b.w     sony_copy

    .global hotpixel
    .thumb_func
hotpixel:
.Lhotpixel:
    push    {r4, r5, r6, r7, r8, r9, r10, r11, lr}
    sub     sp, #0x2c                   /* q[0..4], start, off, two_four, unused, top, rows */

    ldr     r0, [r0, #4]                /* select PLACES[unit[1] == 0xf3510000 ? 1 : 0xf3c10000 ? 2 : 0] */
    movs    r5, #0
    movt    r5, #0xf351
    movw    r4, #:lower16:place_table
    movt    r4, #:upper16:place_table
    cmp     r0, r5
    it      eq
    addeq   r4, #12
    add.w   r5, r5, #0x700000
    cmp     r0, r5
    it      eq
    addeq   r4, #24
    ldm     r4, {r8, r9, r10}           /* r8=p->at, r9=p->room, r10=p->name */
    ldr     r0, [r3, #12]               /* used = f[3] */
    add     r9, r8, r9                  /* r9 = end = p->at + p->room */
    add     r8, r8, r0                  /* r8 = at = start = p->at + used */
    add     r10, r10, r0
    str     r10, [r1]                   /* *where = p->name + used */
    str     r8, [sp, #0x14]             /* save start */
    movs    r4, #0                      /* r4 = held = 0 */

    ldr     r6, [r3, #0]                /* f[0] = (wide << 16) | rows */
    lsrs    r5, r6, #16                 /* r5 = wide */
    uxth    r6, r6                      /* r6 = rows */
    str     r6, [sp, #0x28]
    ldr     r6, [r3, #4]                /* top */
    str     r6, [sp, #0x24]
    ldr     r7, [r3, #8]                /* r7 = left */
    ldr     r6, [r3, #CACHE * 4]       /* f[CACHE] */
    ldr     r6, [r6, #20]               /* f[CACHE][5] */
    ubfx    r10, r6, #1, #1             /* r10 = (past & 3) / 2 */

.Louter:
    ldr     r0, [r2]                    /* *src */
    lsrs    r3, r0, #18                 /* four = ROW(*src) >> 2 */
    ldrd    r0, r1, [sp, #0x24]         /* r0=top, r1=rows */
    adds    r0, r0, r1                  /* top + rows */
    cmp     r0, r3, lsl #1              /* if (2 * four >= top + rows) break */
    bls     .Ldone
    str     r2, [sp, #0]                /* q[0] = src */
    lsls    r3, r3, #2                  /* 4 * four */
    movs    r1, #1                      /* i = 1 */
.Lscan_i:
    adds    r6, r3, r1                  /* 4 * four + i */
.Lscan_w:
    ldr     r0, [r2]
    lsrs    r0, r0, #16                 /* ROW(*src) */
    cmp     r0, r6
    bhs     .Lscan_d
    adds    r2, #4
    b       .Lscan_w
.Lscan_d:
    str     r2, [sp, r1, lsl #2]        /* q[i] = src */
    adds    r1, #1
    cmp     r1, #5
    bne     .Lscan_i

    lsrs    r3, r3, #1                  /* two_four = 2 * four */
    str     r3, [sp, #0x1c]
    movs    r1, #0                      /* off = i * 4 (0, 4) */
.Lpair:
    str     r1, [sp, #0x18]
    ldr     r3, [sp, #0x1c]
    add     r0, r3, r1, lsr #2          /* row = 2 * four + i */
    ldrd    r2, r3, [sp, #0x24]         /* r2=top, r3=rows */
    subs    r2, r0, r2                  /* row - top */
    cmp     r2, r3                      /* if ((u32)(row - top) >= rows) continue */
    bhs     .Lnext_pair
    lsls.w  r11, r0, #16                /* r11 = row << 16 */
    add     r2, sp, r1
    ldm     r2, {r0, r1, r2, r3}        /* r0=a (q[i]), r1=q[i+1], r2=b (q[i+2]), r3=q[i+3] */
.Lmerge:
    cmp     r0, r1                      /* a < q[i+1]? */
    blo     .Lhave_a
    cmp     r2, r3                      /* b < q[i+3]? */
    bhs     .Lnext_pair
    b       .Lpick_b
.Lhave_a:
    cmp     r2, r3                      /* b < q[i+3]? */
    bhs     .Lpick_a
    ldrh    r6, [r0]
    ldr     lr, [r2]
    lsrs    r6, r6, #4                  /* COL(*a) */
    ubfx    lr, lr, #4, #12             /* COL(*b) */
    cmp     r6, lr
    bhi     .Lpick_b
.Lpick_a:
    ldm     r0!, {r6}
    b       .Lgot_e
.Lpick_b:
    ldm     r2!, {r6}
.Lgot_e:
    ubfx    lr, r6, #4, #12             /* COL(e) */
    sub     lr, lr, r10                 /* half = COL(e) - past / 2 (wraps to 0xffffffff if < 0) */
    lsrs    lr, lr, #1                  /* lr = half >> 1, C = half & 1 */
    orr     r6, r6, r6, lsr #2          /* preserves C */
    and     r6, r6, #3                  /* preserves C */
    it      cs
    lslcs   r6, #2                      /* pixels = ((e | e >> 2) & 3) << ((half & 1) * 2) */
    sub     r12, lr, r7                 /* (half >> 1) - left */
    cmp     r12, r5                     /* >= wide? */
    bhs     .Lmerge
    orr     r6, r6, lr, lsl #4
    orr     r6, r6, r11                 /* entry = (row << 16) | ((half >> 1) << 4) | pixels */
    cbz     r4, .Lset_held
    eor     lr, r4, r6
    lsrs    lr, lr, #4                  /* same (row, col)? */
    bne     .Lflush_set
    orrs    r4, r6                      /* held |= pixels */
    b       .Lmerge
.Lflush_set:
    cmp     r8, r9
    it      lo
    strlo   r4, [r8], #4
.Lset_held:
    mov     r4, r6
    b       .Lmerge
.Lnext_pair:
    ldr     r1, [sp, #0x18]
    adds    r1, #4
    cmp     r1, #8
    bne     .Lpair
    ldr     r2, [sp, #16]               /* src = q[4] */
    b       .Louter

.Ldone:
    cbz     r4, .Lno_held
    cmp     r8, r9
    it      lo
    strlo   r4, [r8], #4
.Lno_held:
    ldr     r0, [sp, #0x14]             /* start */
    subs    r0, r8, r0                  /* bytes written */
    lsls    r1, r0, #29                 /* N = bit 2 of bytes written */
    bpl     .Leven
    movw    r1, #0xffe0
    movt    r1, #0x3ffe
    cmp     r8, r9
    itt     lo
    strlo   r1, [r8], #4
    addlo   r0, #4
.Leven:
    add     sp, #0x2c
    pop     {r4, r5, r6, r7, r8, r9, r10, r11, pc}
    .balign 4
