# ARRI LogC4/AWG4 & RED Log3G10/RWG (`maximapple.arri-red-curves`)

**SAFETY NOTE:** `include-gamut=true` writes CP backup-block RAM (`0x02a4000d`) which can persist to flash. This extension is therefore restricted to the `ram` route only (`routes: ["ram"]`), and `include-gamut` defaults to off.


> **Status: OFFLINE-EMULATED ONLY — not yet tested on physical hardware.**

Replaces **S-Log3** (7 gamma curve records, 903 words in `cpapp-b.bin`) and, **only when opt-in `include-gamut` is enabled**, **S-Gamut3.Cine** (Table A, 39 words / 13 WB matrices in coprocessor backup block `0x02a4000d` RAM) with either:

- **`look = arri` (default):** ARRI LogC4 (+ opt-in ARRI Wide Gamut 4)
- **`look = red`:** RED Log3G10 v3 (+ opt-in REDWideGamutRGB)

Because the `look` option gates both modules mutually exclusively (`if: { option: "look", is: "..." }`), only one look is written in any build.

- **`include-gamut` (switch, default `false`):** OFF by default so builds emit **only** the 7 volatile `cpapp-b.bin` gamma curve writes (safe RAM-only default). Enabling `include-gamut` adds the dedicated `gamut_*_v1` module containing Table A (156 B in backup block `0x02a4000d` RAM). Note: `alext/1` enforces `^[a-z][a-z0-9-]{0,31}$` on option IDs (hyphens only, no underscores), so the option id is `include-gamut`.

- **Space:** `cp` (Core API 4)
- **Class:** `data`
- **When:** `["session", "wake"]` (re-applied on wake because the coprocessor restarts from stock)
- **Routes:** `["card", "ram"]`

## Honest caveats

- **Backup block `0x02a4000d` (opt-in `include-gamut` only):** Table A (39 words / 156 B) resides past `cpapp-b.bin` EOF in coprocessor backup block `0x02a4000d` RAM (`block_base + 0x66a0`, descriptor verified in `cpapp-b.bin` on all 15 bodies), mirrored from the firmware's `0110_backup/SYSIPSX-DSLR/*/*_ALLLANG.bin` backup image. Verified byte-for-byte in all 11 bodies whose `0110_backup` partition is unpacked in the audit corpus:
  - `ILCE-1 4.00`: `CX88500_ALLLANG.bin+0x1b5e44` (`cp` `0x12b3984`)
  - `ILCE-1M2 4.00`: `CX89900_ALLLANG.bin+0x1e7348` (`cp` `0x16801fc`, identical 156 B stock Table A to `ILCE-1 4.00`)
  - `ILCE-7CM2 2.01`: `CX89700_ALLLANG.bin+0x1c681c` (`cp` `0x179c750`)
  - `ILCE-7CR 2.01`: `CX89800_ALLLANG.bin+0x1c681c` (`cp` `0x179b500`, identical 156 B stock Table A to `ILCE-7RM5 4.00`)
  - `ILCE-7M4 6.02`: `CH89100_ALLLANG.bin+0x1c19fc` (`cp` `0x1232fb8`)
  - `ILCE-7RM5 4.00`: `CX89200_ALLLANG.bin+0x1c23f0` (`cp` `0x16b9ab4`)
  - `ILCE-7SM3 5.01`: `CX85000_ALLLANG.bin+0x1b8784` (`cp` `0x1208bc0`)
  - `ILCE-9M3 4.00`: `CX89600_ALLLANG.bin+0x1d8b64` (`cp` `0x1838ef0`)
  - `ILME-FX2 1.01`: `CX96900_ALLLANG.bin+0x1cdb10` (`cp` `0x163fbcc`)
  - `ZV-E10M2 1.02`: `CX89300_ALLLANG.bin+0x1cfaf0` (`cp` `0x1375ad4`)
  - `ZV-E1 2.02`: `CX89400_ALLLANG.bin+0x1bfb24` (`cp` `0x16f1094`)
  - On `ILCE-6700 2.00`, `ILME-FX3 7.02`, `ILME-FX3A 2.02`, and `ILME-FX30 6.01`, `0110_backup` was not unpacked in the audit corpus (`0700_part_image` only). `ILME-FX3A 2.02` matches `ILME-FX3 7.02` at both its `cpapp-b.bin` gamma table (`0xc6f2f4`, stride `0x238`) and its `0x02a4000d` descriptor (`0x11d8eac + 0x66a0 = 0x11df54c`).
  - For the new sensor Table A transforms (`ILCE-1`, `ILCE-1M2`, `ILCE-9M3`), ARRI AWG4 and RED RWG matrices were computed using the exact published D65 primaries (`S-Gamut3.Cine -> AWG4/RWG`, `M_out = T @ M_in`), cross-checked to **0 LSB error across all 1,560 / 1,560 int16 entries** of the 10 pre-existing targets (780 ARRI + 780 RED).
  - Because `0x02a4000d` is backup-block RAM, **do not assume Table A is discarded automatically on every shutdown**: if the camera flushes backup RAM before power-off, the modified gamut matrix could persist. Restore stock S-Gamut3.Cine before powering down when `include-gamut` is enabled, and treat unattended card/wake use with `include-gamut` as requiring explicit owner sign-off.
