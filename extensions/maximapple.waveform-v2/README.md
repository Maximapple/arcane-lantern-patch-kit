# Live Exposure Waveform V2 (`maximapple.waveform-v2`)

> **Status: OFFLINE-EMULATED ONLY — not yet tested on physical hardware.**

Strictly **RAM-only** `alext/1` Core API 4 extension staging the verified Waveform V2 coprocessor (`cpapp-b.bin`) payloads and ARM MMU unlock stubs into disjoint pure-zero caves, paired with read-only stock guards on all 5 CP hooks and all 5 AP (`appFw.so`) hooks. Zero flash writes, zero `/setting` writes, zero `Backup.bin` edits, zero UXC edits. Cold boot (battery pull) restores stock memory completely.

- **Spaces:** `cp` (`cpapp-b.bin`) for pure-zero cave staging + hook guards; `app` (`appFw.so`) for read-only hook guards
- **Core API:** `4` (`core_api_min: 4`)
- **Class:** `code` (Developer mode only; stages executable CP code)
- **When:** `["session", "wake"]` (re-applied on wake because the coprocessor restarts from stock)
- **Routes:** `["card", "ram"]` (neither route performs any flash writes)

- **Conflicts:** `maximapple.hdmi32`, `maximapple.hfr-fallback`, `maximapple.desqueeze-af`, `maximapple.lcd-display-cal`, `maximapple.hdmi-raw-unlock`, `maximapple.ddxbase` (symmetric extension-level conflicts covering shared CP `.text` RX tails on `ZV-E1`, `ILCE-6700`, `ILME-FX3`, `ILME-FX3A`, `ILME-FX30`, and `ddxcopy` overlap on `ILCE-6700` `0xc12d80..0xc12ef4`; `ILCE-7RM5` `4.00` resolved to **`0` B overlap** in `v1.1.1`).

## Covered targets (14/16 bodies — `OFFLINE-EMULATED ONLY`)

