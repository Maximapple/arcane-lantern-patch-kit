/* SPDX-License-Identifier: GPL-3.0-only
 * Copyright (C) 2026 Maximapple (contributor; see NOTICE)
 * Copyright (C) 2026 Arcane Lantern <https://github.com/ArcaneLantern>
 *
 * redirect.S: Maximapple's step "ddxbase" as source text: an open gate picture gets the lists of the whole sensor.
 *
 * Sony's function sony_load gets a descriptor (r2) of the lists that belong to the read-out in use, and the picture's window (rows, columns, first
 * row, first column). Where the picture is taller than the camera's normal one, this routine asks Sony's own lookup for the lists of the whole
 * sensor (number 0x8000, whose lists are never cut to a picture: bit 1 of the byte at 0x14) and passes those on. In every other case, or when the
 * camera has no such lists, everything goes on as before.
 *
 * Written out from the contributed bytes (a7rv-open-gate-test pull request 7, a6700-open-gate-test 26, zve10ii-open-gate-test 12): with each of those
 * bodies' places it assembles to exactly those (build_hotpixel.py --contributed).
 *   APSC       the five drive modes of the APS-C bodies: 0x820, 0x880, 0x8c0 and their twins with 0x10
 *   OLDER      the ZV-E10 II, whose code around the call is of an older kind
 *   FX6        the FX6's drive modes: 0x880, 0x8c0, 0x820 (and their 0x2000 twins)
 *   SHIFT8     the FX3 / FX3A: 0x8c0, 0x820 (and 0x2000 twins), no `mov r3, r5`, and +8-row shift when rect_h < 2848 (4224x2816)
 *   A7R5_OG60  the A7R V: keeps 0x880/0x8c0 (2x2, >2692) and also redirects unmasked 0x820 when og60_a7r5_v6 sets 0xd5847c = 0x0202 (3x3, >1900),
 *              tagging [sp, #0x20] with 0x820 (or 0 for 2x2) so hotpixel.c picks the matching Sony converter rule
 */
    .syntax unified
    .thumb
    .text
    .global redirect
    .thumb_func
redirect:
#if !defined(OLDER) && !defined(SHIFT8)
    mov     r3, r5                          /* what stood here: the window for Sony's function */
#endif
    ldr.w   r12, [r6]                       /* the read-out's number; 0x2000 marks its cropped twin */
#ifdef A7R5_OG60
    cmp.w   r12, #0x820
    beq     2f
#endif
    bic     r12, r12, #0x2000
#ifdef APSC
    bic     r12, r12, #0x10
    cmp.w   r12, #0x820
    beq     1f
#endif
#if defined(SHIFT8)
    cmp.w   r12, #0x8c0
    beq     1f
    cmp.w   r12, #0x820
    bne     9f
#elif defined(FX6)
    cmp.w   r12, #0x880
    beq     1f
    cmp.w   r12, #0x8c0
    beq     1f
    cmp.w   r12, #0x820
    bne     9f
#else
    cmp.w   r12, #0x880
    beq     1f
    cmp.w   r12, #0x8c0
    bne     9f
#endif
1:  ldr.w   r12, [r2]                       /* the camera has no list for it: nothing to correct */
    movw    lr, #0xffff
    cmp     r12, lr
    beq     9f
    ldrb.w  r12, [r2, #0x14]                /* already the whole sensor's */
    tst.w   r12, #2
    bne     9f
    ldrh.w  r12, [r3]                       /* no taller than the normal picture */
    movw    lr, #NORMAL_ROWS
    cmp     r12, lr
    bls     9f
    ldrh.w  lr, [r2, #0x1c]                 /* the lists fit the picture as it is */
    cmp     r12, lr
    beq     9f
3:  push    {r0, r1, r2, r3}
    sub     sp, #0x28
    movs    r0, #0
    movs    r1, #0
    strd    r0, r1, [sp]
    strd    r0, r1, [sp, #8]
    strd    r0, r1, [sp, #0x10]
    strd    r0, r1, [sp, #0x18]
    mov.w   r0, #0x8000                     /* the whole sensor, read out in the same direction (bits 5 and 6) */
    str     r0, [sp, #0x20]
    ldrb    r0, [r6, #4]
    and     r0, r0, #0x60
    orr     r0, r0, #0x10
#ifdef OLDER
    strh.w  r0, [sp, #0x24]
#else
    strb.w  r0, [sp, #0x24]
#endif
    mov     r0, sp
    add     r1, sp, #0x20
#ifdef OLDER
    ldr     r2, [r7, #0xc]
#else
    mov     r2, r9
#endif
    bl      sony_lookup
    ldrb.w  r12, [sp, #0x14]
#ifdef SHIFT8
    tst.w   r12, #2
    beq     4f
    ldrh    r0, [r5]                        /* 4224x2816 (rect_h=2832 vs 0xb20=2848): shift vertical origin by +8 */
    movw    r1, #0xb20
    subs    r1, r1, r0
    ble     5f
    ldr     r0, [r5, #4]
    add.w   r0, r0, r1, lsr #1
    str     r0, [r5, #4]
5:  movs    r0, #1                          /* sets Z=0 (NE) for `movne r2, sp`; `beq 4f` keeps Z=1 (EQ) */
4:  add.w   lr, sp, #0x28
    ldm.w   lr, {r0, r1, r2, r3}
    it      ne
    movne   r2, sp
#else
    add.w   lr, sp, #0x28
    ldm.w   lr, {r0, r1, r2, r3}
    tst.w   r12, #2
    it      ne
    movne   r2, sp                          /* found: Sony's function gets our descriptor, which lies right at the stack's end */
#ifdef A7R5_OG60
    ldr.w   r12, [r6]                       /* tag sp[0x20] = 0x820 (3x3 og60) or 0 (2x2) for hotpixel.c */
    cmp.w   r12, #0x820
    it      ne
    movne   r12, #0
    str     r12, [sp, #0x20]
#endif
#endif
    bl      sony_load
    add     sp, #0x38
    b.w     sony_next
#ifdef A7R5_OG60
2:  movw    r12, #0x847c                    /* 0xd58478 + 4: b[0..1] == (2,2) iff og60_a7r5_v6 is applied */
    movt    r12, #0xd5
    ldrh.w  r12, [r12]
    movw    lr, #0x0202
    cmp     r12, lr
    bne     9f
    ldr.w   r12, [r2]
    movw    lr, #0xffff
    cmp     r12, lr
    beq     9f
    ldrb.w  r12, [r2, #0x14]
    tst.w   r12, #2
    bne     9f
    ldrh.w  r12, [r3]
    movw    lr, #1900                       /* 3x3 og60 heights (2112/2124/2132) pass; shorter modes stay stock */
    cmp     r12, lr
    bls     9f
    ldrh.w  lr, [r2, #0x1c]
    cmp     r12, lr
    beq     9f
    b       3b
#endif
9:  bl      sony_load
    b.w     sony_next
    .balign 4
