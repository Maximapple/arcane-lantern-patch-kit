/*
 * Parameterized RAM-only Waveform V2 CP hook stubs for Sony Alpha bodies.
 * Status: OFFLINE-EMULATED ONLY — not yet tested on physical hardware.
 */
.syntax unified
.arch armv7-a
.thumb

/* 1. OPD frame publish hook (BL) */
.section .text.wfm2_cp_opd_publish_hook,"ax",%progbits
.balign 4
.global wfm2_cp_opd_publish_hook
.type wfm2_cp_opd_publish_hook,%function
.thumb_func
wfm2_cp_opd_publish_hook:
    strb.w  OPD_PUB_SRC_REG, [OPD_PUB_REG, #OPD_PUB_STRB_OFF]
    push    {r0, r1, r2, r3, ip, lr}
    mov     r0, OPD_PUB_REG
    bl      wfm2_cp_on_opd_publish
    pop     {r0, r1, r2, r3, ip, pc}

/* 2. VFXMIX0 VSYNC progressive arm hook (B.W, replaces: orr.w r4, r5, r1) */
.section .text.wfm2_cp_vsync_arm_hook,"ax",%progbits
.balign 4
.global wfm2_cp_vsync_arm_hook
.type wfm2_cp_vsync_arm_hook,%function
.thumb_func
wfm2_cp_vsync_arm_hook:
    push    {r0, r1, r2, r3, ip, lr}
    orr.w   r0, r5, r1
    bl      wfm2_cp_override_vsync_arm
    mov     r4, r0
    pop     {r0, r1, r2, r3, ip, lr}
    ldr.w   pc, 1f
    .balign 4
1:  .word   VSYNC_ARM_CONT

/* 3. VDF histogram divider clamp hook (BL, replaces: ldrb.w r0, [sb, #0x1cd]) */
.section .text.wfm2_cp_vdf_div_hook,"ax",%progbits
.balign 4
.global wfm2_cp_vdf_div_hook
.type wfm2_cp_vdf_div_hook,%function
.thumb_func
wfm2_cp_vdf_div_hook:
    cmp     r5, #2
    it      hi
    movhi   r5, #2
    ldrb.w  r0, [sb, #0x1cd]
    bx      lr

/* 4. LiveView histogram notify pack hook (B.W, replaces: add.w r1, fp, #0xa) */
.section .text.wfm2_cp_notify_hook,"ax",%progbits
.balign 4
.global wfm2_cp_notify_hook
.type wfm2_cp_notify_hook,%function
.thumb_func
wfm2_cp_notify_hook:
    mov     r1, fp
    bl      wfm2_cp_pack_notify
    ldr.w   pc, 1f
    .balign 4
1:  .word   NOTIFY_CONT

/* 5. CP queue 0x90030001 early AP->CP orientation (0xe8 "WFMO") intercept */
.section .text.wfm2_cp_orient_rx_hook,"ax",%progbits
.balign 4
.global wfm2_cp_orient_rx_hook
.type wfm2_cp_orient_rx_hook,%function
.thumb_func
wfm2_cp_orient_rx_hook:
    ldrb    r0, [r6]
    cmp     r0, #0xe8
    bne     1f
    push    {r1, r2, r3, r4, ip, lr}
    mov     r0, r6
    mov     r1, r5
    bl      wfm2_cp_on_orient_msg
    cmp     r0, #0
    pop     {r1, r2, r3, r4, ip, lr}
    beq     1f
    ldr.w   pc, 2f
1:
    bic     r0, r5, #0xf0000000
    ldr.w   pc, 3f
    .balign 4
2:  .word   ORIENT_RX_FREE
3:  .word   ORIENT_RX_CONT

.section .note.GNU-stack,"",%progbits