| Model | Firmware | `/version.txt` | Binary SHA-256 (16) | Staged CP Writes & Guards | Source | Status |
|---|---|---|---|---|---|---|
| `ILCE-7M4` | `6.02` | `30181_18.2026041801` | `cpapp-b.bin` `7b9b137d696e5972`, `appFw.so` `1e1b9202eaa69198` | `wfm2_a7iv_cp_v1`: 7g + 2w (`0x108f40` 96 B, `0xba4000` 2,968 B); `wfm2_a7iv_ap_guard_v1`: 5g | `a7iv-open-gate-test@68874e6` | `emulated` |
| `ILCE-7RM5` | `4.00` | `31180_08.2025103103` | `cpapp-b.bin` `3269bf6242633979`, `appFw.so` `41bd8f4cda1f44c7` | `wfm2_a7rv_cp_tramp_v1`: tramp `408/1,328 B` @ `0xbef3c0` + payload `2,872 B` @ `0xcc0000` (RW `0x126000`); `wfm2_a7rv_ap_guard_v1`: 5g | `v1.1.1` trampoline (`10/10` Unicorn Thumb-2 PASS, `0 B` overlap across 39 exts) | `emulated` |
| `ILCE-7CM2` | `2.01` | `32014_05.2025101101` | `cpapp-b.bin` `f5a477588698ef96`, `appFw.so` `2ea02f7ecbc5bb91` | Default (`a7cii-trampoline=off`): `wfm2_a7cii_cp_v1` 7g + 2w (`0xc2fa00` 96 B, `0xd02000` 2,868 B). Opt-in (`a7cii-trampoline=on`): `wfm2_a7cii_cp_tramp_v1` 9g + 2w (`0xc2fb00` 408 B, `0xd02000` 2,868 B). Always: `wfm2_a7cii_ap_guard_v1`: 5g | `a7cii-open-gate-test@760c15c` + opt-in `waveform2_a7cii_tramp_v1` | `emulated` |
| `ZV-E1` | `2.02` | `32000_08.2025101101` | `cpapp-b.bin` `8e1ee4c48ee1c94c`, `appFw.so` `88146fa5f5844b45` | Opt-in CP trampoline `wfm2_zve1_cp_tramp_v1`: 9g + 2w (`0xc0fc98` 408/496 B HW `XN=0` tail, `0xcda000` 2,850 B); `wfm2_zve1_ap_guard_v1`: 6g (incl. `0x3bb7d1c` & exact 64 B relay cave `0x4afa880..0x4afa8c0`). Paired LCD-only PIC AP overlay `resources/wfm2_ap_ram_zve1.bin` (`12,424 B`, `26/26` dual-ASLR Unicorn AArch64 PASS) | Wave 25C + Wave 28A (`src/zve1_ap/`) | `emulated` |
| `ILCE-7CR` | `2.01` | `32013_05.2025101101` | *(CP-only opt-in)* | `wfm2_a7cr_cp_tramp_v1`: tramp `408/1,584 B` @ `0xc2f680`, payload `2,852 B` @ `0xd06000` (RW `0x118800`); 5 AP guards | Wave 28D (`13/13` Unicorn Thumb-2 PASS) | `emulated` |
| `ILCE-7SM3` | `5.01` | `39183_16.2026041504` | *(CP-only opt-in, Gen1)* | `wfm2_a7s3_cp_tramp_v1`: tramp `408/2,328 B` @ `0xae3078`, payload `2,844 B` @ `0xf1b000` (RW `0x118300`); 2 AP guards | Wave 28D (`13/13` Unicorn Thumb-2 PASS) | `emulated` |
| `ILME-FX3` | `7.02` | `39180_21.2025122503` | *(CP-only opt-in, Gen1)* | `wfm2_fx3_cp_tramp_v1`: tramp `408/432 B` @ `0xacaa90`, payload `2,844 B` @ `0xef3000` (RW `0x116600`); 1 AP guard | Wave 28D (`13/13` Unicorn Thumb-2 PASS) | `emulated` |
| `ILME-FX3A` | `2.02` | `39181_05.2025122504` | *(CP-only opt-in, Gen1)* | `wfm2_fx3a_cp_tramp_v1`: tramp `408/624 B` @ `0xacaa90`, payload `2,844 B` @ `0xef3000` (RW `0x116600`); 1 AP guard | Wave 28D (`13/13` Unicorn Thumb-2 PASS) | `emulated` |
| `ILCE-6700` | `2.00` | `32001_06.2025052401` | *(CP-only opt-in)* | `wfm2_a6700_cp_tramp_v1`: tramp `408/456 B` @ `0xc12d68`, payload `2,844 B` @ `0xcdd000` (RW `0x118800`); 1 AP guard | Wave 28D (`13/13` Unicorn Thumb-2 PASS) | `emulated` |
| `ILME-FX30` | `6.01` | `31182_15.2025122501` | *(CP-only opt-in)* | `wfm2_fx30_cp_tramp_v1`: tramp `408/424 B` @ `0xb798e0`, payload `2,844 B` @ `0xc26000` (RW `0x116600`); 0 AP guards (pending AP audit) | Wave 28D (`10/10` Unicorn Thumb-2 PASS, disjoint FX30 tail) | `emulated` |
| `ILME-FX2` | `1.01` | `45002_02.2025101101` | *(CP-only opt-in)* | `wfm2_fx2_cp_tramp_v1`: tramp `408/1,584 B` @ `0xccc6d0`, payload `2,848 B` @ `0xd9d000` (RW `0x113000`); 2 AP guards | Wave 28D (`13/13` Unicorn Thumb-2 PASS) | `emulated` |
| `ILCE-1M2` | `4.00` | `34023_06.2025100701` | `cpapp-b.bin` `96b41427958c1b41`, `appFw.so` `d04cc70b41382a14` | `wfm2_a1m2_cp_tramp_v1`: tramp `408/928 B` @ `0xcc80d0`, payload `2,864 B` @ `0xcfe000` (RW `0x118800`, flag `0x118ff0`); `wfm2_a1m2_ap_guard_v1`: 8g (incl. `0x3d4eb2c`, `0x3d48978`, 80 B relay cave `0x4d0d8b0..0x4d0d900`). Paired LCD+EVF PIC AP overlay `resources/wfm2_ap_ram_a1m2.bin` (`12,424 B` + `2,752 B` bss, `30/30` dual-ASLR Unicorn AArch64 PASS) | CP `13/13` Thumb-2 + `src/ap_hooks/` (`30/30` AArch64) | `emulated` |
| `ZV-E10M2` | `1.02` | `33002_03.2025101101` | `cpapp-b.bin` `99a1d5ac2f1c873c`, `appFw.so` `bf000e13f33109cf` | `wfm2_e10m2_cp_tramp_v1`: tramp `408/1,616 B` @ `0xbc36b0`, payload `2,868 B` @ `0xc75000` (RW `0x116600`, flag `0x116df0`); `wfm2_e10m2_ap_guard_v1`: 6g (incl. `0x3884ab4`, 64 B relay cave `0x46374d0..0x4637510`). Paired LCD-only PIC AP overlay `resources/wfm2_ap_ram_zve10m2.bin` (`12,424 B` + `2,752 B` bss, `26/26` dual-ASLR Unicorn AArch64 PASS) | CP `13/13` Thumb-2 + `src/ap_hooks/` (`26/26` AArch64) | `emulated` |
| `ILCE-9M3` | `4.00` | `32005_07.2025101101` | `cpapp-b.bin` `5da0e9124aa927f2`, `appFw.so` `81a40044a4a2f5ec` | `wfm2_a9m3_cp_tramp_v1`: tramp `408/992 B` @ `0xccba20`, payload `2,864 B` @ `0xd01000` (RW `0x118800`, flag `0x118ff0`); `wfm2_a9m3_ap_guard_v1`: 8g (incl. `0x3ab10cc`, `0x3aab2f8`, 80 B relay cave `0x4978d80..0x4978dd0`). Paired LCD+EVF PIC AP overlay `resources/wfm2_ap_ram_a9m3.bin` (`12,424 B` + `2,752 B` bss, `30/30` dual-ASLR Unicorn AArch64 PASS) | CP `13/13` Thumb-2 + `src/ap_hooks/` (`30/30` AArch64) | `emulated` |

