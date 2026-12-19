# HFR 50p/60p/120p 16:9 Auto-Fallback (`maximapple.hfr-fallback`)

> **Status: OFFLINE-EMULATED ONLY — not yet tested on physical hardware.**

Enables seamless automatic 16:9 fallback at high frame rates (`50p`/`60p`/`120p`, and `30p` on ZV-E1/A7S III per each body's verified `hfr_fallback_*_v3` design) while keeping 3:2 open gate at low frame rates. Applies a Thumb-2 `.text`-tail cave + 4 atomic branch hooks in `cpapp-b.bin` and an AArch64 post-relocation `.rela.dyn` cave + 7 atomic hooks in `libmpr.so` (including S&Q capture-fps normalization and NRT XML metadata fixes).

- **Spaces:** `cp` (`cpapp-b.bin`) + `app` (`libmpr.so`)
- **Core API:** `4` (`core_api_min: 4`)
- **Class:** `code` (Developer mode only; modifies executable code in `cpapp-b.bin` and `libmpr.so`)
- **When:** `["session", "wake"]` (re-applied on wake because the coprocessor restarts from stock)
- **Routes:** `["card", "ram"]` (zero flash writes)
- **Conflicts:** `maximapple.xml3x2` (replaces `xml3x2` by hooking `L2-lvl-avc` and `MPR-nrt-xml` on all 4 bodies)
- **Coexistence:** verified `0` byte overlap with `maximapple.hdmi32` (`hdmi32` + `hdmi32_pro`), `maximapple.desqueeze-af`, `maximapple.ddxbase`, `maximapple.ibis-roll-lock`, `maximapple.cine-ei`, and `maximapple.native-3dlut` on all 4 bodies.

## Covered targets (4 bodies)

| Model | Firmware | `/version.txt` | `cpapp-b.bin` / `libmpr.so` SHA-256 (16) | CP `.text` cave | `libmpr.so` `.rela.dyn` cave | Records | Source | Status |
|---|---|---|---|---|---|---|---|---|
| `ZV-E1` | `2.02` | `32000_08.2025101101` | `8e1ee4c48ee1c94c` / `e45dde41291cf45d` | `0xc0fd80..0xc0fe88` (264 B) | `0x67400..0x6758c` (396 B) | 4g/5w cp, 7g/8w mpr | zve1#62 (`f7d442e`) | `emulated` |
| `ILCE-7SM3` | `5.01` | `39183_16.2026041504` | `63122fceaeed8934` / `59ea134f5a401663` | `0xae3d00..0xae3e10` (272 B) | `0x6e290..0x6e420` (400 B) | 4g/5w cp, 7g/8w mpr | a7siii (`9f4ffe0`) | `emulated` |
| `ILME-FX3` | `7.02` | `39180_21.2025122503` | `c90d00d807874a53` / `9aeef3b9edb3d011` | `0xacae10..0xacaf20` (272 B) | `0x6eb10..0x6eca0` (400 B) | 4g/5w cp, 7g/8w mpr | fx3 (`38a619e`) | `emulated` |
| `ILME-FX3A` | `2.02` | `39181_05.2025122504` | `7dd27e9d1b2e2a9f` / `db4e1734f0f40f73` | `0xacae10..0xacaf20` (272 B) | `0x6eb10..0x6eca0` (400 B) | 4g/5w cp, 7g/8w mpr | fx3 (`38a619e`, 0 site/guard diffs) | `emulated` |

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
