/* Live Exposure Waveform V2 (CP Staging, RAM-Only) reference source.
 *
 * Copyright (C) 2026 Maximapple.
 * Based on Arcane Lantern's work (https://github.com/ArcaneLantern).
 * Licence: GPL-3.0-only.
 *
 * Strictly RAM-only (zero flash writes, zero UXC edits, zero /setting writes).
 *
 * Source builds:
 *   1. ILCE-7M4 6.02 (waveform2_a7iv_v1, a7iv-open-gate-test@68874e6):
 *      - wfm2_cp_mmu_stub_a7iv.bin (96 B) -> CP 0x00108f40..0x00108fa0 (early boot RWX page)
 *      - wfm2_cp_ram_a7iv.bin (2,968 B)   -> CP 0x00ba4000..0x00ba4b98 (cave max 0x00ba5000)
 *      - AP guards on appFw.so: 0x035c1490, 0x018856fc, 0x018857d4, 0x0218538c, 0x02195fe4
 *      - CP hooks (0x2b402a, 0xaa8a96, 0x62bca2, 0x1a8ce6, 0x425efa) are guarded only
 *        in static alext/1: 0x00ba4000 requires executing wfm2_cp_mmu_unlock_stub at
 *        0x00108f40 on CP to clear XN=1 -> XN=0 before branching there.
 *      - AP payload wfm2_ap_ram.bin (12,424 B + 2,752 B bss) and 5x16 B relays at
 *        0x050bc000..0x050bc050 reside in the unmapped 64 KB ELF gap [0x050bc000..0x050cc000)
 *        and require runtime mmap + g_wfm2_ap_env initialization (not expressible as
 *        static alext/1 Core API 4 writes).
 *
 *   2. ILCE-7RM5 4.00 (waveform2_a7rv_v1, a7rv-open-gate-test@862e054):
 *      - wfm2_cp_mmu_stub_a7rv.bin (96 B) -> CP 0x00bef168..0x00bef1c8 (tail to 0x00bef1e0)
 *      - wfm2_cp_ram_a7rv.bin (2,864 B)   -> CP 0x00cb9000..0x00cb9b30 (cave max 0x00cba000)
 *      - AP guards on appFw.so: 0x0352aa60, 0x018465fc, 0x018466d4, 0x02146210, 0x02156e64
 *      - CP hooks (0x2ee810, 0xb8705a, 0x6a47ec, 0x1b319e, 0x496022) are guarded only
 *        in static alext/1: 0x00cb9000 requires executing wfm2_cp_mmu_unlock_stub at
 *        0x00bef168 (mmu_ctx=0x019541e8, mmu_map=0x005f13cc) to clear XN=1 -> XN=0.
 *      - AP payload wfm2_ap_ram.bin (12,424 B + 2,752 B bss) requires runtime RWX mmap,
 *        g_wfm2_ap_env resolution, and 5x16 B indirect relays at 0x0500fbc0..0x0500fc10.
 *
 * Status: OFFLINE-EMULATED ONLY — not yet tested on physical hardware.
 * ILCE-7CM2 2.01 is deferred pending 3 unverified globals.
 */
.syntax unified
.thumb