> **Wave 28D / CP-only cross-port note:** The 7 remaining cross-port bodies (`ILCE-7CR`, `ILCE-7SM3`, `ILME-FX3`, `ILME-FX3A`, `ILCE-6700`, `ILME-FX30`, `ILME-FX2`) are **CP-only opt-in (`OFFLINE-EMULATED ONLY — not yet tested on physical hardware`)** with guarded hooks; AP hooks/overlays are pending for those 7 bodies. `ILCE-1M2 4.00`, `ILCE-9M3 4.00` (dual LCD+EVF), and `ZV-E10M2 1.02` (LCD-only) now include deterministic PIC AP overlays, pure-zero `PH[0]` relay caves, and read-only AP hook/row guards (`86/86` dual-ASLR Unicorn AArch64 PASS, `11/11` PLTs verified each, 0 write overlaps); runtime AP mapping and relay activation remain untested on physical hardware and static `alext/1` keeps all AP/CP hooks guarded. On `ILME-FX2 1.01`, confirm RW `0x113000..0x114000` stays unused on hardware before arming. On `ILCE-1M2 4.00`, `ZV-E10M2 1.02`, and `ILCE-9M3 4.00`, confirm RW pages `0x118000` (`0x118800`, flag `0x118ff0`), `0x116000` (`0x116600`, flag `0x116df0`), and `0x118000` (`0x118800`, flag `0x118ff0`) respectively stay unused on hardware before arming. On `ZV-E1 2.02`, `wfm2_zve1_ap_guard_v1` guards `0x3bb7d1c` (4 B) which overlaps `maximapple.histogram-level-overlay`'s write at `0x3bb7d1f` (read-only guard vs write, not a write collision). Sources live under `src/zve1_ap/` (Wave 28A), `src/crossport/` (Wave 28D), and `src/ap_hooks/` (`ILCE-1M2`, `ILCE-9M3`, `ZV-E10M2` AP hooks/overlays).

