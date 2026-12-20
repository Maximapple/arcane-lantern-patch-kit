# Live Exposure Waveform V2 (`maximapple.waveform-v2`)

> **Status: OFFLINE-EMULATED ONLY — not yet tested on physical hardware.**

Strictly **RAM-only** `alext/1` Core API 4 extension staging the verified Waveform V2 coprocessor (`cpapp-b.bin`) payloads and ARM MMU unlock stubs into disjoint pure-zero caves, paired with read-only stock guards on all 5 CP hooks and all 5 AP (`appFw.so`) hooks. Zero flash writes, zero `/setting` writes, zero `Backup.bin` edits, zero UXC edits. Cold boot (battery pull) restores stock memory completely.

- **Spaces:** `cp` (`cpapp-b.bin`) for pure-zero cave staging + hook guards; `app` (`appFw.so`) for read-only hook guards
- **Core API:** `4` (`core_api_min: 4`)
- **Class:** `code` (Developer mode only; stages executable CP code)
- **When:** `["session", "wake"]` (re-applied on wake because the coprocessor restarts from stock)
- **Routes:** `["card", "ram"]` (neither route performs any flash writes)

## Covered targets (3 bodies)

| Model | Firmware | `/version.txt` | Binary SHA-256 (16) | Staged CP Writes & Guards | Source | Status |
|---|---|---|---|---|---|---|
| `ILCE-7M4` | `6.02` | `30181_18.2026041801` | `cpapp-b.bin` `7b9b137d696e5972`, `appFw.so` `1e1b9202eaa69198` | `wfm2_a7iv_cp_v1`: 7g + 2w (`0x108f40` 96 B, `0xba4000` 2,968 B); `wfm2_a7iv_ap_guard_v1`: 5g | `a7iv-open-gate-test@68874e6` | `emulated` |
| `ILCE-7RM5` | `4.00` | `31180_08.2025103103` | `cpapp-b.bin` `3269bf6242633979`, `appFw.so` `41bd8f4cda1f44c7` | `wfm2_a7rv_cp_v1`: 6g + 2w (`0xbef168` 96 B, `0xcb9000` 2,864 B); `wfm2_a7rv_ap_guard_v1`: 5g | `a7rv-open-gate-test@862e054` | `emulated` |
| `ILCE-7CM2` | `2.01` | `32014_05.2025101101` | `cpapp-b.bin` `f5a477588698ef96`, `appFw.so` `2ea02f7ecbc5bb91` | `wfm2_a7cii_cp_v1`: 7g + 2w (`0xc2fa00` 96 B, `0xd02000` 2,868 B); `wfm2_a7cii_ap_guard_v1`: 5g | `a7cii-open-gate-test@760c15c` | `emulated` |

### Why hooks are guarded (not armed) in static `alext/1`

Static `alext/1` Core API 4 records perform verified byte writes and guards only; they cannot invoke a runtime stub on the coprocessor or `mmap` an unmapped ELF gap inside `appFw.so`:

1. **CP `XN=1 -> XN=0` transition required before arming CP hooks:**
   - `ILCE-7M4 6.02`: `0x00ba4000..0x00ba5000` requires executing `wfm2_cp_mmu_unlock_stub` at `0x00108f40` (early boot RWX page, `mmu_ctx=0x0147a2a8`, `mmu_map=0x005821c8`) to clear `XN=1 -> XN=0` and invalidate I-cache/BTB before the 5 CP hooks (`0x2b402a`, `0xaa8a96`, `0x62bca2`, `0x1a8ce6`, `0x425efa`) branch there.
   - `ILCE-7RM5 4.00`: `0x00cb9000..0x00cba000` requires executing `wfm2_cp_mmu_unlock_stub` at `0x00bef168` (`mmu_ctx=0x019541e8`, `mmu_map=0x005f13cc`) before the 5 CP hooks (`0x2ee810`, `0xb8705a`, `0x6a47ec`, `0x1b319e`, `0x496022`) branch there.
   - `ILCE-7CM2 2.01`: `0x00d02000..0x00d03000` requires executing `wfm2_cp_mmu_unlock_stub` at `0x00c2fa00` (`mmu_ctx=0x01a93d44`, `mmu_map=0x0061a81c`) before the 5 CP hooks (`0x30398c`, `0xbc7544`, `0x6d242a`, `0x1b8106`, `0x4b3ac6`) branch there.
   - Arming those branches statically without running the stub first would fault on CP.
