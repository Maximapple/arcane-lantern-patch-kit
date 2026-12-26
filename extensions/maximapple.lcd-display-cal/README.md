# LCD Display Color Calibration (RAM-only) — `maximapple.lcd-display-cal` `0.3.0`

Pure RAM-only, LCD-only (`r4 == 0`) VPH P1 post-blend RGB Gain, MTX2, and Gamma hooks inside `cpapp-b.bin` (`core_api: 4`) covering **16/16** BIONZ XR bodies. EVF (`r4 != 0`) stays 100% stock; zero `/setting/dcal.bin` writes; zero `CMD 0x4000` RPC; zero BSS state.

## Status & Verification

**`OFFLINE-EMULATED ONLY`** — not yet tested on physical hardware.
- Compact Thumb-2 stub: **`132 B`** (`108 B` code + `24 B` inline config, `0 B` BSS).
- **16/16** bodies, **`66` BL hooks**, **`336/336` Unicorn ARMv7-A Thumb-2 tests PASS** (3 presets × 7 checks per body, `SP` invariance, Capstone BL decode, exact apply→putback SHA-256 across all 48 preset builds).

## Conflicts

`maximapple.lcd-display-cal` declares `conflicts: ["maximapple.hdmi32", "maximapple.hfr-fallback", "maximapple.waveform-v2"]` because two bodies have genuinely saturated CP `.text` RX tails:

- **`ILCE-7M4 6.02`** (`0x00b10e5c..0x00b11000`, `420 B` total): `hdmi32_pro` (`192 B` / `212 B` in-tail w/ guards) + `hfr_cp_a7iv` (`210 B`) + `lcd-display-cal` (`132 B`) + `ddxbase_a7iv` (`156 B` / `188 B` w/ guards) = `690 B` W / `742 B` W+G (`+270 B` W / `+322 B` W+G deficit). Disjoint from `ddxbase` (`76 B` clear).
- **`ILCE-6700 2.00`** (`0x00c12d68..0x00c13000`, `664 B` total): `hdmi32_pro` (`184 B` / `216 B`) + `hfr_cp_a6700` (`224 B`) + `lcd-display-cal` (`132 B`) + `desqueeze-af` (`164 B` / `196 B`) + `ddxbase_a6700` (`168 B` / `200 B`) = `872 B` W / `968 B` W+G without `waveform-v2` (`1,280 B` W / `1,392 B` W+G with `waveform-v2`). Disjoint from `ddxbase` (`280 B` clear) and `desqueeze-af` (`96 B` clear).
- **`ZV-E1 2.02`** (`0x00c0fc98..0x00c10000`, `872 B` total): `lcd-display-cal` (`0x00c0fe88..0x00c0ff0c`) is disjoint from `hdmi32_pro`, `hfr_cp_zv`, `ddxbase_zv`, and `waveform-v2`, though the tail is saturated when `waveform-v2` (`408 B` / `424 B`) is combined with `hdmi32_pro` or `hfr_cp_zv` (`1,164 B` W / `1,244 B` W+G vs `872 B`).
- **`ILCE-1 4.00`** (`0x00b11f40..0x00b11fc4`, `132 B`) and **`ILME-FX30 6.01`** (`0x00b79c20..0x00b79ca4`, `132 B`) were relocated to be strictly disjoint from every sibling CP target (including `hdmi32`, `ddxbase`, `waveform-v2`, `desqueeze-af`, and `hfr-fallback`).
- All 14 other bodies have zero CP cave overlap with any sibling `pr_c` extension. Because `alext/1` `conflicts` is extension-level, declaring it blocks co-installation across all 16 bodies until per-target conflicts exist.

## Presets

- `warm-d65` (default): `R=133/128, G=128/128, B=120/128`, identity MTX2, `gamma=1024/1024`.
- `cool-d75`: `R=122/128, G=128/128, B=134/128`, identity MTX2, `gamma=1024/1024`.
- `neutral`: `R=G=B=128/128`, identity MTX2, `gamma=1024/1024` (1.0x passthrough check).

## How the Places Were Found

Per-body `phys_map`, VPH P1 writers (`GAIN`, `MTX2`, `GAMMA`), and callers (`r4 == logical_disp`) were verified directly from each body's `cpapp-b.bin`. All `.text` tail caves were verified pure-zero and `XN=0` (`0` aligned word references on 15/16 bodies; `ZV-E1 2.02` retains its HW-verified `XN=0` `0x00c0fe88` cave).

## Caveats

Hardware confirmation of `phys_ch` for LCD vs EVF (`r4 == 0`) is still recommended using the `neutral` preset before relying on non-identity presets on camera.

## Not known / Limits

- Status labels reflect actual testing: targets marked `emulated` are **offline-emulated / statically checked only** and have not been run on physical camera hardware.
- Behavior across firmware versions other than the pinned target versions is unknown.

## Credits

Built for the [Arcane Lantern Patch Kit](https://github.com/ArcaneLantern/arcane-lantern-patch-kit) and the [Arcane Lantern](https://github.com/ArcaneLantern) camera research community.