### Why hooks are guarded (not armed) in static `alext/1`

Static `alext/1` Core API 4 records perform verified byte writes and guards only; they cannot invoke a runtime stub on the coprocessor or `mmap` an unmapped ELF gap inside `appFw.so`:

1. **CP `XN=1 -> XN=0` transition required before arming CP hooks:**
   - `ILCE-7M4 6.02`: `0x00ba4000..0x00ba5000` requires executing `wfm2_cp_mmu_unlock_stub` at `0x00108f40` (early boot RWX page, `mmu_ctx=0x0147a2a8`, `mmu_map=0x005821c8`) to clear `XN=1 -> XN=0` and invalidate I-cache/BTB before the 5 CP hooks (`0x2b402a`, `0xaa8a96`, `0x62bca2`, `0x1a8ce6`, `0x425efa`) branch there.
   - `ILCE-7RM5 4.00` (`v1.1.1`): relocated to the opt-in `.text` RX (`XN=0`) one-shot `mmu_map` trampoline (`wfm2_cp_tramp_a7rv.bin`, `408 B` @ `0x00bef3c0..0x00bef558`, `16 B` guard @ `0x00bef558..0x00bef568`, `+920 B` spare) + `2,872 B` payload (`wfm2_cp_ram_a7rv.bin`) @ `0x00cc0000..0x00cc0b38` (RW state `0x00126000`, unlock flag `0x001267f0`; `10/10` Unicorn Thumb-2 PASS, **`0 B` overlap** across guards + writes vs `maximapple.ddxbase` `1.1.1`, `hdmi32`/`hdmi32_pro`, and `lcd-display-cal`). The 5 CP hooks (`0x2ee810`, `0xb8705a`, `0x6a47ec`, `0x1b319e`, `0x496022`) remain guarded pending runtime AP mapping/relay initialization. **Note:** On `ILCE-6700 2.00` (`0xc12d80..0xc12ef4`), this unarmed experimental target still overlaps `maximapple.ddxbase`'s bundled `ddxcopy` routine in the tight `.text` `XN=0` tail cave; do not combine both on `ILCE-6700`.
   - `ILCE-7CM2 2.01`: `0x00d02000..0x00d03000` requires executing an unlock stub before the 5 CP hooks (`0x30398c`, `0xbc7544`, `0x6d242a`, `0x1b8106`, `0x4b3ac6`) branch there. By default (`a7cii-trampoline=off`), stages the legacy 96 B `wfm2_cp_mmu_unlock_stub` at `0x00c2fa00` (`mmu_ctx=0x01a93d44`, `mmu_map=0x0061a81c`). With the opt-in switch `a7cii-trampoline=on` (`OFFLINE-EMULATED ONLY`), stages the 408 B `.text` RX (`XN=0`) one-shot `mmu_map` trampoline + 4 RX gate stubs (`wfm2_cp_tramp_a7cii.bin`, source `src/wfm2_cp_tramp_a7cii.S`) at `0x00c2fb00..0x00c2fc98` (616 B headroom inside `0x00c2fb00..0x00c2ff00`; atomic `ldrex`/`strex` claim on flag word `0x00118ff0`, task-context `notify` only, fail-closed sentinel `3`). In static `alext/1`, all 5 CP hooks remain guarded (not armed).
   - Arming those branches statically without running the stub first would fault on CP.
