# LUT Custom Keys Unlock — `maximapple.lut-custom-keys`

> **Status: OFFLINE-EMULATED ONLY — not yet tested on physical hardware (except upstream `xcsilent/a7iv-video-extensions@2aea302` reported on-camera verification on `ILCE-7M4 6.02`).**

Strictly **RAM-only** `alext/1` extension that unlocks **Display LUT Switch** (Movie + Playback) and **Select LUT** (Movie only) in Sony's `Custom Key/Dial Set` table (`is_valid_custom_key_setting_select_function_item`) across **15/16** unpacked BIONZ XR firmwares:

- **Zero code-slot footprint** — only 8 flag bytes written inside each body's `appFw.so` Custom Key table (`0x01, 0x01, 0x01` for Movie `mtype` `14, 15, 19` on Select LUT; plus `0x01, 0x01` for Playback `mtype` `20, 21` on Display LUT Switch).
- **Still mode strictly native** — `mtype 8..13` stay `0x00`.
- **Zero flash writes, zero mounts, zero SSH / `/setting/updater/dat4` / `/dev/nflasha*` edits.**
- **Conflict (`extension.json` `"conflicts": ["maximapple.native-3dlut"]`):** On `ILCE-7M4 6.02`, `maximapple.native-3dlut` already includes the exact same 4 write spans (`0x3f44fa4..0x3f44fa6`, `0x3f44fa9..0x3f44faa`, `0x3f9e6d0..0x3f9e6d2`, `0x3f9e6d5..0x3f9e6d8` — 8 identical `00 -> 01` bytes). Mutual `conflicts` is declared; do not stack both on the same card.

## Scope & Honest Caveats (16 BIONZ XR Bodies)

| Status | Count | Bodies |
| --- | ---: | --- |
| **Applicable & Unicorn-verified (`dcol` unlocked, `Still=0`)** | **15** | `ILCE-1 4.00`, `ILCE-1M2 4.00`, `ILCE-6700 2.00`, `ILCE-7CM2 2.01`, `ILCE-7CR 2.01`, `ILCE-7M4 6.02`, `ILCE-7RM5 4.00`, `ILCE-7SM3 5.01`, `ILCE-9M3 4.00`, `ILME-FX2 1.01`, `ILME-FX3 7.02`, `ILME-FX3A 2.02`, `ILME-FX30 6.01`, `ZV-E1 2.02`, `ZV-E10M2 1.02` |
| **Already stock-enabled on `dcol`** | **0** | None (`dcol = ncols - 1` is `0x00 * 14` on all 15 non-FX6 firmwares) |
| **Not applicable** | **1** | `ILME-FX6 6.02` (cinema UI has no `ds_menu_custom_key_setting_function` table) |

**Important caveat for stock User-LUT bodies** (`ILME-FX3`, `ILME-FX3A`, `ILME-FX30`, `ILME-FX2`, `ILCE-6700`, `ILCE-7CM2`, `ILCE-7CR`, `ZV-E1`, `ZV-E10M2`): Static analysis confirms the `menu_col` global inside `appFw.so` has static initial value mapping to `dcol = ncols - 1` with zero in-binary writers, and body-specific rows (e.g., `FX3 7.02` `0x458`/`0x173`) are enabled on `dcol`. However, physical hardware testing has **not** yet been run to confirm whether the newer User-LUT bodies route through these legacy menu IDs or a separate key path.

## Covered Targets (15/16)

| Target | `col / ncols` | Lookup Fn VA | `Display LUT Switch` (`menu_id` @ `col_va`) | `Select LUT` (`menu_id` @ `col_va`) |
| --- | :---: | :---: | --- | --- |
| `ILCE-1 4.00` | `16 / 17` | `0x188c2c4` | `0x516` @ `0x3754aa4` | `0x1c6` @ `0x3719acc` |
| `ILCE-1M2 4.00` | `18 / 19` | `0x1a30d40` | `0x555` @ `0x3acd8f4` | `0x1dd` @ `0x3a88f5c` |
| `ILCE-6700 2.00` | `9 / 10` | `0x22d71d4` | `0x4bf` @ `0x3796bf2` | `0x19a` @ `0x37771fa` |
| `ILCE-7CM2 2.01` | `18 / 19` | `0x1b6e1c4` | `0x575` @ `0x3eadc9c` | `0x1e4` @ `0x3e5dc44` |
| `ILCE-7CR 2.01` | `18 / 19` | `0x1b6e2a4` | `0x575` @ `0x3eae18c` | `0x1e4` @ `0x3e5e134` |
| `ILCE-7M4 6.02` | `19 / 20` | `0x1c17b78` | `0x59c` @ `0x3f9e6ca` | `0x1f5` @ `0x3f44f9e` |
| `ILCE-7RM5 4.00` | `19 / 20` | `0x1bd8a2c` | `0x59c` @ `0x3f0a6da` | `0x1f5` @ `0x3eb0fae` |
| `ILCE-7SM3 5.01` | `19 / 20` | `0x1bd6958` | `0x59c` @ `0x3f1a692` | `0x1f5` @ `0x3ec0f66` |
| `ILCE-9M3 4.00` | `16 / 17` | `0x1c932f4` | `0x517` @ `0x3a18274` | `0x1c6` @ `0x39da9a0` |
| `ILME-FX2 1.01` | `18 / 19` | `0x1eac91c` | `0x576` @ `0x40c3b5c` | `0x1e7` @ `0x406e090` |
| `ILME-FX30 6.01` | `8 / 9` | `0x1dc6c24` | `0x45a` @ `0x30c7404` | `0x16f` @ `0x30a8f6c` |
| `ILME-FX3 7.02` | `8 / 9` | `0x1dc7030` | `0x45a` @ `0x30c4424` | `0x16f` @ `0x30a5f8c` |
| `ILME-FX3A 2.02` | `8 / 9` | `0x1dc7030` | `0x45a` @ `0x30c4454` | `0x16f` @ `0x30a5fbc` |
| `ZV-E10M2 1.02` | `17 / 18` | `0x1acb420` | `0x511` @ `0x37ee2e6` | `0x1c4` @ `0x37b04be` |
| `ZV-E1 2.02` | `18 / 19` | `0x1cad404` | `0x537` @ `0x3b1a9b4` | `0x1d6` @ `0x3ad601c` |

## Verify

```sh
node tools/alext/alext.mjs check extensions/maximapple.lut-custom-keys
python3 extensions/maximapple.lut-custom-keys/src/build_lut_custom_keys.py --verify --fw-root <unpacked_fw_root>
```

## Credit and Licence

Copyright (C) 2026 Maximapple. Based on the RAM-only Custom Key/Dial Set subset of `xcsilent/a7iv-video-extensions@2aea302` (Apache-2.0). Packaged under GPL-3.0-only; see `LICENSE`.

## Not known / Limits

- Status labels reflect actual testing: targets marked `emulated` are **offline-emulated / statically checked only** and have not been run on physical camera hardware.
- Behavior across firmware versions other than the pinned target versions is unknown.

## Credits

Built for the [Arcane Lantern Patch Kit](https://github.com/ArcaneLantern/arcane-lantern-patch-kit) and the [Arcane Lantern](https://github.com/ArcaneLantern) camera research community.
