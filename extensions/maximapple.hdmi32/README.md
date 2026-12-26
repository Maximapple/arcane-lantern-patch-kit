# Clean 3:2 HDMI and Cinema OSD (`maximapple.hdmi32`)

> **Status: OFFLINE-EMULATED ONLY — not yet tested on physical hardware.**

Enables clean 3:2 HDMI output in `cpapp-b.bin` using two-phase ordered `picture_ratio` writes (no torn intermediate branch states), with an optional `osd` switch (default `true`) that adds the `hdmi32_pro` `.text` cave and `bl` hooks for aligned Cinema OSD.

- **Space:** `cp` (coprocessor `cpapp-b.bin`), **Core API 4** (`core_api_min: 4`)
- **Class:** `code` (modifies executable Thumb-2 code and places an `XN=0` `.text` cave strictly below `.rodata`; Developer mode only — see `src/hdmi32_pro.S`)
- **When:** `["session", "wake"]` (re-applied after power-switch wake because the coprocessor restarts from stock)
- **Routes:** `["card", "ram"]` (zero flash writes; gone after battery pull on RAM try-out)
- **Conflicts:** `maximapple.desqueeze-multi-ratio` (14 bodies), `maximapple.lcd-display-cal` (`hdmi32_pro` cave shared on `ILCE-7M4` & `ILCE-6700`), `maximapple.waveform-v2` (RX tail shared on `ZV-E1`). All conflicts are symmetric.
- **Coexistence:** verified `0` byte overlap between `hdmi32` and `hdmi32_pro`, and `0` byte overlap with `maximapple.desqueeze-af`, `ddxbase`, `ibis-roll-lock`, and `lens-af` across all **15/16** covered bodies.

## Covered targets (15 bodies)

| Model | Firmware | `/version.txt` | `cpapp-b.bin` SHA-256 (16) | `hdmi32_pro` `.text` cave | `hdmi32` | `hdmi32_pro` | Source | Status |
|---|---|---|---|---|---|---|---|---|
| `ZV-E1` | `2.02` | `32000_08.2025101101` | `8e1ee4c48ee1c94c` | `0xc0fca8..0xc0fd60 (184 B)` | 12g / 18w | 6g / 48w | zve1#53 (`f947b72`) | `emulated` |
| `ILCE-7M4` | `6.02` | `30181_18.2026041801` | `7b9b137d696e5972` | `0xb10e60..0xb10f20 (192 B)` | 2g / 6w | 8g / 51w | a7iv (`a3e3730`) | `emulated` |
| `ILCE-7CM2` | `2.01` | `32014_05.2025101101` | `f5a477588698ef96` | `0xc2f410..0xc2f4f8 (232 B)` | 12g / 18w | 6g / 60w | a7cii (`f5014b5`) | `emulated` |
| `ILCE-7SM3` | `5.01` | `39183_16.2026041504` | `63122fceaeed8934` | `0xae2f80..0xae3068 (232 B)` | 12g / 25w | 7g / 60w | a7siii#25 (`40be74d`) | `emulated` |
| `ILME-FX3` | `7.02` | `39180_21.2025122503` | `c90d00d807874a53` | `0xaca960..0xacaa58 (248 B)` | 9g / 16w | 9g / 65w | fx3#32 (`d222a6c`) | `emulated` |
| `ILME-FX3A` | `2.02` | `39181_05.2025122504` | `7dd27e9d1b2e2a9f` | `0xaca960..0xacaa58 (248 B)` | 9g / 16w | 9g / 65w | fx3#32 (0 diffs in all 6 ±0x200 clusters) | `emulated` |
| `ILME-FX30` | `6.01` | `31182_15.2025122501` | `2877ba56332e9157` | `0xb797c0..0xb798cc (268 B)` | 9g / 17w | 9g / 70w | fx30 (`1467deb`, reloc `-0x10`) | `emulated` |
| `ILCE-6700` | `2.00` | `32001_06.2025052401` | `61b7fe5c0ce227ea` | `0xc12d78..0xc12e30 (184 B)` | 14g / 18w | 6g / 48w | a6700 (`53f2e81`) | `emulated` |
| `ILCE-7RM5` | `4.00` | `31180_08.2025103103` | `3269bf6242633979` | `0xbef200..0xbef230 (48 B)` + `0xbef240..0xbef334 (244 B)` | 7g / 16w | 6g / 63w | a7rv `feat/wave3-video-a7rv` | `emulated` |
| `ILME-FX2` | `1.01` | `45002_02.2025101101` | `eba723db657117a3` | `0xccc680..0xccc6c0 (64 B)` + `0xccc4c0..0xccc5b4 (244 B)` | 15g / 35w | 8g / 63w | fx2 `feat/wave3-video-fx2` | `emulated` |
| `ZV-E10M2` | `1.02` | `33002_03.2025101101` | `99a1d5ac2f1c873c` | `0xbc3410..0xbc3428 (24 B)` + `0xbc3480..0xbc3564 (228 B)` | 11g / 24w | 8g / 59w | zve10ii `feat/wave3-video-zve10ii` | `emulated` |
| `ILCE-7CR` | `2.01` | `32013_05.2025101101` | verified (Wave 19E) | `0xc2f410..0xc2f4f8 (232 B)` | 12g / 18w | 6g / 60w | Wave 19E Unicorn PASS | `emulated` |
| `ILCE-1` | `4.00` | `39185_14.2025110501` | `5c8528f46f5a8aa4` | core only (`0xb11d80..0xb11dc0`, 64 B) | 14g / 39w | — | Wave 25B Unicorn PASS | `emulated` |
| `ILCE-1M2` | `4.00` | `34023_06.2025100701` | `96b41427958c1b41` | core only (`0xcc8480..0xcc84c0`, 64 B) | 13g / 31w | — | Wave 25B Unicorn PASS (4 B atomic clean branches) | `emulated` |
| `ILCE-9M3` | `4.00` | `32005_07.2025101101` | `5da0e9124aa927f2` | core only (`0xccb900..0xccb930`, 48 B) | 11g / 24w | — | Wave 25B Unicorn PASS | `emulated` |