2. **AP runtime mapping & `g_wfm2_ap_env` initialization:**
   - The position-independent AP payload `wfm2_ap_ram.bin` (12,424 B + 2,752 B `.bss`, SHA-256 `a4eb2e6e6d9f42423e24a0356e74f5f21f8a8bc03010b8ec54cd414b0815bcbb`; `ILCE-7CM2`: 12,440 B + 2,752 B `.bss`, SHA-256 `e3cc59419128cffeaf6e49907954920c6d3683ee7f95d7da14e5f05dbca308d3`) must be mapped RWX (or W^X) at runtime, populated with ASLR-resolved `g_wfm2_ap_env` pointers (11 PLTs, `direction_ptr`, `mapping_ptr`, `native_setup_cont`, `native_update_cont`), and reached via 5×16 B indirect relays (`ldr x16; br x16; .quad target`).
   - On `ILCE-7M4 6.02`, the relay + body region (`0x050bc000..0x050bc050` relays, `0x050bd000..0x050c1000` body) sits inside the **unmapped 64 KB ELF gap** `[0x050bc000..0x050cc000)` between `appFw.so` `PT_LOAD[0]` and `PT_LOAD[1]`, which static `appFw.so` writes cannot map.
   - On `ILCE-7RM5 4.00`, the 5×16 B relays sit in the pure-zero `PT_LOAD[0]` RX page tail (`0x0500fbc0..0x0500fc10`, past `filesz=0x500fbb7`), targeting the runtime-mapped `wfm2_ap_ram` entry vector.
   - On `ILCE-7CM2 2.01`, the 5×16 B relays sit in the pure-zero `PT_LOAD[0]` RX page tail (`0x051a6d80..0x051a6dd0`), targeting the runtime-mapped `wfm2_ap_ram` entry vector.
   - Full end-to-end RAM-only activation (including AP mapping, `env` setup, and relays) is shipped as the live USB `libJit_*_wfm2_{apply,putback}.so` helpers in the source repositories (`a7iv-open-gate-test@68874e6`, `a7rv-open-gate-test@ffbb1f2`, and `a7cii-open-gate-test@760c15c`).

## Honest caveats

- **(a) No UI menu row:** UXC string and `.rela.dyn` menu-table edits are intentionally skipped (`uxc_edits: 0`, `setting_writes: 0`).
- **(b) CP `XN=1 -> XN=0` live execution untested on physical hardware:** On `ILCE-7M4 6.02` and `ILCE-7CM2 2.01`, the ARM Cortex-A9 `mmu_map` transition and `ICIALLU`/`BPIALL`/`dsb sy`/`isb sy` sequence are offline-emulated only (Unicorn ARM32/Thumb-2 + AArch64; on `ILCE-7CM2 2.01` `waveform2_a7cii_tramp_v1` also passed 9/9 trampoline Unicorn tests, while live `ctx+0x214` 4-TTB mirroring and `DCIMVAC` coherence against DRAM-written `0x00d02000` remain untested on real hardware). On `ILCE-7RM5 4.00`, `0x00bef3c0..0x00befef0` is already native `.text` RX (`XN=0`), so no `XN` unlock is needed — still offline-emulated only (24/24 Unicorn).
- **(c) `ILCE-7RM5 4.00` LCD/EVF table reversal:** On `ILCE-7RM5 4.00`, LCD uses the 5-column table (`x1 == 30`, `0x2146210`) and EVF uses the 8-column table (`w1 == 5`, `0x2156e64`) — reversed relative to `ILCE-7M4 6.02`.
- **(d) `ZV-E1 2.02` — Opt-in CP staged (`OFFLINE-EMULATED ONLY`), AP hooks guarded:**
  - All 5 formerly missing `zve1_202` symbols are now proven (`OPD_SCALE_B2C_VA = 0x0201aa56`, `OPD_CTRL_CUR_COMPLETED_OFF = 0x1c8`, `VFX_HIST_DONE_CB_VA = 0x019c1b10`, `orient_rx` free-msg `0x004a75bb`, `lcd_disp` `0x021d652c`).
  - Declares symmetric `conflicts: ["maximapple.hdmi32", "maximapple.hfr-fallback"]` so the real-HW Wave 16 verified `XN=0` `.text` RX tail (`0x00c0fc98..0x00c0fe88`, `496 B`) is free for `wfm2_cp_tramp_zve1.bin` (`408/496 B`, `+88 B` spare, `0 B` overlap vs `lcd-display-cal` @ `0xc0fe88` and `ddxbase` @ `0xc0ff30`). Payload `wfm2_cp_ram_zve1.bin` (`2,850 B`) stages at `0x00cda000`.
  - **`10/10` Unicorn ARMv7-A Thumb-2 PASS**, exact `apply -> putback` SHA-256. **AP hooks (`0x33cf744`, `0x195fd34`, `0x195fe0c`, `0x21d652c`) remain guarded pending LCD-only `wfm2_ap_ram.bin` port.**

