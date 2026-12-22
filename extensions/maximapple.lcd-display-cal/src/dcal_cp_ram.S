/*
 * Compact pure RAM-only, LCD-only (r4 == 0) VPH P1 post-blend display calibration hooks
 * for Sony BIONZ XR cpapp-b.bin (ARMv7-A Thumb-2, Cortex-A9).
 *
 * Compacted from 164 B -> 132 B to fit ILCE-7RM5 4.00's 136 B aligned .text RX tail
 * (0x00bef168..0x00bef1f0, +4 B spare before hdmi32 guard) with ZERO functional changes:
 *   - Eliminated 3x 32-bit literal pool entries (-12 B) and 5x ldr.w/bx/blx pairs (-10 B)
 *     by using direct Thumb-2 b.w / bl (resolved via ld.lld --defsym, +-16 MB range).
 *   - Combined lsrs #7 + cmp #255; it hi; movhi #255 (8 B) into single usat r0, #8, r0, asr #7 (4 B, -4 B).
 *   - Replaced 4 B str r0, [r3], #4 with 2 B stm r3!, {r0} (-2 B).
 *   - Ordered .L_cfg_mtx at 4-byte aligned offset +4 so adr r0, .L_cfg_mtx uses the
 *     2 B Thumb-1 encoding instead of 4 B addw (-2 B).
 *   - Zero alignment padding between code (108 B, 4-byte aligned) and data (24 B) (-2 B).
 *
 * Zero flash writes, zero /setting/dcal.bin, zero CMD 0x4000 RPC, zero BSS state.
 * Link symbols (--defsym): vph_gain_fn, vph_mtx2_fn, vph_gamma_fn (all with bit 0 = 1).
 * Parameterized macros/tokens: GAIN_R/G/B, GAMMA_Q10, MTX0..MTX8.
 */
.syntax unified
.arch armv7-a
.thumb
.section .text,"ax",%progbits

/* r0=R, r1=G, r2=B, r3=phys_ch; caller r4=logical_disp (0=LCD, !=0=EVF passthrough) */
.global dcal_hook_rgb_gain
.thumb_func
.balign 4
dcal_hook_rgb_gain:
    cbz     r4, .L_gain_lcd
    b.w     vph_gain_fn
.L_gain_lcd:
    push    {r0-r6, lr}
    adr     r4, .L_cfg
    mov     r3, sp
    movs    r6, #3
1:  ldr     r0, [r3]
    ldrb    r5, [r4], #1
    muls    r0, r5, r0
    adds    r0, #64
    usat    r0, #8, r0, asr #7
    stm     r3!, {r0}
    subs    r6, #1
    bne     1b
    pop     {r0-r3}
    bl      vph_gain_fn
    pop     {r4-r6, pc}

/* r0=mtx9_ptr, r1=phys_ch; caller r4=logical_disp */
.global dcal_hook_mtx2
.thumb_func
.balign 2
dcal_hook_mtx2:
    cbnz    r4, 1f
    adr     r0, .L_cfg_mtx
1:  b.w     vph_mtx2_fn

/* r0=gam49x3_ptr, r1=phys_ch; caller r4=logical_disp */
.global dcal_hook_gamma
.thumb_func
.balign 2
dcal_hook_gamma:
    cbz     r4, .L_gam_lcd
    b.w     vph_gamma_fn
.L_gam_lcd:
    push    {r4, r5, r6, lr}
    sub     sp, #0x128          /* 296 B >= 147*2 (294 B), 8-byte aligned */
    adr     r4, .L_cfg
    ldrh    r5, [r4, #22]       /* gamma_q10 (1024 = 1.0x) */
    mov     r2, sp
    movs    r3, #147            /* 49 * 3 uint16_t entries */
    movw    r6, #1280
.L_gam_loop:
    ldrh    r4, [r0], #2
    muls    r4, r5, r4
    add.w   r4, r4, #512
    lsrs    r4, r4, #10
    cmp     r4, r6
    it      hi
    movhi   r4, r6
    strh    r4, [r2], #2
    subs    r3, #1
    bne     .L_gam_loop
    mov     r0, sp
    bl      vph_gamma_fn
    add     sp, #0x128
    pop     {r4, r5, r6, pc}

.balign 4
.L_cfg:
    .byte GAIN_R, GAIN_G, GAIN_B, 0
.L_cfg_mtx:
    .hword MTX0, MTX1, MTX2, MTX3, MTX4, MTX5, MTX6, MTX7, MTX8
    .hword GAMMA_Q10
