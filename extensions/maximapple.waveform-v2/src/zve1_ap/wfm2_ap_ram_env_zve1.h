/*
 * Runtime environment table for 100% RAM-only, ASLR-independent, LCD-only
 * Waveform V2 AP module on Sony ZV-E1 (2.02). Zero hardcoded appFw.so bases,
 * zero EVF branch (ZV-E1 has no EVF hardware), zero flash or UXC edits.
 *
 * Control is exposed via two volatile RAM words inside g_wfm2_ap_env:
 *   - enable_waveform:   0 = Waveform V2 ON (default when loaded), 1 = stock histogram
 *   - enable_level_hist: 0 = Level Overlay OFF (default), 1 = ON (LCD only)
 */
#ifndef WFM2_AP_RAM_ENV_ZVE1_H
#define WFM2_AP_RAM_ENV_ZVE1_H

#include <stddef.h>
#include <stdint.h>

#define WFM2_AP_ENV_MAGIC   0x31454657u /* "WFE1" little-endian */
#define WFM2_AP_ENV_VERSION 1u

struct ux_vec2 {
    float x;
    float y;
};

struct stella_ccolor {
    uint64_t opaque;
};

struct wfm2_ap_env {
    uint32_t magic;                      /* 0x00: WFM2_AP_ENV_MAGIC */
    uint32_t version;                    /* 0x04: WFM2_AP_ENV_VERSION */
    volatile uint32_t enable_waveform;   /* 0x08: 0 = Waveform ON (default), 1 = stock histogram */
    volatile uint32_t enable_level_hist; /* 0x0C: 0 = Level OFF (default), 1 = LCD Level ON */

    /* Resolved runtime pointers (filled with appFw_base + verified ZV-E1 2.02 offset) */
    const volatile uint32_t *direction_ptr; /* 0x10: appFw_base + 0x07f31318 */
    const volatile uint32_t *mapping_ptr;   /* 0x18: appFw_base + 0x07e42568 */
    void *native_setup_cont;                /* 0x20: appFw_base + 0x0195fd38 */
    void *native_update_cont;               /* 0x28: appFw_base + 0x0195fe10 */

    /* 11 resolved stock .rela.plt function pointers */
    void *(*plt_memcpy)(void *dst, const void *src, size_t len);                      /* 0x30: 0x017dd440 */
    void (*plt_init_sprite)(void *widget, void *sprite, uint16_t rect_count);         /* 0x38: 0x017de270 */
    void (*plt_vec2_init)(struct ux_vec2 *out, float x, float y);                     /* 0x40: 0x017de420 */
    void (*plt_set_rect_pos)(void *sprite, uint16_t idx, const struct ux_vec2 *pos);  /* 0x48: 0x017de4a0 */
    void (*plt_set_rect_size)(void *sprite, uint16_t idx, float w, float h);          /* 0x50: 0x017df5c0 */
    void (*plt_ccolor_init)(struct stella_ccolor *out, uint8_t r, uint8_t g,
                            uint8_t b, uint8_t a);                                    /* 0x58: 0x017ddef0 */
    void (*plt_set_rect_color)(void *sprite, uint16_t idx,
                               const struct stella_ccolor *color);                    /* 0x60: 0x017ddc50 */
    int  (*plt_osal_alloc)(uint32_t qid, void **out, uint32_t size, uint32_t flags);  /* 0x68: 0x017dfee0 */
    int  (*plt_osal_send)(uint32_t qid, void *msg);                                   /* 0x70: 0x017dea40 */
    int  (*plt_osal_free)(uint32_t qid, void *msg);                                   /* 0x78: 0x017e01d0 */
    void (*plt_osal_set_src)(void *msg, uint32_t src);                                /* 0x80: 0x017dd640 */
};

_Static_assert(__builtin_offsetof(struct wfm2_ap_env, enable_waveform) == 0x08u, "enable_waveform offset");
_Static_assert(__builtin_offsetof(struct wfm2_ap_env, enable_level_hist) == 0x0cu, "enable_level_hist offset");
_Static_assert(__builtin_offsetof(struct wfm2_ap_env, direction_ptr) == 0x10u, "direction_ptr offset");
_Static_assert(__builtin_offsetof(struct wfm2_ap_env, mapping_ptr) == 0x18u, "mapping_ptr offset");
_Static_assert(__builtin_offsetof(struct wfm2_ap_env, native_setup_cont) == 0x20u, "native_setup_cont offset");
_Static_assert(__builtin_offsetof(struct wfm2_ap_env, native_update_cont) == 0x28u, "native_update_cont offset");
_Static_assert(__builtin_offsetof(struct wfm2_ap_env, plt_memcpy) == 0x30u, "plt_memcpy offset");
_Static_assert(__builtin_offsetof(struct wfm2_ap_env, plt_osal_set_src) == 0x80u, "plt_osal_set_src offset");
_Static_assert(sizeof(struct wfm2_ap_env) == 0x88u, "wfm2_ap_env size");

extern struct wfm2_ap_env g_wfm2_ap_env __attribute__((visibility("hidden")));

#endif
