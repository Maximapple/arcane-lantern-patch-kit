# HFR 50p/60p/120p 16:9 Auto-Fallback (`maximapple.hfr-fallback`)

> **Status: OFFLINE-EMULATED ONLY — not yet tested on physical hardware.**

Enables seamless automatic 16:9 fallback at high frame rates (`50p`/`60p`/`120p`, and `30p` on ZV-E1/A7S III per each body's verified `hfr_fallback_*_v3` design) while keeping 3:2 open gate at low frame rates. Applies a Thumb-2 `.text`-tail cave + 4 atomic branch hooks in `cpapp-b.bin` and an AArch64 post-relocation `.rela.dyn` cave + 7 atomic hooks in `libmpr.so` (including S&Q capture-fps normalization and NRT XML metadata fixes).

- **Spaces:** `cp` (`cpapp-b.bin`) + `app` (`libmpr.so`)
- **Core API:** `4` (`core_api_min: 4`)
- **Class:** `code` (Developer mode only; modifies executable code in `cpapp-b.bin` and `libmpr.so`)
- **When:** `["session", "wake"]` (re-applied on wake because the coprocessor restarts from stock)
- **Routes:** `["card", "ram"]` (zero flash writes)
- **Conflicts:** `maximapple.xml3x2` (replaces `xml3x2` by hooking `L2-lvl-avc` and `MPR-nrt-xml`), `maximapple.waveform-v2` (symmetric; `ZV-E1 2.02`, `ILCE-6700 2.00`, `ILME-FX2 1.01` RX tails), `maximapple.hdmi32` (symmetric; `ILCE-6700 2.00`, `ILCE-7M4 6.02`), `maximapple.lcd-display-cal` (symmetric; `ILCE-6700 2.00`, `ILCE-7M4 6.02`).
- **Coexistence:** verified `0` undeclared byte overlap across all **10** covered bodies.

## Covered targets (10/16 bodies — `OFFLINE-EMULATED ONLY`)

| Model | Firmware | `/version.txt` | `cpapp-b.bin` / `libmpr.so` SHA-256 (16) | CP `.text` cave | `libmpr.so` `.rela.dyn` cave | Records | Source | Status |
|---|---|---|---|---|---|---|---|---|
| `ZV-E1` | `2.02` | `32000_08.2025101101` | `8e1ee4c48ee1c94c` / `e45dde41291cf45d` | `0xc0fd80..0xc0fe88` (264 B) | `0x67400..0x6758c` (396 B) | 4g/5w cp, 7g/8w mpr | zve1#62 (`f7d442e`) | `emulated` |
| `ILCE-7SM3` | `5.01` | `39183_16.2026041504` | `63122fceaeed8934` / `59ea134f5a401663` | `0xae3d00..0xae3e10` (272 B) | `0x6e290..0x6e420` (400 B) | 4g/5w cp, 7g/8w mpr | a7siii (`9f4ffe0`) | `emulated` |
| `ILME-FX3` | `7.02` | `39180_21.2025122503` | `c90d00d807874a53` / `9aeef3b9edb3d011` | `0xacae10..0xacaf20` (272 B) | `0x6eb10..0x6eca0` (400 B) | 4g/5w cp, 7g/8w mpr | fx3 (`38a619e`) | `emulated` |
| `ILME-FX3A` | `2.02` | `39181_05.2025122504` | `7dd27e9d1b2e2a9f` / `db4e1734f0f40f73` | `0xacae10..0xacaf20` (272 B) | `0x6eb10..0x6eca0` (400 B) | 4g/5w cp, 7g/8w mpr | fx3 (`38a619e`, 0 site/guard diffs) | `emulated` |
| `ILME-FX30` | `6.01` | `31182_15.2025122501` | verified (Wave 25C) | `0xb79ca4..0xb79daa` (262/262 B, reloc +0x14) | `0x6eb10..0x6eca0` (400 B) | 4g/5w cp, 7g/8w mpr | Wave 25C (`24/24` Unicorn PASS; probe `Imager+0x530 = 0x013bd894` before HW use) | `emulated` |
| `ILCE-6700` | `2.00` | `32001_06.2025052401` | `61b7fe5c0ce227ea` / `95756ae25a7ca0fb` | `0xc12d68..0xc12e48` (224/244 B) | `0x63dd0..0x63f5c` (396/400 B) | 4g/5w cp, 7g/8w mpr | Wave 27A (`35/35` Unicorn PASS; probe `Imager+0x530 = 0x017fb2c8`) | `emulated` |
| `ZV-E10M2` | `1.02` | `33002_03.2025101101` | `99a1d5ac2f1c873c` / `8adab656b6ee3e2c` | `0xbc35c0..0xbc36ae` (238/256 B) | `0x66f00..0x6708c` (396/400 B) | 4g/5w cp, 7g/8w mpr | Wave 28C (`37/37` Unicorn PASS; probe `Imager+0x530 = 0x0145a3c4`) | `emulated` |
| `ILCE-7M4` | `6.02` | `30181_18.2026041801` | `7b9b137d696e5972` / `1a7a8007828810f9` | `0xb10e5c..0xb10f2e` (210/212 B) | `0x6e240..0x6e3d0` (400/400 B) | 4g/5w cp, 7g/8w mpr | Wave 28C (`35/35` Unicorn PASS; probe `Imager+0x530 = 0x012ba69c`) | `emulated` |
| `ILCE-7CM2` | `2.01` | `32014_05.2025101101` | `f5a477588698ef96` / `4fb6d886c1ac6203` | `0xc2f8c0..0xc2f992` (210/288 B) | `0x6e2e0..0x6e470` (400/400 B) | 4g/5w cp, 7g/8w mpr | Wave 28C (`35/35` Unicorn PASS; probe `Imager+0x530 = 0x018af34c`) | `emulated` |
| `ILME-FX2` | `1.01` | `45002_02.2025101101` | `eba723db657117a3` / `c749bfaf0bf66421` | `0xccc700..0xccc7d2` (210/256 B) | `0x6e740..0x6e8d0` (400/400 B) | 4g/5w cp, 7g/8w mpr | Wave 28C (`35/35` Unicorn PASS; probe `Imager+0x530 = 0x01751024`) | `emulated` |

### Excluded (`ILCE-7CR 2.01`)

`ILCE-7CR 2.01` (`cpapp-b.bin` `2160603247968bb1`, `libmpr.so` `f6f8682705bff072`) is intentionally excluded: `maximapple.og60-61mp` runs `3840x2560` open gate at `59.94p/50p`, so forcing 50p/60p back to 16:9 directly contradicts `og60-61mp`, and no 24p/25p-only `ogsq` design exists for `ILCE-7CR`.

### Generator sources

- `src/hfr_fallback_ref.S`: reference Thumb-2 layout.
- `src/gen_hfr_a6700.py`: Wave 27A generator/verifier for `ILCE-6700 2.00`.
- `src/gen_hfr_wave28.py`: Wave 28C generator/verifier for `ZV-E10M2 1.02`, `ILCE-7M4 6.02`, `ILCE-7CM2 2.01`, `ILME-FX2 1.01`.

## Required `inputs.coprocessor.windows` (64-byte aligned)

Add these windows to each body's `platform.json` (not modified by this extension) before enabling `space: "cp"` writes on that body:

| Model | Firmware | Required `windows` (`[lo, hi)`) |
|---|---|---|
| `ZV-E1` | `2.02` | `0x1f5c40..0x1f5c80` (64 B), `0x4b3d00..0x4b3d40` (64 B), `0x4c7b00..0x4c7b40` (64 B), `0xb0ba40..0xb0ba80` (64 B), `0xc0fd80..0xc0fec0` (320 B) |
| `ILCE-7SM3` | `5.01` | `0x1e4c40..0x1e4c80` (64 B), `0x412380..0x4123c0` (64 B), `0x426840..0x426880` (64 B), `0x9e5340..0x9e5380` (64 B), `0xae3d00..0xae3e40` (320 B) |
| `ILME-FX3` | `7.02` | `0x1df480..0x1df4c0` (64 B), `0x407d40..0x407d80` (64 B), `0x41c200..0x41c240` (64 B), `0x9d0fc0..0x9d1000` (64 B), `0xacae00..0xacaf40` (320 B) |
| `ILME-FX3A` | `2.02` | `0x1df480..0x1df4c0` (64 B), `0x407d40..0x407d80` (64 B), `0x41c200..0x41c240` (64 B), `0x9d0fc0..0x9d1000` (64 B), `0xacae00..0xacaf40` (320 B) |

## Verification notes

- Every guard byte (4 × 16 B CP + 7 × 16 B `libmpr.so` per body) and every cumulative `old`/`new` write byte (all-zero CP caves + exact `.rela.dyn` caves + 11 atomic 4 B hooks per body) was re-verified against the real unpacked `cpapp-b.bin` and `libmpr.so`.
- `ILME-FX3A 2.02` matches `ILME-FX3 7.02` with `0` differing bytes across every guard, cave, and hook site.
- Read-only hardware probe (`h15`) is still recommended before live camera testing to confirm frame-rate enum RAM values.

## How to rebuild / re-check

```sh
node tools/alext/alext.mjs check extensions/maximapple.hfr-fallback
node tools/alext/alext.mjs build extensions/maximapple.hfr-fallback --route ram --target ZV-E1@2.02 -o /tmp/hfr_zve1.json
node tools/alext/alext.mjs build extensions/maximapple.hfr-fallback --route ram --target ILCE-7SM3@5.01 -o /tmp/hfr_s3.json
node tools/alext/alext.mjs build extensions/maximapple.hfr-fallback --route ram --target ILME-FX3@7.02 -o /tmp/hfr_fx3.json
node tools/alext/alext.mjs build extensions/maximapple.hfr-fallback --route ram --target ILME-FX3A@2.02 -o /tmp/hfr_fx3a.json
```

## Credit and licence

Copyright (C) 2026 Maximapple. Based on Arcane Lantern's `cpapp-b.bin` patching framework and `alext/1` format. GPL-3.0-only; see `LICENSE`.

## Not known / Limits

- Status labels reflect actual testing: targets marked `emulated` are **offline-emulated / statically checked only** and have not been run on physical camera hardware.
- Behavior across firmware versions other than the pinned target versions is unknown.

## Credits

Built for the [Arcane Lantern Patch Kit](https://github.com/ArcaneLantern/arcane-lantern-patch-kit) and the [Arcane Lantern](https://github.com/ArcaneLantern) camera research community.
