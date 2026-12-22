# LCD Display Color Calibration (RAM-only) — `maximapple.lcd-display-cal` `0.3.0`

Pure RAM-only, LCD-only (`r4 == 0`) VPH P1 post-blend RGB Gain, MTX2, and Gamma hooks inside `cpapp-b.bin` (`core_api: 4`) covering **16/16** BIONZ XR bodies. EVF (`r4 != 0`) stays 100% stock; zero `/setting/dcal.bin` writes; zero `CMD 0x4000` RPC; zero BSS state.

## Status & Verification

**`OFFLINE-EMULATED ONLY`** — not yet tested on physical hardware.
- Compact Thumb-2 stub: **`132 B`** (`108 B` code + `24 B` inline config, `0 B` BSS).
- **16/16** bodies, **`66` BL hooks**, **`336/336` Unicorn ARMv7-A Thumb-2 tests PASS** (3 presets × 7 checks per body, `SP` invariance, Capstone BL decode, exact apply→putback SHA-256 across all 48 preset builds).

## Conflicts

`maximapple.lcd-display-cal` declares `conflicts: ["maximapple.hdmi32"]` because `ILCE-7M4 6.02` (`0x00b10e60..0x00b10ee4`, `132/192 B`) and `ILCE-6700 2.00` (`0x00c12d78..0x00c12dfc`, `132/184 B`) share the `.text` RX tail region used by `hdmi32_pro` (`osd=true`).

- **Zero overlap** with `maximapple.ddxbase` on any body (`76 B` clear on `ILCE-7M4`, `280 B` clear on `ILCE-6700`).
- **Zero overlap** with `maximapple.desqueeze-af` on `ILCE-6700` (`96 B` clear).
- All 14 other bodies (`ILCE-7CM2`, `ILME-FX3`, `ZV-E1`, `ILCE-1`, `ILCE-1M2`, `ILCE-7CR`, `ILCE-7SM3`, `ILCE-9M3`, `ILME-FX2`, `ILME-FX30`, `ILME-FX3A`, `ILME-FX6`, `ZV-E10M2`, `ILCE-7RM5`) have zero overlap with any `pr_c` extension. Because `alext/1` `conflicts` is extension-level, declaring it blocks `hdmi32` + `lcd-display-cal` across all 16 bodies until per-target conflicts exist (recommended symmetric entry in `maximapple.hdmi32`).

## Presets

- `warm-d65` (default): `R=133/128, G=128/128, B=120/128`, identity MTX2, `gamma=1024/1024`.
- `cool-d75`: `R=122/128, G=128/128, B=134/128`, identity MTX2, `gamma=1024/1024`.
- `neutral`: `R=G=B=128/128`, identity MTX2, `gamma=1024/1024` (1.0x passthrough check).

## How the Places Were Found

Per-body `phys_map`, VPH P1 writers (`GAIN`, `MTX2`, `GAMMA`), and callers (`r4 == logical_disp`) were verified directly from each body's `cpapp-b.bin`. All `.text` tail caves were verified pure-zero and `XN=0` (`0` aligned word references on 15/16 bodies; `ZV-E1 2.02` retains its HW-verified `XN=0` `0x00c0fe88` cave).

## Caveats

Hardware confirmation of `phys_ch` for LCD vs EVF (`r4 == 0`) is still recommended using the `neutral` preset before relying on non-identity presets on camera.