## Required `inputs.coprocessor.windows` (64-byte aligned)

Add these windows to each body's `platform.json` (**not modified by this extension**) before enabling `space: "cp"` writes on that body:

| Model | Firmware | Required for staged `alext/1` writes (`[lo, hi)`) | Additional windows for full runtime CP (hooks + RW state) |
|---|---|---|---|
| `ILCE-7M4` | `6.02` | `0x108f40..0x108fc0` (128 B), `0xba4000..0xba4bc0` (3,008 B) | `0x1178c0..0x117f00` (1,600 B RW), `0x1a8cc0..0x1a8d00` (64 B), `0x2b4000..0x2b4040` (64 B), `0x425ec0..0x425f00` (64 B), `0x62bc80..0x62bcc0` (64 B), `0xaa8a80..0xaa8ac0` (64 B) |
| `ILCE-7RM5` | `4.00` | `0xbef3c0..0xbeff00` (2,880 B) | `0x126000..0x127000` (4,096 B RW), `0x1b3180..0x1b31c0` (64 B), `0x2ee800..0x2ee840` (64 B), `0x496000..0x496040` (64 B), `0x6a47c0..0x6a4800` (64 B), `0xb87040..0xb87080` (64 B) |
| `ILCE-7CM2` | `2.01` | Default: `0xc2fa00..0xc2fa80` (128 B), `0xd02000..0xd02b40` (2,880 B); Opt-in trampoline: `0xc2fb00..0xc2fcc0` (448 B), `0x118fc0..0x119000` (64 B), `0xd02000..0xd02b40` (2,880 B) | `0x118800..0x119800` (4,096 B RW), `0x1b8100..0x1b8140` (64 B), `0x303980..0x3039c0` (64 B), `0x4b3ac0..0x4b3b00` (64 B), `0x6d2400..0x6d2440` (64 B), `0xbc7540..0xbc7580` (64 B) |

Note: `ILCE-7RM5 4.00` and `ILCE-7CM2 2.01` currently have `coprocessor: null` in `catalogue/cameras/*/platform.json` pending camera-side `app.pid`, `card_driver_markers`, and coprocessor confirmation.

## Zero-overlap verification

- **`ILCE-7M4 6.02`:** 0 bytes overlap with `hdmi32` / `hdmi32_pro`, `ddxbase_a7iv_cave_v1`, `desqueeze_af`, `ibisroll_a7iv_v1`, `lensaf`, `lut3d_a7iv_cp_v1`, `lut3d_a7iv_v1`, `lcdcycle_v7`, `cineei`, `shutterangle3_a7iv_v1`, `camid`, `aspect-markers`, `ntsc30-hevc`, and all existing `ILCE-7M4/6.02/platform.json` windows.
- **`ILCE-7RM5 4.00`:** **0 bytes overlap** with `maximapple.hdmi32` (`hdmi32` `0xbef200..0xbef230` and `hdmi32_pro` `0xbef240..0xbef334`, incl. trailing 16 B zero guard `0xbef334..0xbef344` and DMA line `0xbef300..0xbef340`), `hearts_ace_aux_veneers` (`0xbef1e0..0xbef220`), `desqueeze_af_a7r5`, `lcdfill_a7r5_v1`, `aspect_markers_a7rv`, `nrmenu_a7r5_v1`, `ceiiso_a7r5_v1`, `ibis-roll-lock`, `lens-af`, and `arri-red-curves`. **Overlaps `maximapple.ddxbase`'s bundled `ddxcopy_a7r5` (`0xbefd00..0xbeff04`)** — declared in `conflicts`. The former `conflicts: ["maximapple.hdmi32"]` entry has been **dropped**.
- **`ILCE-7CM2 2.01`:** 0 bytes overlap (both default stub `0xc2fa00..0xc2fa78` and opt-in trampoline `0xc2fb00..0xc2fc98`) with `hdmi32_pro_c2_v1`, `desqueeze_af_c2`, `ddxbase_c2_v1`, `desqueeze_af_act`, `desqueeze_af_trk`, and all sibling `pr_c` `cp` writes.

