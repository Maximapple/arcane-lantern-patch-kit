/*
 * RAM-only, position-independent AArch64 hooks for Waveform V2 & Histogram
 * Level Overlay on Sony ILCE-1M2 (4.00), ILCE-9M3 (4.00), and ZV-E10M2 (1.02).
 *
 * Status: OFFLINE-EMULATED ONLY — not yet tested on physical hardware.
 *
 * Build with -DHAS_EVF=1 for dual LCD+EVF bodies (ILCE-1M2, ILCE-9M3) or
 * -DHAS_EVF=0 for LCD-only bodies (ZV-E10M2).
 *
 * Zero hardcoded ASLR bases, zero flash edits, zero LSE atomics (Cortex-A53 safe).
 * Entry vector layout at offset 0x00 of flat image:
 *   +0x00  wfm2_ap_on_notify
 *   +0x04  wfm2_ap_setup_entry
 *   +0x08  wfm2_ap_update_entry
 *   +0x0C  wfm2_lcd_hist_disp_hook   (4-col row 5, bare ret)
 *   +0x10  wfm2_ap_get_env
 *   +0x14  wfm2_evf_hist_disp_hook   (4-col row 6, bare ret; only when HAS_EVF=1)
 */
.text

#ifndef HAS_EVF
#define HAS_EVF 0
#endif

.section .text.wfm2_entry_vec, "ax", %progbits
.balign 8
.global wfm2_entry_vec
wfm2_entry_vec:
    b   wfm2_ap_on_notify         /* +0x00 */
    b   wfm2_ap_setup_entry       /* +0x04 */
    b   wfm2_ap_update_entry      /* +0x08 */
    b   wfm2_lcd_hist_disp_hook   /* +0x0C */
    b   wfm2_ap_get_env           /* +0x10 */
#if HAS_EVF
    b   wfm2_evf_hist_disp_hook   /* +0x14 */
#endif
.size wfm2_entry_vec, . - wfm2_entry_vec

.section .text.wfm2_ap_get_env, "ax", %progbits
.balign 4
.global wfm2_ap_get_env
.type wfm2_ap_get_env, %function
wfm2_ap_get_env:
    adrp    x0, g_wfm2_ap_env
    add     x0, x0, :lo12:g_wfm2_ap_env
    ret
.size wfm2_ap_get_env, . - wfm2_ap_get_env

/* LCD DISP Histogram visibility column (4-column table, row 5 byte +3, bare ret).
 * Replaces `add x1, x0, x1, lsl #2` (0108018b).
 * When env.enable_level_hist == 1 and w1 == 5, returns w0 = 1 directly.
 */
.section .text.wfm2_lcd_hist_disp_hook, "ax", %progbits
.balign 4
.global wfm2_lcd_hist_disp_hook
.type wfm2_lcd_hist_disp_hook, %function
wfm2_lcd_hist_disp_hook:
    cmp     w1, #5
    b.ne    .Lwfm2_lcd_hist_stock
    adrp    x9, g_wfm2_ap_env
    add     x9, x9, :lo12:g_wfm2_ap_env
    ldr     w10, [x9, #0x0c]     /* env.enable_level_hist */
    cmp     w10, #1
    b.ne    .Lwfm2_lcd_hist_stock
    mov     w0, #1
    ret
.Lwfm2_lcd_hist_stock:
    add     x1, x0, x1, lsl #2
    ldrb    w0, [x1, #3]
    ret
.size wfm2_lcd_hist_disp_hook, . - wfm2_lcd_hist_disp_hook

#if HAS_EVF
/* EVF DISP Histogram visibility column (4-column table, row 6 byte +3, bare ret).
 * Replaces `add x1, x0, w1, sxtw #2` (01c8218b).
 * When env.enable_level_hist == 1 and w1 == 6, returns w0 = 1 directly.
 */
.section .text.wfm2_evf_hist_disp_hook, "ax", %progbits
.balign 4
.global wfm2_evf_hist_disp_hook
.type wfm2_evf_hist_disp_hook, %function
wfm2_evf_hist_disp_hook:
    cmp     w1, #6
    b.ne    .Lwfm2_evf_hist_stock
    adrp    x9, g_wfm2_ap_env
    add     x9, x9, :lo12:g_wfm2_ap_env
    ldr     w10, [x9, #0x0c]     /* env.enable_level_hist */
    cmp     w10, #1
    b.ne    .Lwfm2_evf_hist_stock
    mov     w0, #1
    ret
.Lwfm2_evf_hist_stock:
    add     x1, x0, w1, sxtw #2
    ldrb    w0, [x1, #3]
    ret
.size wfm2_evf_hist_disp_hook, . - wfm2_evf_hist_disp_hook
#endif

/* view_histogram_data::setup(this):
 * geom_idx [this_data - 0x468]: 0..4 LiveView -> V2; 5..8 Playback Y/R/G/B -> stock.
 * Replaces `stp x29, x30, [sp, #-0x50]!` (fd7bbba9).
 */
.section .text.wfm2_ap_setup_entry, "ax", %progbits
.balign 4
.global wfm2_ap_setup_entry
.type wfm2_ap_setup_entry, %function
wfm2_ap_setup_entry:
    sub     x9, x0, #0x468
    ldr     w9, [x9]
    cmp     w9, #4
    b.ls    wfm2_ap_setup_dispatch
    adrp    x16, g_wfm2_ap_env
    add     x16, x16, :lo12:g_wfm2_ap_env
    ldr     x16, [x16, #0x20]    /* env.native_setup_cont */
    stp     x29, x30, [sp, #-0x50]!
    br      x16
.size wfm2_ap_setup_entry, . - wfm2_ap_setup_entry

.section .text.wfm2_native_setup_trampoline, "ax", %progbits
.balign 4
.global wfm2_native_setup_trampoline
.type wfm2_native_setup_trampoline, %function
wfm2_native_setup_trampoline:
    adrp    x16, g_wfm2_ap_env
    add     x16, x16, :lo12:g_wfm2_ap_env
    ldr     x16, [x16, #0x20]    /* env.native_setup_cont */
    stp     x29, x30, [sp, #-0x50]!
    br      x16
.size wfm2_native_setup_trampoline, . - wfm2_native_setup_trampoline

/* view_histogram_data::update(this):
 * Replaces `ldr x1, [x0, #0x210]` (010841f9).
 */
.section .text.wfm2_ap_update_entry, "ax", %progbits
.balign 4
.global wfm2_ap_update_entry
.type wfm2_ap_update_entry, %function
wfm2_ap_update_entry:
    sub     x9, x0, #0x468
    ldr     w9, [x9]
    cmp     w9, #4
    b.ls    wfm2_ap_update_dispatch
    adrp    x16, g_wfm2_ap_env
    add     x16, x16, :lo12:g_wfm2_ap_env
    ldr     x16, [x16, #0x28]    /* env.native_update_cont */
    ldr     x1, [x0, #0x210]
    br      x16
.size wfm2_ap_update_entry, . - wfm2_ap_update_entry

.section .text.wfm2_native_update_trampoline, "ax", %progbits
.balign 4
.global wfm2_native_update_trampoline
.type wfm2_native_update_trampoline, %function
wfm2_native_update_trampoline:
    adrp    x16, g_wfm2_ap_env
    add     x16, x16, :lo12:g_wfm2_ap_env
    ldr     x16, [x16, #0x28]    /* env.native_update_cont */
    ldr     x1, [x0, #0x210]
    br      x16
.size wfm2_native_update_trampoline, . - wfm2_native_update_trampoline

.section .note.GNU-stack, "", %progbits