2. **AP runtime mapping & `g_wfm2_ap_env` initialization:**
   - The position-independent AP payload `wfm2_ap_ram.bin` (12,424 B + 2,752 B `.bss`, SHA-256 `a4eb2e6e6d9f42423e24a0356e74f5f21f8a8bc03010b8ec54cd414b0815bcbb`; `ILCE-7CM2`: 12,440 B + 2,752 B `.bss`, SHA-256 `e3cc59419128cffeaf6e49907954920c6d3683ee7f95d7da14e5f05dbca308d3`) must be mapped RWX (or W^X) at runtime, populated with ASLR-resolved `g_wfm2_ap_env` pointers (11 PLTs, `direction_ptr`, `mapping_ptr`, `native_setup_cont`, `native_update_cont`), and reached via 5×16 B indirect relays (`ldr x16; br x16; .quad target`).
   - On `ILCE-7M4 6.02`, the relay + body region (`0x050bc000..0x050bc050` relays, `0x050bd000..0x050c1000` body) sits inside the **unmapped 64 KB ELF gap** `[0x050bc000..0x050cc000)` between `appFw.so` `PT_LOAD[0]` and `PT_LOAD[1]`, which static `appFw.so` writes cannot map.
   - On `ILCE-7RM5 4.00`, the 5×16 B relays sit in the pure-zero `PT_LOAD[0]` RX page tail (`0x0500fbc0..0x0500fc10`, past `filesz=0x500fbb7`), targeting the runtime-mapped `wfm2_ap_ram` entry vector.
   - On `ILCE-7CM2 2.01`, the 5×16 B relays sit in the pure-zero `PT_LOAD[0]` RX page tail (`0x051a6d80..0x051a6dd0`), targeting the runtime-mapped `wfm2_ap_ram` entry vector.
   - Full end-to-end RAM-only activation (including AP mapping, `env` setup, and relays) is shipped as the live USB `libJit_*_wfm2_{apply,putback}.so` helpers in the source repositories (`a7iv-open-gate-test@68874e6`, `a7rv-open-gate-test@862e054`, and `a7cii-open-gate-test@760c15c`).

## Honest caveats

- **(a) No UI menu row:** UXC string and `.rela.dyn` menu-table edits are intentionally skipped (`uxc_edits: 0`, `setting_writes: 0`).
- **(b) CP `XN=1 -> XN=0` live execution untested on physical hardware:** The ARM Cortex-A9 `mmu_map` transition and `ICIALLU`/`BPIALL`/`dsb sy`/`isb sy` sequence are offline-emulated only (Unicorn ARM32/Thumb-2 + AArch64); none of the cameras has executed the live transition on physical silicon yet.
- **(c) `ILCE-7RM5 4.00` LCD/EVF table reversal:** On `ILCE-7RM5 4.00`, LCD uses the 5-column table (`x1 == 30`, `0x2146210`) and EVF uses the 8-column table (`w1 == 5`, `0x2156e64`) — reversed relative to `ILCE-7M4 6.02`.

## Required `inputs.coprocessor.windows` (64-byte aligned)

Add these windows to each body's `platform.json` (**not modified by this extension**) before enabling `space: "cp"` writes on that body:

| Model | Firmware | Required for staged `alext/1` writes (`[lo, hi)`) | Additional windows for full runtime CP (hooks + RW state) |
|---|---|---|---|
| `ILCE-7M4` | `6.02` | `0x108f40..0x108fc0` (128 B), `0xba4000..0xba4bc0` (3,008 B) | `0x1178c0..0x117f00` (1,600 B RW), `0x1a8cc0..0x1a8d00` (64 B), `0x2b4000..0x2b4040` (64 B), `0x425ec0..0x425f00` (64 B), `0x62bc80..0x62bcc0` (64 B), `0xaa8a80..0xaa8ac0` (64 B) |
| `ILCE-7RM5` | `4.00` | `0xbef140..0xbef200` (192 B), `0xcb9000..0xcb9b40` (2,880 B) | `0x126000..0x127000` (4,096 B RW), `0x1b3180..0x1b31c0` (64 B), `0x2ee800..0x2ee840` (64 B), `0x496000..0x496040` (64 B), `0x6a47c0..0x6a4800` (64 B), `0xb87040..0xb87080` (64 B) |
| `ILCE-7CM2` | `2.01` | `0xc2fa00..0xc2fa80` (128 B), `0xd02000..0xd02b40` (2,880 B) | `0x118800..0x119800` (4,096 B RW), `0x1b8100..0x1b8140` (64 B), `0x303980..0x3039c0` (64 B), `0x4b3ac0..0x4b3b00` (64 B), `0x6d2400..0x6d2440` (64 B), `0xbc7540..0xbc7580` (64 B) |