## Required `inputs.coprocessor.windows` (64-byte aligned)

Add these windows to each body's `platform.json` (not modified by this extension) before enabling `space: "cp"` writes on that body:

| Model | Firmware | Required `windows` (`[lo, hi)`) |
|---|---|---|
| `ZV-E1` | `2.02` | `0x1f5ec0..0x1f5f00` (64 B), `0x1f6040..0x1f6080` (64 B), `0x1f6240..0x1f6280` (64 B), `0x1f6300..0x1f6340` (64 B), `0x6ba680..0x6ba6c0` (64 B), `0x6ba840..0x6ba880` (64 B), `0x6bc380..0x6bc400` (128 B), `0xc0fc80..0xc0fd80` (256 B) |
| `ILCE-7M4` | `6.02` | `0x1e4e00..0x1e4e40` (64 B), `0x1e4f80..0x1e4fc0` (64 B), `0x628040..0x628080` (64 B), `0x628180..0x6281c0` (64 B), `0xb10e40..0xb10f40` (256 B) |
| `ILCE-7CM2` | `2.01` | `0x1f9180..0x1f91c0` (64 B), `0x1f9300..0x1f9340` (64 B), `0x1f9500..0x1f9540` (64 B), `0x1f95c0..0x1f9600` (64 B), `0x6ce100..0x6ce140` (64 B), `0x6ce380..0x6ce3c0` (64 B), `0x6d0180..0x6d0200` (128 B), `0xc2f400..0xc2f500` (256 B) |
| `ILCE-7SM3` | `5.01` | `0x1e4e40..0x1e4e80` (64 B), `0x1e4ec0..0x1e4f00` (64 B), `0x1e4fc0..0x1e5000` (64 B), `0x1e5140..0x1e5180` (64 B), `0x1e5380..0x1e53c0` (64 B), `0x1e5400..0x1e5440` (64 B), `0x1e5480..0x1e54c0` (64 B), `0x610300..0x610340` (64 B), `0x6122c0..0x612340` (128 B), `0xae2f80..0xae3080` (256 B) |
| `ILME-FX3` | `7.02` | `0x1df7c0..0x1df840` (128 B), `0x1df980..0x1df9c0` (64 B), `0x1dfb40..0x1dfb80` (64 B), `0x1dfbc0..0x1dfc00` (64 B), `0x1dfc40..0x1dfc80` (64 B), `0x5f9340..0x5f9380` (64 B), `0x5f9440..0x5f9480` (64 B), `0x5faf00..0x5faf40` (64 B), `0xaca940..0xacaa80` (320 B) |
| `ILME-FX3A` | `2.02` | `0x1df7c0..0x1df840` (128 B), `0x1df980..0x1df9c0` (64 B), `0x1dfb40..0x1dfb80` (64 B), `0x1dfbc0..0x1dfc00` (64 B), `0x1dfc40..0x1dfc80` (64 B), `0x5f9340..0x5f9380` (64 B), `0x5f9440..0x5f9480` (64 B), `0x5faf00..0x5faf40` (64 B), `0xaca940..0xacaa80` (320 B) |
| `ILME-FX30` | `6.01` | `0x1e3080..0x1e30c0` (64 B), `0x1e3200..0x1e3240` (64 B), `0x1e33c0..0x1e3480` (192 B), `0x1e34c0..0x1e3500` (64 B), `0x661f00..0x661f40` (64 B), `0x662040..0x662080` (64 B), `0x663ac0..0x663b00` (64 B), `0xb79780..0xb79900` (384 B) |
| `ILCE-6700` | `2.00` | `0x1f61c0..0x1f6200` (64 B), `0x1f6380..0x1f63c0` (64 B), `0x1f6580..0x1f65c0` (64 B), `0x1f6600..0x1f6640` (64 B), `0x6ba240..0x6ba280` (64 B), `0x6ba3c0..0x6ba400` (64 B), `0x6bbf40..0x6bbfc0` (128 B), `0xc12d40..0xc12e40` (256 B) |
| `ILCE-7RM5` | `4.00` | `0x1f1080..0x1f10c0` (64 B), `0x1f1280..0x1f12c0` (64 B), `0x1f1380..0x1f13c0` (64 B), `0x6a0b00..0x6a0b40` (64 B), `0x6a0c00..0x6a0c40` (64 B), `0x6a2100..0x6a2140` (64 B), `0xbef200..0xbef240` (64 B), `0xbef240..0xbef340` (256 B) |
| `ILME-FX2` | `1.01` | `0x1fa300..0x1fa340` (64 B), `0x1fa540..0x1fa580` (64 B), `0x1fa6c0..0x1fa700` (64 B), `0x1fa740..0x1fa800` (192 B), `0x1fa840..0x1fa880` (64 B), `0x71fd80..0x71fdc0` (64 B), `0x71fec0..0x71ff00` (64 B), `0x721500..0x721540` (64 B), `0x7217c0..0x721800` (64 B), `0x721e40..0x721e80` (64 B), `0xccc4c0..0xccc5c0` (256 B), `0xccc680..0xccc6c0` (64 B) |
| `ZV-E10M2` | `1.02` | `0x1e0780..0x1e0800` (128 B), `0x1e0940..0x1e0980` (64 B), `0x1e0b40..0x1e0c00` (192 B), `0x1e0c80..0x1e0cc0` (64 B), `0x68c1c0..0x68c200` (64 B), `0x68e0c0..0x68e100` (64 B), `0xbc3400..0xbc3440` (64 B), `0xbc3480..0xbc3580` (256 B) |
| `ILCE-7CR` | `2.01` | `0x1f9180..0x1f9200` (128 B), `0x1f9340..0x1f9380` (64 B), `0x1f9540..0x1f9580` (64 B), `0x1f95c0..0x1f9640` (128 B), `0x6ce300..0x6ce340` (64 B), `0x6ce580..0x6ce600` (128 B), `0x6d0380..0x6d0400` (128 B), `0xc2f400..0xc2f500` (256 B) |

