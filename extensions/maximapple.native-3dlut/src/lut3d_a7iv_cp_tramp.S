.syntax unified
.arch armv7-a
.thumb
.text

@ 9 entry stubs x 6 bytes = 54 bytes (0x00..0x36)
.global _start
_start:
    mov.w   ip, #0
    b.n     common
    mov.w   ip, #4
    b.n     common
    mov.w   ip, #8
    b.n     common
    mov.w   ip, #12
    b.n     common
    mov.w   ip, #16
    b.n     common
    mov.w   ip, #20
    b.n     common
    mov.w   ip, #24
    b.n     common
    mov.w   ip, #28
    b.n     common
    mov.w   ip, #32
    b.n     common

@ Common SMP-safe one-shot MMU unlock + dispatch
@ Clobbers only ip; preserves r0-r4, lr, flags(Wait: push/pop preserves regs!), and stack
common:
    push    {r0-r4}
    movw    r0, #0x8f1c
    movt    r0, #0x0010
    ldr     r0, [r0]             @ r0 = TTB base (0x01568000)
    ldr     r1, [r0, #0x40]      @ L1 entry for 0x01000000..0x010fffff
    bic     r1, r1, #0x3fc       @ L2 table base (1KB-aligned)
    bic     r1, r1, #0x003
    ldr     r2, [r1, #0x110]     @ L2[0x44] -> 0x01044000
    ldr     r3, [r1, #0x114]     @ L2[0x45] -> 0x01045000
    orr     r4, r2, r3
    tst     r4, #1               @ both XN bits already 0?
    beq.n   dispatch
    bic     r2, r2, #1           @ clear XN on 0x01044000
    bic     r3, r3, #1           @ clear XN on 0x01045000
    str     r2, [r1, #0x110]
    str     r3, [r1, #0x114]
    add     r1, r1, #0x110
    mcr     p15, #0, r1, c7, c10, #1   @ DCCMVAC L2 entry line
    @ Clean D-cache for payload page 0x01044200..0x01045000 (64B stride)
    movw    r0, #0x4200
    movt    r0, #0x0104
    movw    r1, #0x5000
    movt    r1, #0x0104
.Lclean:
    mcr     p15, #0, r0, c7, c10, #1   @ DCCMVAC
    add     r0, r0, #64
    cmp     r0, r1
    blo.n   .Lclean
    movs    r0, #0
    dsb     sy
    mcr     p15, #0, r0, c8, c3, #0    @ TLBIALLIS (SMP-safe)
    mcr     p15, #0, r0, c7, c5, #0    @ ICIALLU
    mcr     p15, #0, r0, c7, c5, #6    @ BPIALL
    dsb     sy
    isb     sy
dispatch:
    adr     r4, targets
    ldr     r4, [r4, ip]
    orr     r4, r4, #1           @ Thumb bit
    mov     ip, r4
    pop     {r0-r4}
    bx      ip
    .balign 4
targets:
    .word   0x01044284
    .word   0x01044214
    .word   0x0104421c
    .word   0x01044224
    .word   0x0104422c
    .word   0x01044234
    .word   0x0104423c
    .word   0x01044254
    .word   0x0104426c
