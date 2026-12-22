/*
 * RAM-only, position-independent AArch64 hooks for LCD-only Waveform V2 &
 * Histogram Level Overlay on Sony ZV-E1 (2.02).
 *
 * Status: OFFLINE-EMULATED ONLY — not yet tested on physical hardware.
 *
 * Zero hardcoded ASLR bases, zero EVF hook (ZV-E1 has no EVF hardware),
 * zero flash edits, zero LSE atomics (Cortex-A53 safe).
 *
 * Hook sites on ZV-E1 2.02 appFw.so (reached via 4x16 B indirect relays in
 * PH[0] pure-zero RX tail @ 0x04afa880..0x04afa8c0, inside exec_tail
 * 0x04afa87d..0x04afa8f8 = 123 B pure zero, memsz_equals_filesz=true):
 *   - 0x033cf744 (BL -> br x16): wfm2_ap_on_notify       (preserves LR = 0x033cf748)
 *   - 0x0195fd34 (B  -> br x16): wfm2_ap_setup_entry     (cont = env.native_setup_cont = +0x0195fd38)
 *   - 0x0195fe0c (B  -> br x16): wfm2_ap_update_entry    (cont = env.native_update_cont = +0x0195fe10)
 *   - 0x021d652c (B  -> br x16): wfm2_lcd_hist_disp_hook (4-col table 0x03bb7d08, row 5, bare ret)
 */
.text

/* Fixed entry vector table at offset 0x00 of flat image for loader discovery. */
.section .text.wfm2_entry_vec, "ax", %progbits
.balign 8
.global wfm2_entry_vec
wfm2_entry_vec:
    b   wfm2_ap_on_notify         /* +0x00 */
    b   wfm2_ap_setup_entry       /* +0x04 */
    b   wfm2_ap_update_entry      /* +0x08 */
    b   wfm2_lcd_hist_disp_hook   /* +0x0C */
    b   wfm2_ap_get_env           /* +0x10 */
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

/* LCD DISP Histogram visibility column on ZV-E1 2.02 @ 0x021d652c.
 * 4-column table @ 0x03bb7d08 (ptr @ 0x05629800), x1 = sxtw(widget_id);
 * row 5 byte +3 = 0x03bb7d1f (stock 0x00). Leaf function with bare `ret`.
 * Replaces `add x1, x0, x1, lsl #2` (old 0108018b).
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

/* view_histogram_data::setup(this) @ 0x0195fd34.
 * geom_idx [this_data - 0x468]: 0..4 LiveView -> V2; 5..8 Playback Y/R/G/B -> stock.
 * Replaces `stp x29, x30, [sp, #-0x50]!` (old fd7bbba9).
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

/* view_histogram_data::update(this) @ 0x0195fe0c.
 * Replaces `ldr x1, [x0, #0x210]` (old 010841f9).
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
