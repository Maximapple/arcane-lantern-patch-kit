# Native 3D-LUT and VFX MLUT (`maximapple.native-3dlut`)

> **Status: OFFLINE-EMULATED ONLY — not yet tested on physical hardware.**

Strictly **RAM-only** native 3D-LUT / built-in VFX MLUT extension. Zero `/cert/lut` writes, zero `/setting`, zero `Backup.bin`, zero flash writes. Cold boot (battery pull) restores stock memory completely.

- **Spaces:** `cp` (`cpapp-b.bin`) on both bodies; `app` (`appFw.so`) on `ILCE-7M4 6.02`
- **Core API:** `4` (`core_api_min: 4`)
- **Class:** `code` (Developer mode only; modifies executable code and hooks)
- **When:** `["session", "wake"]` (re-applied on wake because the coprocessor restarts from stock)
- **Routes:** `["card", "ram"]` (neither route performs any flash writes)

## Covered targets (2 bodies)

| Model | Firmware | `/version.txt` | Binary SHA-256 (16) | Modules / Ops | Source | Status |
|---|---|---|---|---|---|---|
| `ILCE-7SM3` | `5.01` | `39183_16.2026041504` | `cpapp-b.bin` `63122fceaeed8934` | `mlut_s3_v1`: 2g (32 B) / 1w (4 B, `look` option) | `a7siii-open-gate-test@7e24441` | `emulated` |
| `ILCE-7M4` | `6.02` | `30181_18.2026041801` | `appFw.so` `1e1b9202eaa69198`, `cpapp-b.bin` `7b9b137d696e5972` | `lut3d_a7iv_v1`: 2g (32 B) + 215 RX + 9 RW + 11 `ptr`; `lut3d_a7iv_cp_v1`: 11g / 2 payload (5,244 B) + 1 disable byte + 9 runtime hooks | `a7iv-open-gate-test@7b28148` | `emulated` |

### `ILCE-7SM3 5.01` options (`look`)

| Choice ID | Label | Enum | Write word (`0x145f3bc`, old `00000000`) |
|---|---|---|---|
| `s709` | `S709 (enum 0x19)` | `0x19` (`MLUT_LOOKNAME_SL3SG3_TO_S709`) | `00190000` |
| `vintage709` | `Vintage709 (enum 0x10)` | `0x10` (`MLUT_LOOKNAME_SL3SG3C_TO_VINTAGE`) | `00100000` |
| `aces` | `ACES (enum 0x16)` | `0x16` (`MLUT_LOOKNAME_SL3SG3_TO_ACESREC709`) | `00160000` |
| `tando` | `TANDO (enum 0x1a)` | `0x1a` (`MLUT_LOOKNAME_SL3SG3_TO_TANDO`) | `001a0000` |

Strict 32-bit stock guard `0x0145f3bc == 00000000` refuses the write if sibling bytes `+0x4c`, `+0x4e`, or `+0x4f` are non-zero. Code guards cover `GetVfxMlutLookname` (`0x438c6c` and `0x438c7c`, 32 B total).

### `ILCE-7M4 6.02` honest caveats

- **Flash-only excluded:** `MountLut` `/cert/lut` (`0x313a8ea..0x313a93d`, 8 runs / 76 B) and `nflasha15` symlink `data/lut -> /cert/lut` are intentionally excluded. Persistent `User1–User16` `.cube` import is unavailable in RAM-only scope.
- **Boot hook isolated:** `0x00150a66` -> `k60_mlut_boot_init` (Task 160 / IRQ `0x17F` / DMAC-5 init) is intentionally **excluded**. Applying this extension live in RAM after CP boot does not automatically re-execute `0x00150a66`. Runtime CP hooks also require CP I-cache coherency validation on physical hardware.
- **Page-tail RX cave:** 7 RX writes (`0x50bba58..0x50bba9c`) lie in the zero-filled 4 KiB page tail of `appFw.so` `PT_LOAD[0]` (`filesz=0x50bba57`, mapped through `0x50bc000`).
- **Sibling coexistence on `ILCE-7M4 6.02`:**
  - `0x404b4da`, `0x404b55a`, and `0x590ab2a` share identical benign `00 -> 01` writes with `maximapple.cine-ei` (`cineei2_a7iv_v1`).
  - **Conflict (declared in `extension.json` as `"conflicts": ["maximapple.cine-ei"]`):** `0x56147e0` (8-byte `R_AARCH64_RELATIVE` HAITA pointer) is also patched by `maximapple.cine-ei` (`cineei2_a7iv_v1` redirects to `init-code+0x20`, whereas `lut3d_a7iv_v1` redirects to `appFw.so+0x50bba58`). This conflict applies specifically on **`ILCE-7M4 6.02`** (manifest-level `conflicts` in `alext/1` is per-extension, not per-target); **`ILCE-7SM3 5.01` has `0` byte overlap with `maximapple.cine-ei`**. Do not stack both on `ILCE-7M4 6.02` on the same card.
  - On `ILCE-7SM3 5.01`, zero byte overlap with `maximapple.cine-ei`, `maximapple.hdmi32`, `maximapple.desqueeze-af`, `maximapple.ddxbase`, `maximapple.ibis-roll-lock`, `maximapple.hfr-fallback`, and `pr10` extensions.

## Required `inputs.coprocessor.windows` (64-byte aligned)

Add these windows to each body's `platform.json` (not modified by this extension) before enabling `space: "cp"` writes on that body:

| Model | Firmware | Required `windows` (`[lo, hi)`) |
|---|---|---|
| `ILCE-7SM3` | `5.01` | `0x145f380..0x145f3c0` (64 B) |
| `ILCE-7M4` | `6.02` | `0xa64ac0..0xa64b00` (64 B), `0xa94a00..0xa94ac0` (192 B), `0xa95200..0xa95240` (64 B), `0xa97e40..0xa97ec0` (128 B), `0x1044200..0x1045680` (5248 B), `0x143c9c0..0x143ca00` (64 B) |

## Resource

- `resources/lut3d_a7iv_cp_mlut.bin` — 5,244 B, SHA-256 `4ed964b49f53dc1383c46690cbaa997e430d33002c56fff6ff40291a2dbb89e2` (standalone `vfx_mlut` payload for `ILCE-7M4 6.02` at CP RAM `0x1044200`, verified all-zero in stock `cpapp-b.bin`).

## How to rebuild / re-check

```sh
node tools/alext/alext.mjs check extensions/maximapple.native-3dlut
node tools/alext/alext.mjs build extensions/maximapple.native-3dlut --route ram --target ILCE-7SM3@5.01 --set maximapple.native-3dlut:look=s709 -o /tmp/native_3dlut_s3.json
node tools/alext/alext.mjs build extensions/maximapple.native-3dlut --route ram --target ILCE-7M4@6.02 -o /tmp/native_3dlut_a7iv.json
```

## Credit and licence

Copyright (C) 2026 Maximapple. Based on Arcane Lantern's `cpapp-b.bin` patching framework and `alext/1` format, and `xcsilent/a7iv-video-extensions` (Apache-2.0). GPL-3.0-only; see `LICENSE`.