Note: `ILCE-7RM5 4.00` and `ILCE-7CM2 2.01` currently have `coprocessor: null` in `catalogue/cameras/*/platform.json` pending camera-side `app.pid`, `card_driver_markers`, and coprocessor confirmation.

## Zero-overlap verification

- **`ILCE-7M4 6.02`:** 0 bytes overlap with `hdmi32` / `hdmi32_pro`, `ddxbase_a7iv_cave_v1`, `desqueeze_af`, `ibisroll_a7iv_v1`, `lensaf`, `lut3d_a7iv_cp_v1`, `lut3d_a7iv_v1`, `lcdcycle_v7`, `cineei`, `shutterangle3_a7iv_v1`, `camid`, `aspect-markers`, `ntsc30-hevc`, and all existing `ILCE-7M4/6.02/platform.json` windows.
- **`ILCE-7RM5 4.00`:** 0 bytes overlap with `ddxbase_a7r5_v1`, `desqueeze_af_a7r5`, `desqueeze_af_a7r5_2`, `lcdfill_a7r5_v1`, `hearts_ace_aux_veneers`, `aspect_markers_a7rv`, `aspect_markers_a7rv_2`, `nrmenu_a7r5_v1`, `nrmenu_a7r5_v1_2`, and `ceiiso_a7r5_v1`.
- **`ILCE-7CM2 2.01`:** 0 bytes overlap with `hdmi32_pro_c2_v1`, `desqueeze_af_c2`, `ddxbase_c2_v1`, `desqueeze_af_act`, `desqueeze_af_trk`, and all sibling PR7–PR13 `cp` writes.

## Resources

- `resources/wfm2_cp_mmu_stub_a7iv.bin` — 96 B, SHA-256 `e416d466785112be591d435a6b9380d35878e2025482bec6bb2b80fe46d0317a`
- `resources/wfm2_cp_ram_a7iv.bin` — 2,968 B, SHA-256 `26ff5e7afe5692f7ca94fc2099fb4a1e276fb9b1c5e7b8d9f1e9e18b5d196056`
- `resources/wfm2_cp_mmu_stub_a7rv.bin` — 96 B, SHA-256 `69823dfc0bc8d49a4a016419f435c0a6b53a12da2971612611c3d0ce5e0c2c79`
- `resources/wfm2_cp_ram_a7rv.bin` — 2,864 B, SHA-256 `085052099dd4a552f720408d1930266a9ed652fc86d6b8e984f74c4366c7d674`
- `resources/wfm2_cp_mmu_stub_a7cii.bin` — 96 B, SHA-256 `20b43fa6ed93bb73f8d0dbf46e076e6451d5fc4fc9d66d9b3663b352c21e0c43`
- `resources/wfm2_cp_ram_a7cii.bin` — 2,868 B, SHA-256 `878c470a99e098326204be49ca8fb855fd1be7081f72cd8879ad95c6279c116c`

## How to rebuild / re-check

```sh
node tools/alext/alext.mjs check extensions/maximapple.waveform-v2
node tools/alext/alext.mjs build extensions/maximapple.waveform-v2 --route ram --target ILCE-7M4@6.02 -o /tmp/waveform_v2_a7iv.json
node tools/alext/alext.mjs build extensions/maximapple.waveform-v2 --route ram --target ILCE-7RM5@4.00 -o /tmp/waveform_v2_a7rv.json
node tools/alext/alext.mjs build extensions/maximapple.waveform-v2 --route ram --target ILCE-7CM2@2.01 -o /tmp/waveform_v2_a7cii.json
```

## Credit and licence

Copyright (C) 2026 Maximapple. Based on Arcane Lantern's `cpapp-b.bin` patching framework and `alext/1` format, Erlla Method 20 (`ILCE-7M4 6.02/6.39`), and Hearts-Ace's `waveform-display-v2` (`ILCE-7RM5 4.00`). GPL-3.0-only; see `LICENSE`.