- **Required `platform.json` windows:** Only `ILCE-7M4/6.02/platform.json` currently sets `inputs.coprocessor`; no `platform.json` was modified by this extension.
- **Skipped body (1/16):** `ILME-FX6 6.02` (`0` hits for the 7×516 B BIONZ XR gamma table; cinema-line `cpapp-b.bin` uses a different LUT/matrix layout with `S-Log3/S-Gamut3.Cine paint_on` entries).

## Covered targets (15/16 bodies)

| Model | Firmware | `/version.txt` | Gamma (`cpapp-b.bin`) | Opt-in Gamut Table A (`0x02a4000d`) |
|---|---|---|---|---|
| `ILCE-1` | `4.00` | `39185_14.2025110501` | 7 chunks (from `0xcc3d54`, stride `0x23c`, 903 words) | 1 chunk (`0x12b3984`, 39 words) |
| `ILCE-1M2` | `4.00` | `34023_06.2025100701` | 7 chunks (from `0xec364c`, stride `0x244`, 903 words) | 1 chunk (`0x16801fc`, 39 words) |
| `ILCE-6700` | `2.00` | `32001_06.2025052401` | 7 chunks (from `0xde425c`, stride `0x240`, 903 words) | 1 chunk (`0x16f9c34`, 39 words) |
| `ILCE-7CM2` | `2.01` | `32014_05.2025101101` | 7 chunks (from `0xe05f10`, stride `0x240`, 903 words) | 1 chunk (`0x179c750`, 39 words) |
| `ILCE-7CR` | `2.01` | `32013_05.2025101101` | 7 chunks (from `0xe08904`, stride `0x240`, 903 words) | 1 chunk (`0x179b500`, 39 words) |
| `ILCE-7M4` | `6.02` | `30181_18.2026041801` | 7 chunks (from `0xcb3f88`, stride `0x23c`, 903 words) | 1 chunk (`0x1232fb8`, 39 words) |
| `ILCE-7RM5` | `4.00` | `31180_08.2025103103` | 7 chunks (from `0xdd000c`, stride `0x240`, 903 words) | 1 chunk (`0x16b9ab4`, 39 words) |
| `ILCE-7SM3` | `5.01` | `39183_16.2026041504` | 7 chunks (from `0xc8c310`, stride `0x238`, 903 words) | 1 chunk (`0x1208bc0`, 39 words) |
| `ILCE-9M3` | `4.00` | `32005_07.2025101101` | 7 chunks (from `0x10a24e4`, stride `0x240`, 903 words) | 1 chunk (`0x1838ef0`, 39 words) |
| `ILME-FX2` | `1.01` | `45002_02.2025101101` | 7 chunks (from `0xeb7a18`, stride `0x244`, 903 words) | 1 chunk (`0x163fbcc`, 39 words) |
| `ILME-FX3` | `7.02` | `39180_21.2025122503` | 7 chunks (from `0xc6f2f4`, stride `0x238`, 903 words) | 1 chunk (`0x11df54c`, 39 words) |
| `ILME-FX30` | `6.01` | `31182_15.2025122501` | 7 chunks (from `0xd2cca8`, stride `0x240`, 903 words) | 1 chunk (`0x132ff68`, 39 words) |
| `ILME-FX3A` | `2.02` | `39181_05.2025122504` | 7 chunks (from `0xc6f2f4`, stride `0x238`, 903 words) | 1 chunk (`0x11df54c`, 39 words) |
| `ZV-E1` | `2.02` | `32000_08.2025101101` | 7 chunks (from `0xde926c`, stride `0x240`, 903 words) | 1 chunk (`0x16f1094`, 39 words) |
| `ZV-E10M2` | `1.02` | `33002_03.2025101101` | 7 chunks (from `0xd7e850`, stride `0x244`, 903 words) | 1 chunk (`0x1375ad4`, 39 words) |

## Verify

```sh
node tools/alext/alext.mjs check extensions/maximapple.arri-red-curves
node tools/alext/alext.mjs build extensions/maximapple.arri-red-curves --route ram --target ILCE-7M4@6.02 --set maximapple.arri-red-curves:look=arri
node tools/alext/alext.mjs build extensions/maximapple.arri-red-curves --route ram --target ILCE-7M4@6.02 --set maximapple.arri-red-curves:look=red --set maximapple.arri-red-curves:include-gamut=true
```

## Credit and licence

Copyright (C) 2026 Maximapple. Based on `@zayday2255`'s camera-verified ARRI/RED curve steps (`fx2-open-gate-test#34`). GPL-3.0-only; see `LICENSE`.

## Not known / Limits

- Status labels reflect actual testing: targets marked `emulated` are **offline-emulated / statically checked only** and have not been run on physical camera hardware.
- Behavior across firmware versions other than the pinned target versions is unknown.

## Credits

Built for the [Arcane Lantern Patch Kit](https://github.com/ArcaneLantern/arcane-lantern-patch-kit) and the [Arcane Lantern](https://github.com/ArcaneLantern) camera research community.