## Resources

- `resources/wfm2_cp_mmu_stub_a7iv.bin` — 96 B, SHA-256 `e416d466785112be591d435a6b9380d35878e2025482bec6bb2b80fe46d0317a`
- `resources/wfm2_cp_ram_a7iv.bin` — 2,968 B, SHA-256 `26ff5e7afe5692f7ca94fc2099fb4a1e276fb9b1c5e7b8d9f1e9e18b5d196056`
- `resources/wfm2_cp_ram_a7rv.bin` — 2,864 B, SHA-256 `76b9e3c5f0b9f3eaf703ef4dc0fd3c7da6566078cda698c3e752537961abe478` (relocated to `0x00bef3c0..0x00befef0`; no MMU unlock stub needed; 0 B overlap with `hdmi32`/`hdmi32_pro`/`ddxbase`)
- `resources/wfm2_cp_mmu_stub_a7cii.bin` — 96 B, SHA-256 `20b43fa6ed93bb73f8d0dbf46e076e6451d5fc4fc9d66d9b3663b352c21e0c43` (default `a7cii-trampoline=off`)
- `resources/wfm2_cp_tramp_a7cii.bin` — 408 B, SHA-256 `c46579e4be3969d9f3aec1800c5c1ae875b0019ba9132ea9bef1f8fae357bdd8` (opt-in `a7cii-trampoline=on`; source `src/wfm2_cp_tramp_a7cii.S`)
- `resources/wfm2_cp_ram_a7cii.bin` — 2,868 B, SHA-256 `878c470a99e098326204be49ca8fb855fd1be7081f72cd8879ad95c6279c116c`
- `resources/wfm2_cp_tramp_zve1.bin` — 408 B, SHA-256 `335d96a601e2133f829a895f5e7336e6265ceac9143a4e204df77e9659315b87` (opt-in `ZV-E1 2.02` CP trampoline; source `src/wfm2_cp_tramp_zve1.S`)
- `resources/wfm2_cp_ram_zve1.bin` — 2,850 B, SHA-256 `5e090632a300be358806d40589c944c208b9b3c5880277f56e2f45f34a2fc65a` (source `src/wfm2_cp_ram_zve1.c`, `src/wfm2_cp_ram_hooks_zve1.S`)
- `resources/wfm2_cp_tramp_a1m2.bin` — 408 B, SHA-256 `80b585654b60bb06614da0628e0a0de02f4c7615afbc93f4fdfdda23ea756e9d` (opt-in `ILCE-1M2 4.00` CP trampoline @ `0xcc80d0..0xcc8268`)
- `resources/wfm2_cp_ram_a1m2.bin` — 2,864 B, SHA-256 `6a125d8a2fecd0704cfd9ca29bba6bc3716519e805be48474596a9fd47a580ae` (`ILCE-1M2 4.00` CP payload @ `0xcfe000..0xcfeb30`)
- `resources/wfm2_cp_tramp_zve10m2.bin` — 408 B, SHA-256 `655515456b18105da73d3f6f91cf5d039c25ef38e64594f96ccd31fc2de389b6` (opt-in `ZV-E10M2 1.02` CP trampoline @ `0xbc36b0..0xbc3848`)
- `resources/wfm2_cp_ram_zve10m2.bin` — 2,868 B, SHA-256 `aa0452e8053e139d9672ff902bb4516f60efd2135a6e1589e93edccf7e68d56a` (`ZV-E10M2 1.02` CP payload @ `0xc75000..0xc75b34`)
- `resources/wfm2_cp_tramp_a9m3.bin` — 408 B, SHA-256 `5466baa8aad31247ce220a31d251b3608d2200aca47069490b5b2dede4557656` (opt-in `ILCE-9M3 4.00` CP trampoline @ `0xccba20..0xccbbb8`)
- `resources/wfm2_cp_ram_a9m3.bin` — 2,864 B, SHA-256 `5b38182d60ff0f9753cf704e2db20949a487ddd0300344de85d888e66b97f9c4` (`ILCE-9M3 4.00` CP payload @ `0xd01000..0xd01b30`)
- `resources/wfm2_ap_ram_a1m2.bin` — 12,424 B (+ 2,752 B bss), SHA-256 `562aa5c62472fd7cc3130fe473d8dea0d41fd139a36c2e25b69acd860049006f` (`ILCE-1M2 4.00` LCD+EVF PIC AP overlay; 5×16 B relays @ `0x04d0d8b0..0x04d0d900`; source `src/ap_hooks/`)
- `resources/wfm2_ap_ram_a9m3.bin` — 12,424 B (+ 2,752 B bss), SHA-256 `562aa5c62472fd7cc3130fe473d8dea0d41fd139a36c2e25b69acd860049006f` (`ILCE-9M3 4.00` LCD+EVF PIC AP overlay; 5×16 B relays @ `0x04978d80..0x04978dd0`; source `src/ap_hooks/`)
- `resources/wfm2_ap_ram_zve10m2.bin` — 12,424 B (+ 2,752 B bss), SHA-256 `85a6c379af2e2f7c7931957d77c8f5c27f707a9e053e7cfc5b7223a12b0e8b1b` (`ZV-E10M2 1.02` LCD-only PIC AP overlay; 4×16 B relays @ `0x046374d0..0x04637510`; source `src/ap_hooks/`)

