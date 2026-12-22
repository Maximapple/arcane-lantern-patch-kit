/*
 * Parameterized AArch64 scoped 3:2 NRT XML sidecar trampoline (84 bytes)
 * for Sony BIONZ XR libmpr.so (dead .rela.dyn tail cave).
 *
 * Hooked at NrtMetaWrapper::Init (replacing `ldrh w0, [x20, #0x5e]` with
 * `b CAVE_VA`). Rewrites XML width/height only when stock dimensions are
 * 3840x2160 AND the active open-gate rodata slot encodes height > 2160.
 * Non-4K and non-open-gate recordings pass through unchanged.
 *
 * Parameters per target:
 *   RODATA_PAGE  - 4 KiB page of packed (og_h << 16 | og_w) uint32_t slot
 *   RODATA_OFF   - byte offset within RODATA_PAGE
 *   RETURN_VA    - hook_va + 0x18 (first instruction after overwritten block)
 */
    .text
    .align 2
xml3x2_cave:
    ldrh    w0, [x20, #0x5e]        // stock XML height
    mov     w9, #1                  // default flag = 1 (stock 16:9)
    cmp     w0, #0x870              // height == 2160?
    b.ne    .L_tail
    ldrh    w8, [x20, #0x5c]        // stock XML width
    cmp     w8, #0xf00              // width == 3840?
    b.ne    .L_tail
    adrp    x10, RODATA_PAGE        // active mode table page
    ldr     w8, [x10, #RODATA_OFF]  // packed (og_h << 16 | og_w)
    lsr     w10, w8, #16            // og_h
    cmp     w10, #0x870             // og_h > 2160?
    b.ls    .L_tail
    uxth    w8, w8                  // og_w
    str     w8, [x29, #0x70]        // override XML width
    mov     w0, w10                 // override XML height
    mov     w9, #0                  // flag = 0 (open-gate rewrite)
.L_tail:
    strb    wzr, [x29, #0x80]
    str     w0, [x29, #0x74]
    strb    wzr, [x29, #0xa8]
    strb    w9, [x29, #0x78]
    b       RETURN_VA
