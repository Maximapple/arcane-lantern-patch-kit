# De-Squeeze AF and Tracking Box Fix (`maximapple.desqueeze-af`)

> **Status: OFFLINE-EMULATED ONLY — not yet tested on physical hardware.**

Fixes `cpActAfWindow` and `cpActTrackingFrame` rectangle bounds checks in `cpapp-b.bin` when anamorphic de-squeeze is active (supporting full 3:2 HDMI, LCD/EVF, and 2B window geometry without falsely rejecting AF/tracking boxes).

- **Space:** `cp` (coprocessor `cpapp-b.bin`), **Core API 4** (`core_api_min: 4`)
- **Class:** `code` (modifies executable Thumb-2 code in `cpapp-b.bin`; Developer mode only, unconfined inside `cpapp-b.bin` — see `src/desqueeze_af_inplace.S`)
- **When:** `["session", "wake"]` (re-applied after power-switch wake because the coprocessor restarts from stock)
- **Routes:** `["card", "ram"]` (zero flash writes; gone after battery pull on RAM try-out)
- **XN compliance:** `XN=0` on all **15** targets (9 in-place `0` cave / `0` tail bytes; 6 verified `.text` caves strictly below `.rodata`)
- **Ordering:** single `desqueeze_af` module per target preserving exact safe write order (in-place: `gate` -> `body` -> `commit`; `.text` cave: `cave` -> `hooks`)

## Covered targets (15 bodies)

| Model | Firmware | `/version.txt` | `cpapp-b.bin` SHA-256 (16) | Layout | Guards | Writes | Source | Status |
|---|---|---|---|---|---:|---:|---|---|
| `ZV-E1` | `2.02` | `32000_08.2025101101` | `8e1ee4c48ee1c94c` | inplace (0 tail B) | 4 | 88 | zve1#54 | `emulated` |
| `ILCE-7M4` | `6.02` | `30181_18.2026041801` | `7b9b137d696e5972` | inplace (0 tail B) | 4 | 88 | a7iv feat/desqueeze-osd-a7iv | `emulated` |
| `ILME-FX2` | `1.01` | `45002_02.2025101101` | `eba723db657117a3` | inplace (0 tail B) | 4 | 88 | fx2 02fc720 | `emulated` |
| `ZV-E10M2` | `1.02` | `33002_03.2025101101` | `99a1d5ac2f1c873c` | inplace (0 tail B) | 4 | 88 | zve10ii 237266d | `emulated` |
| `ILCE-7RM5` | `4.00` | `31180_08.2025103103` | `3269bf6242633979` | inplace (0 tail B) | 4 | 88 | a7rv af85373 | `emulated` |
| `ILCE-7CR` | `2.01` | `32013_05.2025101101` | `2160603247968bb1` | inplace (0 tail B) | 7 | 88 | NEW Unicorn ARM32+VFP verified | `emulated` |
| `ILCE-7CM2` | `2.01` | `32014_05.2025101101` | `f5a477588698ef96` | .text cave 0xc2f620..0xc2f778 (XN=0) | 6 | 88 | a7cii feat/desqueeze-osd-c2 | `emulated` |
| `ILCE-7SM3` | `5.01` | `39183_16.2026041504` | `63122fceaeed8934` | .text cave 0xae39a0..0xae3b14 (XN=0) | 6 | 95 | a7siii#26 | `emulated` |
| `ILME-FX3` | `7.02` | `39180_21.2025122503` | `c90d00d807874a53` | .text cave 0xacaab0..0xacac28 (XN=0) | 6 | 96 | fx3#35 | `emulated` |
| `ILME-FX3A` | `2.02` | `39181_05.2025122504` | `7dd27e9d1b2e2a9f` | .text cave 0xacaab0..0xacac28 (XN=0) | 6 | 96 | fx3#35 (0 diffs in all 3 ±0x200 clusters) | `emulated` |
| `ILME-FX30` | `6.01` | `31182_15.2025122501` | `2877ba56332e9157` | .text cave 0xb79a98..0xb79c10 (XN=0) | 6 | 96 | fx30 feat/desqueeze-osd-fx30 (reloc +0x138) | `emulated` |
| `ILCE-6700` | `2.00` | `32001_06.2025052401` | `61b7fe5c0ce227ea` | .text cave 0xc12e6c..0xc12f10 (XN=0) | 6 | 90 | a6700 feat/wave3-video-a6700 | `emulated` |
| `ILCE-1` | `4.00` | `39185_14.2025110501` | `5c8528f46f5a8aa4` | inplace (0 tail B) | 4 | 88 | Wave 25B Unicorn ARM32+VFP 10/10 | `emulated` |
| `ILCE-1M2` | `4.00` | `34023_06.2025100701` | `96b41427958c1b41` | inplace (0 tail B) | 4 | 88 | Wave 25B Unicorn ARM32+VFP 10/10 | `emulated` |
| `ILCE-9M3` | `4.00` | `32005_07.2025101101` | `5da0e9124aa927f2` | inplace (0 tail B) | 4 | 88 | Wave 25B Unicorn ARM32+VFP 10/10 | `emulated` |