## How to rebuild / re-check

```sh
node tools/alext/alext.mjs check extensions/maximapple.waveform-v2
node tools/alext/alext.mjs build extensions/maximapple.waveform-v2 --route ram --target ILCE-7M4@6.02 -o /tmp/waveform_v2_a7iv.json
node tools/alext/alext.mjs build extensions/maximapple.waveform-v2 --route ram --target ILCE-7RM5@4.00 -o /tmp/waveform_v2_a7rv.json
node tools/alext/alext.mjs build extensions/maximapple.waveform-v2 --route ram --target ILCE-7CM2@2.01 -o /tmp/waveform_v2_a7cii.json
node tools/alext/alext.mjs build extensions/maximapple.waveform-v2 --route ram --target ILCE-7CM2@2.01 --set maximapple.waveform-v2:a7cii-trampoline=on -o /tmp/waveform_v2_a7cii_tramp.json
```

## Credit and licence

Copyright (C) 2026 Maximapple. Based on Arcane Lantern's `cpapp-b.bin` patching framework and `alext/1` format, Erlla Method 20 (`ILCE-7M4 6.02/6.39`), and Hearts-Ace's `waveform-display-v2` (`ILCE-7RM5 4.00`). GPL-3.0-only; see `LICENSE`.

### ILCE-7M4 6.02 relocation

The 96-byte position-independent ARM32 MMU stub was relocated from early-boot `.bss` (`0x108f40`) into the pure-zero `.text` RX tail at `cp@0xb10e60..0xb10ec0` (`< XN_LIMIT 0xb11000`, margin before `ddxbase@0xb10f30`).

## Credits

Built for the [Arcane Lantern Patch Kit](https://github.com/ArcaneLantern/arcane-lantern-patch-kit) and the [Arcane Lantern](https://github.com/ArcaneLantern) camera research community.
