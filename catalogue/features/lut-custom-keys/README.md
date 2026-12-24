# LUT custom keys (Movie/Playback)

Unlocks **Display LUT Switch** (Movie and Playback) and **Select LUT** (Movie only) in Sony's `Custom Key/Dial Set` table (`is_valid_custom_key_setting_select_function_item`) inside `appFw.so`.

**How to use it:** Open Custom Key/Dial Set in Movie or Playback mode: Display LUT Switch is now selectable for both Movie and Playback, and Select LUT is selectable for Movie. Still-mode flags stay 0 (native). On stock User-LUT bodies, verify on your camera that the key path uses these legacy menu IDs.

## What it changes

Writes 8 flag bytes in `appFw.so`'s Custom Key table column (`dcol = ncols - 1`), with zero code slots and zero flash writes:

- **Select LUT** (`select_col_va`): sets Movie `mtype` 14, 15 (`+6`, 2 B) and 19 (`+11`, 1 B) from `0x00` to `0x01`. Leaves Still (`+0..+5`), gap (`+8..+10`), and Playback (`+12..+13`) at `0x00`.
- **Display LUT Switch** (`switch_col_va`): sets Movie `mtype` 14, 15 (`+6`, 2 B) and Movie 19 + Playback 20, 21 (`+11`, 3 B) from `0x00` to `0x01`. Leaves Still (`+0..+5`) and gap (`+8..+10`) at `0x00`.

Every untouched byte in both 14-byte columns and both 32-bit menu IDs is guarded as stock.

## Honest caveats

- **Still mode stays `0`:** `mtype 8..13` are intentionally untouched on all 15 bodies.
- **Stock User-LUT bodies** (`ILCE-6700`, `ILCE-7CM2`, `ILCE-7CR`, `ILME-FX2`, `ILME-FX3`, `ILME-FX3A`, `ILME-FX30`, `ZV-E1`, `ZV-E10M2`): static analysis confirms the table rows are disabled on `dcol`, but physical hardware testing has not yet confirmed whether newer User-LUT bodies route through these legacy menu IDs or a separate key path.
- **Not applicable:** `ILME-FX6 6.02` (cinema UI has no `ds_menu_custom_key_setting_function` table).
- **Non-upstream conflict note:** On `ILCE-7M4 6.02`, an external native-3D-LUT unlock extension that enables the same 8 flag bytes writes the exact same spans; do not stack both on one card.

## Covered bodies (15/16)

`ILCE-1 4.00`, `ILCE-1M2 4.00`, `ILCE-6700 2.00`, `ILCE-7CM2 2.01`, `ILCE-7CR 2.01`, `ILCE-7M4 6.02`, `ILCE-7RM5 4.00`, `ILCE-7SM3 5.01`, `ILCE-9M3 4.00`, `ILME-FX2 1.01`, `ILME-FX3 7.02`, `ILME-FX3A 2.02`, `ILME-FX30 6.01`, `ZV-E1 2.02`, `ZV-E10M2 1.02`.

## Status

- **OFFLINE-EMULATED ONLY — not yet tested on physical hardware.**
- Every place, guard, and round trip is checked against each body's unpacked `appFw.so` (`catalogue.py check --firmware-root`).
- Upstream `xcsilent/a7iv-video-extensions@2aea302` reported on-camera verification of the `ILCE-7M4 6.02` flag subset; this catalogue entry itself has not been run on a camera.

## Attribution

Packaged by **Maximapple** (`GPL-3.0-only`). Based on the RAM-only Custom Key/Dial Set subset of `xcsilent/a7iv-video-extensions` commit `2aea302` (`Apache-2.0`), excluding SSH / flash / `dat4` changes, and ported across all 15 applicable BIONZ XR firmwares.