## Required `inputs.coprocessor.windows` (64-byte aligned)

Add these windows to each body's `platform.json` (not modified by this extension) before enabling `space: "cp"` writes on that body:

| Model | Firmware | Required `windows` (`[lo, hi)`) |
|---|---|---|
| `ZV-E1` | `2.02` | `0x128600..0x128700` (256 B), `0x129580..0x129680` (256 B) |
| `ILCE-7M4` | `6.02` | `0x128500..0x128600` (256 B), `0x129900..0x129a00` (256 B) |
| `ILME-FX2` | `1.01` | `0x128500..0x128600` (256 B), `0x129900..0x129a00` (256 B) |
| `ZV-E10M2` | `1.02` | `0x128600..0x128700` (256 B), `0x129580..0x129680` (256 B) |
| `ILCE-7RM5` | `4.00` | `0x128500..0x128600` (256 B), `0x129900..0x129a00` (256 B) |
| `ILCE-7CR` | `2.01` | `0x128500..0x128600` (256 B), `0x129940..0x129a40` (256 B) |
| `ILCE-7CM2` | `2.01` | `0x128500..0x128540` (64 B), `0x129940..0x129980` (64 B), `0xc2f600..0xc2f780` (384 B) |
| `ILCE-7SM3` | `5.01` | `0x128500..0x128540` (64 B), `0x129900..0x129940` (64 B), `0xae3980..0xae3b40` (448 B) |
| `ILME-FX3` | `7.02` | `0x128500..0x128540` (64 B), `0x129480..0x1294c0` (64 B), `0xacaa80..0xacac40` (448 B) |
| `ILME-FX3A` | `2.02` | `0x128500..0x128540` (64 B), `0x129480..0x1294c0` (64 B), `0xacaa80..0xacac40` (448 B) |
| `ILME-FX30` | `6.01` | `0x128500..0x128540` (64 B), `0x129480..0x1294c0` (64 B), `0xb79a80..0xb79c40` (448 B) |
| `ILCE-6700` | `2.00` | `0x128540..0x1285c0` (128 B), `0x129380..0x129440` (192 B), `0xc12e40..0xc12f40` (256 B) |

## Skipped bodies (1 of 16)

| Model | Firmware | Reason |
|---|---|---|
| `ILME-FX6` | `6.02` | `NO_PATH`: lacks `dsq_map` and `640x428` rect tables and has zero code xrefs to `cpActAfWindow`/`cpActTrackingFrame`. |

## Verification notes

- Every guard and initial `old` byte was re-verified against the real unpacked `cpapp-b.bin` for that exact body and firmware (including cumulative state checks for the 3-phase `gate` -> `body` -> `commit` writes).
- `ILME-FX3A 2.02` matches `ILME-FX3 7.02` with `0` differing bytes across all 3 `±0x200` clusters around every guard and site.
- `ILCE-7CR 2.01` is a new in-place `XN=0` (`0` tail bytes) port (`af_gate=0x12853c`, `trk_gate=0x12997c`, `tbl_dsq_map=0xccb8a0`, `tbl_af_rects=0xec311c`, `tbl_trk_rects=0xec320c`), assembled with `ziglang` (`cortex_a9` + `vfpv3-d16`, Thumb-2) and verified in Unicorn ARM32+VFP (`af=188B/212B`, `trk=148B/206B`).
- Note on `alext` `kind`: uses `"kind": "patchset"` matching `alext/1` schema; `"class": "code"` marks executable code modification.

## How to rebuild / re-check

```sh
node tools/alext/alext.mjs check extensions/maximapple.desqueeze-af
node tools/alext/alext.mjs build extensions/maximapple.desqueeze-af --route ram --target ZV-E1@2.02 -o /tmp/dsq_af_zve1.json
```

## Credit and licence

Copyright (C) 2026 Maximapple. Based on Arcane Lantern's `cpapp-b.bin` patching framework and `alext/1` format. GPL-3.0-only; see `LICENSE`.

## Not known / Limits

- Status labels reflect actual testing: targets marked `emulated` are **offline-emulated / statically checked only** and have not been run on physical camera hardware.
- Behavior across firmware versions other than the pinned target versions is unknown.

## Credits

Built for the [Arcane Lantern Patch Kit](https://github.com/ArcaneLantern/arcane-lantern-patch-kit) and the [Arcane Lantern](https://github.com/ArcaneLantern) camera research community.
