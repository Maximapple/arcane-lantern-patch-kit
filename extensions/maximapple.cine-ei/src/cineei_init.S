// cineei_init.S — Position-independent AArch64 one-shot HAITA initializer
// Copyright (C) 2026 Maximapple — GPL-3.0-only
// Based on Arcane Lantern's work (https://github.com/ArcaneLantern).
//
// Placed in an alext/1 `code` slot alloc (8-byte aligned). All camera
// addresses arrive through link words filled by `ptr` records before the
// hook pointer (last record in the module) redirects calls to +0x20.
//
// On the first call after boot (atomic state 0 -> 1 -> 2 in `state` alloc):
//   1. Lower each listed HAITA exclusion counter in appFw.so BSS:
//        if (1 <= *p && *p <= max_old) *p -= 1;
//   2. Clear each listed grey-out cell byte in appFw.so BSS:
//        if (*p == 1) *p = 0;
//   3. Optionally set Base ISO High (bih_va != 0):
//        if (*p != bih_new && *p <= 0x30) *p = bih_new;
// Then restore all saved registers and tail-call `orig_fn` via x16.
//
// Rebuilt deterministically (no cross-compiler required) by:
//   python3 extensions/maximapple.cine-ei/tools/build_cineei.py
//
// Slot layout:
//   +0x00: b entry
//   +0x04: nop
//   +0x08: .quad appFw_base   (ptr: { file: "appFw.so", off: "0x0" })
//   +0x10: .quad state_page   (ptr: { alloc: "state", off: "0x0" })
//   +0x18: .quad orig_fn      (ptr: { file: "appFw.so", off: <orig_va> })
//   +0x20: entry

    .text
    .align 3

head:
    b       entry                   // +0x00
    nop                             // +0x04
appfw_base:
    .quad   0                       // +0x08
state_page:
    .quad   0                       // +0x10
orig_fn:
    .quad   0                       // +0x18

entry:                              // +0x20
    sub     sp, sp, #0x60
    stp     x0, x1, [sp, #0x00]
    stp     x2, x3, [sp, #0x10]
    stp     x9, x10, [sp, #0x20]
    stp     x11, x12, [sp, #0x30]
    stp     x13, x14, [sp, #0x40]
    stp     x15, x30, [sp, #0x50]

    // Fast path: already completed?
    adr     x10, state_page
    ldr     x10, [x10]
    ldar    w11, [x10]
    cmp     w11, #2
    b.eq    done

    // Atomic one-shot claim: 0 -> 1
claim_loop:
    ldaxr   w11, [x10]
    cmp     w11, #2
    b.eq    done_clrex
    cbnz    w11, wait_other
    mov     w12, #1
    stxr    w13, w12, [x10]
    cbnz    w13, claim_loop

    // Load appFw.so base and embedded table header:
    //   +0: u32 n_ctr
    //   +4: u32 n_span
    //   +8: u32 bih_va (0 = none)
    //  +12: u8  bih_unused (0xff)
    //  +13: u8  bih_new (e.g. 0x13)
    //  +14: u16 max_old (e.g. 3)
    adr     x9, appfw_base
    ldr     x9, [x9]
    adr     x11, table_hdr
    ldr     w12, [x11, #0]
    ldr     w13, [x11, #4]
    ldrh    w14, [x11, #14]
    add     x15, x11, #16

    // 1. Lower HAITA exclusion counters (u32 va[n_ctr])
ctr_loop:
    cbz     w12, ctr_done
    ldr     w0, [x15], #4
    ldr     w1, [x9, x0]
    sub     w2, w1, #1
    cmp     w2, w14
    b.hs    ctr_skip
    str     w2, [x9, x0]
ctr_skip:
    sub     w12, w12, #1
    b       ctr_loop
ctr_done:

    // 2. Clear grey-out cell bytes ({ u32 va, u16 len, u16 pad }[n_span])
span_loop:
    cbz     w13, span_done
    ldr     w0, [x15], #4
    ldrh    w1, [x15], #2
    add     x15, x15, #2
    add     x2, x9, x0
byte_loop:
    cbz     w1, byte_done
    ldrb    w3, [x2]
    cmp     w3, #1
    b.ne    byte_skip
    strb    wzr, [x2]
byte_skip:
    add     x2, x2, #1
    sub     w1, w1, #1
    b       byte_loop
byte_done:
    sub     w13, w13, #1
    b       span_loop
span_done:

    // 3. Optional Base ISO High byte (a6700 / zve10m2)
    ldr     w0, [x11, #8]
    cbz     w0, bih_done
    ldrb    w2, [x11, #13]
    ldrb    w3, [x9, x0]
    cmp     w3, w2
    b.eq    bih_done
    cmp     w3, #0x30
    b.hi    bih_done
    strb    w2, [x9, x0]
bih_done:

    // Publish completion
    dmb     ish
    mov     w12, #2
    stlr    w12, [x10]
    b       done

wait_other:
    clrex
wait_loop:
    yield
    ldar    w11, [x10]
    cmp     w11, #2
    b.ne    wait_loop
    b       done

done_clrex:
    clrex
done:
    ldp     x15, x30, [sp, #0x50]
    ldp     x13, x14, [sp, #0x40]
    ldp     x11, x12, [sp, #0x30]
    ldp     x9, x10, [sp, #0x20]
    ldp     x2, x3, [sp, #0x10]
    ldp     x0, x1, [sp, #0x00]
    add     sp, sp, #0x60
    adr     x16, orig_fn
    ldr     x16, [x16]
    br      x16

    .align 2
table_hdr:
    // Appended per body by tools/build_cineei.py
