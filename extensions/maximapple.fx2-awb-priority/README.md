# FX2-Style AWB Priority (`maximapple.fx2-awb-priority`)

> **Status: OFFLINE-EMULATED ONLY — not yet tested on physical hardware.**
> Local coefficients belong to an internal AWB operation, not final colour temperatures or global warmth-removal percentages. No guarantee of improved white balance in every scene is made.

Overrides the two `LDRB.W` instructions in `CPAPP-B.BIN` that read the AWB priority offsets (`+0x930` White, `+0x931` Ambience) from BK4 record `0x02A40000`, leaving the Standard branch (`0`) unchanged. Based on [`Erlla/sony-a7m4-custom-firmware` Method 10](https://github.com/Erlla/sony-a7m4-custom-firmware/tree/main/methods/10-awb-priority).

## Important factual note: FX2 1.01 factory vs Erlla M10 recipe

Direct decoding of `ILME-FX2 1.01` `0110_backup/SYSIPSX-DSLR/DOC/CX96900_ALLLANG.bin` (BK4 record `0x02A40000`, 2 banks, 0x1200 bytes) confirms:

| Preset | Ambience (`+0x931`) | Standard | White (`+0x930`) | Local coeffs `2*(128+p)` | Notes |
|---|---:|---:|---:|---|---|
| **`erlla-97`** (default) | `-1` (`0xFF`) | `0` | `97` (`0x61`) | `254 / 256 / 450` | Erlla M10 custom recipe (`97` is **not** FX2 stock) |
| **`fx2-stock-88`** | `-1` (`0xFF`) | `0` | `88` (`0x58`) | `254 / 256 / 432` | Exact official `ILME-FX2 1.01` BK4 factory values |

Every other unpacked body with a BK4 backup file already has `White = 88` and differs only in `Ambience` (`-16` on A1M2/A7CR/A9M3/ZV-E10M2; `-24` on A1/A7C2/A7IV/A7R5/A7S3/ZV-E1).

## Code Extension & Memory Safety

- **`class: "code"` (Developer mode only):** modifies two 4-byte executable Thumb-2 instructions in `CPAPP-B.BIN`.
- **Pure volatile CP RAM (NOT backup RAM):** this extension overrides the `LDRB.W` read sites in `CPAPP-B.BIN` RX code (`0x23a77e`..`0x260a0a`). It does **not** write BK4 record `0x02A40000` (e.g. `0x01229218` on A7IV), does **not** write colour item `0x02A4000D` (`0x01202520`..`0x01832850`), and makes zero flash/setting writes.
- **`when: ["session", "wake"]` (`core_api: 4`):** coprocessor RAM resets on sleep/wake and battery removal, so the loader re-applies the two 4-byte writes on wake.

## Covered targets (15/15 non-FX2 bodies)

| Model | Firmware | `/version.txt` | White VA | Ambience VA | Reg | BK4 Stock (Amb / Wht) | Status |
|---|---|---|---|---|---|---|---|
| `ILCE-1` | `4.00` | `39185_14.2025110501` | `0x0023fd02` | `0x0023fd0c` | `r1` | `-24 / 88` | emulated |
| `ILCE-1M2` | `4.00` | `34023_06.2025100701` | `0x0025de1a` | `0x0025de24` | `r1` | `-16 / 88` | emulated |
| `ILCE-6700` | `2.00` | `32001_06.2025052401` | `0x00254df2` | `0x00254dfc` | `r1` | N/A (not unpacked) | emulated |
| `ILCE-7CM2` | `2.01` | `32014_05.2025101101` | `0x0025774e` | `0x00257758` | `r1` | `-24 / 88` | emulated |
| `ILCE-7CR` | `2.01` | `32013_05.2025101101` | `0x0025776e` | `0x00257778` | `r1` | `-16 / 88` | emulated |
| `ILCE-7M4` | `6.02` | `30181_18.2026041801` | `0x0023a93e` | `0x0023a948` | `r1` | `-24 / 88` | emulated |
| `ILCE-7RM5` | `4.00` | `31180_08.2025103103` | `0x0024adfa` | `0x0024ae04` | `r1` | `-24 / 88` | emulated |
| `ILCE-7SM3` | `5.01` | `39183_16.2026041504` | `0x0023f3d6` | `0x0023f3e0` | `r1` | `-24 / 88` | emulated |
| `ILCE-9M3` | `4.00` | `32005_07.2025101101` | `0x00260a0a` | `0x00260a14` | `r1` | `-16 / 88` | emulated |
| `ILME-FX3` | `7.02` | `39180_21.2025122503` | `0x0023a77e` | `0x0023a788` | `r1` | N/A (not unpacked) | emulated |
| `ILME-FX30` | `6.01` | `31182_15.2025122501` | `0x00241376` | `0x00241380` | `r1` | N/A (not unpacked) | emulated |
| `ILME-FX3A` | `2.02` | `39181_05.2025122504` | `0x0023a77e` | `0x0023a788` | `r1` | N/A (not unpacked) | emulated |
| `ILME-FX6` | `6.02` | `49186_18.2026091001` | `0x0024b036` | `0x0024b040` | `r1` | N/A (not unpacked) | emulated |
| `ZV-E1` | `2.02` | `32000_08.2025101101` | `0x00253dee` | `0x00253df8` | `r1` | `-24 / 88` | emulated |
| `ZV-E10M2` | `1.02` | `33002_03.2025101101` | `0x0024235a` | `0x00242364` | `r1` | `-16 / 88` | emulated |

`ILME-FX2 1.01` is intentionally excluded as a target (reference BK4 stock `-1 / 0 / 88`; CP site `0x0025e600` / `0x0025e60a`, dest register `r3`).

## How target sites are generated

```sh
python3 src/generate.py --fw-root /path/to/unpacked_fw --out-dir .
```

The generator locates the unique 24-byte `LDRB.W #0x930/#0x932; B; LDRB.W #0x931/#0x933; B; MOVS #0; MOVS #0` switch block in `CPAPP-B.BIN`, emits a 4-byte guard on the Standard branch, and emits flag-preserving `MOV.W` replacements for both `erlla-97` and `fx2-stock-88`.

## Verify

```sh
node tools/alext/alext.mjs check extensions/maximapple.fx2-awb-priority
node tools/alext/alext.mjs build extensions/maximapple.fx2-awb-priority --route ram --target ILCE-7M4@6.02
node tools/alext/alext.mjs build extensions/maximapple.fx2-awb-priority --route ram --target ZV-E1@2.02 --set maximapple.fx2-awb-priority:preset=fx2-stock-88
```

## Credit and licence

- Method 10 AWB priority override: [Erlla/sony-a7m4-custom-firmware](https://github.com/Erlla/sony-a7m4-custom-firmware/tree/main/methods/10-awb-priority) (GPL-3.0-only).
- Extension packaging and multi-body port: Copyright (C) 2026 Maximapple. GPL-3.0-only; see `LICENSE`.

## Not known / Limits

- Status labels reflect actual testing: targets marked `emulated` are **offline-emulated / statically checked only** and have not been run on physical camera hardware.
- Behavior across firmware versions other than the pinned target versions is unknown.

## Credits

Built for the [Arcane Lantern Patch Kit](https://github.com/ArcaneLantern/arcane-lantern-patch-kit) and the [Arcane Lantern](https://github.com/ArcaneLantern) camera research community.
