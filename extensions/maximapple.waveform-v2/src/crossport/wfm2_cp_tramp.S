/*
 * Parameterized Thumb-2 .text-tail one-shot MMU unlock trampoline + 4 RX gate stubs
 * for RAM-only Waveform V2 (maximapple.waveform-v2).
 *
 * Status: OFFLINE-EMULATED ONLY — not yet tested on physical hardware.
 *
 * All 5 CP hooks branch here (native .text RX, XN=0), NEVER directly to the
 * 4 KB pure-zero payload page WFM2_RODATA_PAGE_VA:
 *   - `notify` (task context) runs the atomic ldrex/strex one-shot claim (0 -> 1)
 *     and calls stock ARM mmu_map(ctx, va, 0x1000, pa, 0x0F, 1, -1), then
 *     ICIALLU + BPIALL + DSB SY + ISB SY, then publishes flag=2 (unlocked).
 *     If mmu_map returns non-zero, publishes flag=3 (fail-closed) and runs the
 *     exact displaced stock notify loop forever.
 *   - The other 4 hooks (opd_publish, vsync_arm, vdf_div, orient_rx) NEVER call
 *     mmu_map: they check flag==2 and either tail-jump into WFM2_RODATA_PAGE_VA
 *     or execute their exact displaced stock instruction and return.
 */
.syntax unified
.arch armv7-a
.thumb

/* Helper macro for displaced opd_publish instruction */
#ifndef OPD_PUB_REG
#error "OPD_PUB_REG must be defined"
#endif
#ifndef OPD_PUB_SRC_REG
#error "OPD_PUB_SRC_REG must be defined"
#endif
#ifndef OPD_PUB_STRB_OFF
#error "OPD_PUB_STRB_OFF must be defined"
#endif

