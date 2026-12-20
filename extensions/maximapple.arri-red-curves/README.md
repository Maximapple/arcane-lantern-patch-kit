# ARRI LogC4/AWG4 & RED Log3G10/RWG (`maximapple.arri-red-curves`)

> **Status: OFFLINE-EMULATED ONLY — not yet tested on physical hardware.**

Replaces **S-Log3** (7 gamma curve records, 903 words in `cpapp-b.bin`) and **S-Gamut3.Cine** (Table A, 39 words / 13 WB matrices in coprocessor backup block `0x02a4000d` RAM) with either:

- **`look = arri` (default):** ARRI LogC4 + ARRI Wide Gamut 4
- **`look = red`:** RED Log3G10 v3 + REDWideGamutRGB

Because the `look` option gates both modules mutually exclusively (`if: { option: "look", is: "..." }`), only one look is written in any build.

- **Space:** `cp` (Core API 4)
- **Class:** `data`
- **When:** `["session", "wake"]` (re-applied on wake because the coprocessor restarts from stock)
- **Routes:** `["card", "ram"]`

## Honest caveats

- **Backup block `0x02a4000d`:** Table A (39 words) resides in coprocessor backup block `0x02a4000d` RAM (above `cpapp-b.bin` file size), loaded at boot from `0110_backup`. If the camera flushes backup RAM before power-off, restore stock S-Gamut3.Cine before powering down.
- **Required `platform.json` windows:** Only `ILCE-7M4/6.02/platform.json` currently sets `inputs.coprocessor`; no `platform.json` was modified by this extension.
- **Skipped / unported bodies (6/16):** `ILME-FX3A 2.02`, `ILCE-7CR 2.01`, `ILCE-1 4.00`, `ILCE-1M2 4.00`, `ILCE-9M3 4.00`, `ILME-FX6 6.02` (not yet ported in the Wave 1–12 curve branches).

## Covered targets (10/16 bodies)

| Model | Firmware | `/version.txt` | Gamma (`cpapp-b.bin`) | Gamut Table A (`0x02a4000d`) |
|---|---|---|---|---|
| `ILCE-6700` | `2.00` | `32001_06.2025052401` | 7 chunks (from `0xde425c`, 903 words) | 1 chunk (`0x16f9c34`, 39 words) |
| `ILCE-7CM2` | `2.01` | `32014_05.2025101101` | 7 chunks (from `0xe05f10`, 903 words) | 1 chunk (`0x179c750`, 39 words) |
| `ILCE-7M4` | `6.02` | `30181_18.2026041801` | 7 chunks (from `0xcb3f88`, 903 words) | 1 chunk (`0x1232fb8`, 39 words) |
| `ILCE-7RM5` | `4.00` | `31180_08.2025103103` | 7 chunks (from `0xdd000c`, 903 words) | 1 chunk (`0x16b9ab4`, 39 words) |
| `ILME-FX2` | `1.01` | `45002_02.2025101101` | 7 chunks (from `0xeb7a18`, 903 words) | 1 chunk (`0x163fbcc`, 39 words) |
| `ILCE-7SM3` | `5.01` | `39183_16.2026041504` | 7 chunks (from `0xc8c310`, 903 words) | 1 chunk (`0x1208bc0`, 39 words) |
| `ILME-FX3` | `7.02` | `39180_21.2025122503` | 7 chunks (from `0xc6f2f4`, 903 words) | 1 chunk (`0x11df54c`, 39 words) |
| `ILME-FX30` | `6.01` | `31182_15.2025122501` | 7 chunks (from `0xd2cca8`, 903 words) | 1 chunk (`0x132ff68`, 39 words) |
| `ZV-E1` | `2.02` | `32000_08.2025101101` | 7 chunks (from `0xde926c`, 903 words) | 1 chunk (`0x16f1094`, 39 words) |
| `ZV-E10M2` | `1.02` | `33002_03.2025101101` | 7 chunks (from `0xd7e850`, 903 words) | 1 chunk (`0x1375ad4`, 39 words) |

## Verify

```sh
node tools/alext/alext.mjs check extensions/maximapple.arri-red-curves
node tools/alext/alext.mjs build extensions/maximapple.arri-red-curves --route ram --target ILCE-7M4@6.02 --set maximapple.arri-red-curves:look=arri
node tools/alext/alext.mjs build extensions/maximapple.arri-red-curves --route ram --target ILCE-7M4@6.02 --set maximapple.arri-red-curves:look=red
```

## Credit and licence

Copyright (C) 2026 Maximapple. Based on `@zayday2255`'s camera-verified ARRI/RED curve steps (`fx2-open-gate-test#34`). GPL-3.0-only; see `LICENSE`.