## Skipped bodies (1 of 16)

| Model | Firmware | Reason |
|---|---|---|
| `ILME-FX6` | `6.02` | `NO_PATH`: `picture_ratio`, `ratio_fn`, and `mode_fn` absent in `cpapp-b.bin`. |

## Verification notes

- Every guard and cumulative `old`/`new` write byte was re-verified against the real unpacked `cpapp-b.bin` for that exact body and firmware.
- `ILME-FX3A 2.02` matches `ILME-FX3 7.02` with `0` differing bytes across all `2` (`hdmi32`) + `4` (`hdmi32_pro`) `±0x200` clusters around every guard and site.
- All `hdmi32_pro` caves were verified to be strictly below `.rodata` (`ro_lo`) and therefore `XN=0` executable `.text`.

## How to rebuild / re-check

```sh
node tools/alext/alext.mjs check extensions/maximapple.hdmi32
node tools/alext/alext.mjs build extensions/maximapple.hdmi32 --route ram --target ZV-E1@2.02 -o /tmp/hdmi32_zve1.json
```

## Credit and licence

Copyright (C) 2026 Maximapple. Based on Arcane Lantern's `cpapp-b.bin` patching framework and `alext/1` format. GPL-3.0-only; see `LICENSE`.

## Not known / Limits

- Status labels reflect actual testing: targets marked `emulated` are **offline-emulated / statically checked only** and have not been run on physical camera hardware.
- Behavior across firmware versions other than the pinned target versions is unknown.

## Credits

Built for the [Arcane Lantern Patch Kit](https://github.com/ArcaneLantern/arcane-lantern-patch-kit) and the [Arcane Lantern](https://github.com/ArcaneLantern) camera research community.