/* 1. OPD frame publish gate (BL) */
.section .text.wfm2_cp_gate_opd_publish,"ax",%progbits
.balign 4
.global wfm2_cp_gate_opd_publish
.type wfm2_cp_gate_opd_publish,%function
.thumb_func
wfm2_cp_gate_opd_publish:
    push    {r0, r1}
    mrs     r1, apsr
    ldr.w   r0, 1f
    ldr     r0, [r0]
    cmp     r0, #2
    beq     2f
    msr     apsr_nzcvqg, r1
    pop     {r0, r1}
    strb.w  OPD_PUB_SRC_REG, [OPD_PUB_REG, #OPD_PUB_STRB_OFF]
    bx      lr
2:
    msr     apsr_nzcvqg, r1
    pop     {r0, r1}
    ldr.w   pc, 3f
    .balign 4
1:  .word   WFM2_UNLOCK_FLAG_VA
3:  .word   WFM2_TGT_OPD_PUBLISH

/* 2. VFXMIX0 VSYNC arm gate (B.W, displaced: orr.w r4, r5, r1) */
.section .text.wfm2_cp_gate_vsync_arm,"ax",%progbits
.balign 4
.global wfm2_cp_gate_vsync_arm
.type wfm2_cp_gate_vsync_arm,%function
.thumb_func
wfm2_cp_gate_vsync_arm:
    push    {r0, r1}
    mrs     r1, apsr
    ldr.w   r0, 1f
    ldr     r0, [r0]
    cmp     r0, #2
    beq     2f
    msr     apsr_nzcvqg, r1
    pop     {r0, r1}
    orr.w   r4, r5, r1
    ldr.w   pc, 3f
2:
    msr     apsr_nzcvqg, r1
    pop     {r0, r1}
    ldr.w   pc, 4f
    .balign 4
1:  .word   WFM2_UNLOCK_FLAG_VA
3:  .word   VSYNC_ARM_CONT
4:  .word   WFM2_TGT_VSYNC_ARM

/* 3. VDF histogram divider gate (BL, displaced: ldrb.w r0, [sb, #0x1cd]) */
.section .text.wfm2_cp_gate_vdf_div,"ax",%progbits
.balign 4
.global wfm2_cp_gate_vdf_div
.type wfm2_cp_gate_vdf_div,%function
.thumb_func
wfm2_cp_gate_vdf_div:
    push    {r0, r1}
    mrs     r1, apsr
    ldr.w   r0, 1f
    ldr     r0, [r0]
    cmp     r0, #2
    beq     2f
    msr     apsr_nzcvqg, r1
    pop     {r0, r1}
    ldrb.w  r0, [sb, #0x1cd]
    bx      lr
2:
    msr     apsr_nzcvqg, r1
    pop     {r0, r1}
    ldr.w   pc, 3f
    .balign 4
1:  .word   WFM2_UNLOCK_FLAG_VA
3:  .word   WFM2_TGT_VDF_DIV

/* 4. Orient RX gate (B.W, displaced: bic r0, r5, #0xf0000000) */
.section .text.wfm2_cp_gate_orient_rx,"ax",%progbits
.balign 4
.global wfm2_cp_gate_orient_rx
.type wfm2_cp_gate_orient_rx,%function
.thumb_func
wfm2_cp_gate_orient_rx:
    push    {r0, r1}
    mrs     r1, apsr
    ldr.w   r0, 1f
    ldr     r0, [r0]
    cmp     r0, #2
    beq     2f
    msr     apsr_nzcvqg, r1
    pop     {r0, r1}
    bic     r0, r5, #0xf0000000
    ldr.w   pc, 3f
2:
    msr     apsr_nzcvqg, r1
    pop     {r0, r1}
    ldr.w   pc, 4f
    .balign 4
1:  .word   WFM2_UNLOCK_FLAG_VA
3:  .word   ORIENT_RX_CONT
4:  .word   WFM2_TGT_ORIENT_RX

/* 5. One-shot MMU unlock trampoline (B.W, task context) */
.section .text.wfm2_cp_tramp_notify,"ax",%progbits
.balign 4
.global wfm2_cp_tramp_notify
.type wfm2_cp_tramp_notify,%function
.thumb_func
wfm2_cp_tramp_notify:
    push    {r0-r12, lr}
    mrs     r4, apsr
    ldr.w   r5, .L_flag_va
    ldr     r0, [r5]
    cmp     r0, #2
    beq     .L_ready
    cmp     r0, #0
    bne     .L_orig_notify          /* 1 = in-progress, 3 = fail-closed sentinel */

    /* Atomic one-shot claim: 0 -> 1 */
    movs    r1, #1
.L_claim:
    ldrex   r0, [r5]
    cmp     r0, #0
    bne     .L_claim_fail
    strex   r2, r1, [r5]
    cmp     r2, #0
    bne     .L_claim

    /* AAPCS 8-byte aligned call to ARM mmu_map(ctx, va, 0x1000, pa, 0x0F, 1, -1) */
    mov     r6, sp
    bic     r0, r6, #7
    mov     sp, r0
    sub     sp, sp, #16
    movw    r0, #0x000f             /* attr = 0x0F (RX, XN=0, cacheable) */
    movs    r1, #1                  /* tlbi = 1 */
    mvn     r2, #0                  /* ttb = -1 (mirror across all 4 secondary TTBs) */
    str     r0, [sp, #0]
    str     r1, [sp, #4]
    str     r2, [sp, #8]
    ldr.w   r0, .L_mmu_ctx
    ldr.w   r1, .L_rodata_page
    mov.w   r2, #0x1000
    mov     r3, r1
    ldr.w   r7, .L_mmu_map
    blx     r7
    mov     sp, r6
    cmp     r0, #0
    bne     .L_unlock_failed

    /* I-cache + branch-predictor invalidation (not performed inside mmu_map) */
    movs    r1, #0
    mcr     p15, 0, r1, c7, c5, 0   /* ICIALLU */
    mcr     p15, 0, r1, c7, c5, 6   /* BPIALL */
    dsb     sy
    isb     sy

    movs    r1, #2                  /* state = 2 (UNLOCKED) */
    dmb     sy
    str     r1, [r5]
    dmb     sy

.L_ready:
    msr     apsr_nzcvqg, r4
    pop     {r0-r12, lr}
    ldr.w   pc, .L_notify_target

.L_claim_fail:
    clrex
.L_orig_notify:
    msr     apsr_nzcvqg, r4
    pop     {r0-r12, lr}
    /* Displaced stock notify copy loop */
    add.w   r1, fp, #0xa
    movs    r2, #0
.L_copy_loop:
    ldrh.w  r3, [r0, r2, lsl #1]
    strh.w  r3, [r1, r2, lsl #1]
    adds    r2, #1
    cmp     r2, #0x80
    bne     .L_copy_loop
    ldr.w   pc, .L_notify_cont

.L_unlock_failed:
    movs    r1, #3                  /* permanent fail-closed sentinel */
    dmb     sy
    str     r1, [r5]
    dmb     sy
    b       .L_orig_notify

    .balign 4
.L_flag_va:       .word WFM2_UNLOCK_FLAG_VA
.L_mmu_ctx:       .word WFM2_MMU_CTX_VA
.L_rodata_page:   .word WFM2_RODATA_PAGE_VA
.L_mmu_map:       .word WFM2_MMU_MAP_VA
.L_notify_target: .word WFM2_TGT_NOTIFY
.L_notify_cont:   .word NOTIFY_CONT

.section .note.GNU-stack,"",%progbits
