# Native 3D-LUT and VFX MLUT (`maximapple.native-3dlut`)

> **Status: OFFLINE-EMULATED ONLY — not yet tested on physical hardware.**

Strictly **RAM-only** native 3D-LUT / built-in VFX MLUT extension. Zero `/cert/lut` writes, zero `/setting`, zero `Backup.bin`, zero flash writes. Cold boot (battery pull) restores stock memory completely.

- **Spaces:** `cp` (`cpapp-b.bin`) on both bodies; `app` (`appFw.so`) on `ILCE-7M4 6.02`
- **Core API:** `4` (`core_api_min: 4`)
- **Class:** `code` (Developer mode only; modifies executable code and hooks)
- **When:** `["session", "wake"]` (re-applied on wake because the coprocessor restarts from stock)
- **Routes:** `["card", "ram"]` (neither route performs any flash writes)

## Covered targets (15/16 bodies — `OFFLINE-EMULATED ONLY`)

| Model | Firmware | `/version.txt` | Binary SHA-256 (16) | Modules / Ops | Source | Status |
|---|---|---|---|---|---|---|
| `ILCE-7SM3` | `5.01` | `39183_16.2026041504` | `cpapp-b.bin` `63122fceaeed8934` | `mlut_s3_v1`: 2g (32 B) / 1w (4 B, `look` option, lane 1) | `a7siii-open-gate-test@7e24441` | `emulated` |
| `ILCE-7M4` | `6.02` | `30181_18.2026041801` | `appFw.so` `1e1b9202eaa69198`, `cpapp-b.bin` `7b9b137d696e5972` | `lut3d_a7iv_v1`: 2g (32 B) + 215 RX + 9 RW + 11 `ptr`; `lut3d_a7iv_cp_v1`: 11g / 2 payload (5,244 B) + 1 disable byte + 9 runtime hooks | `a7iv-open-gate-test@7b28148` | `emulated` |
| `ILCE-1` | `4.00` | verified | verified (Wave 28E) | `mlut_a1_v1`: word `0x152b54c` (lane 1, `19/10/16/1a`, req. win `0x152b540..0x152b580`) | Wave 28E (`42/42` Unicorn PASS) | `emulated` |
| `ILCE-1M2` | `4.00` | verified | verified (Wave 28E) | `mlut_a1m2_v1`: word `0x19386f8` (lane 1, `19/10/16/1a`, req. win `0x19386c0..0x1938700`) | Wave 28E (`42/42` Unicorn PASS) | `emulated` |
| `ILCE-6700` | `2.00` | verified | verified (Wave 28E) | `mlut_a6700_v1`: word `0x199eeec` (lane 1, `19/10/16/1a`, req. win `0x199eec0..0x199ef00`) | Wave 28E (`42/42` Unicorn PASS) | `emulated` |
| `ILCE-7CM2` | `2.01` | verified | verified (Wave 28E) | `mlut_c2_v1`: word `0x1a533f0` (lane 1, `19/10/16/1a`, req. win `0x1a533c0..0x1a53400`) | Wave 28E (`42/42` Unicorn PASS) | `emulated` |
| `ILCE-7CR` | `2.01` | verified | verified (Wave 28E) | `mlut_cr_v1`: word `0x1a521a0` (lane 1, `19/10/16/1a`, req. win `0x1a52180..0x1a521c0`) | Wave 28E (`42/42` Unicorn PASS) | `emulated` |
| `ILCE-9M3` | `4.00` | verified | verified (Wave 28E) | `mlut_a9m3_v1`: word `0x1b03094` (lane 1, `19/10/16/1a`, req. win `0x1b03080..0x1b030c0`) | Wave 28E (`42/42` Unicorn PASS) | `emulated` |
| `ILME-FX2` | `1.01` | verified | verified (Wave 28E) | `mlut_fx2_v1`: word `0x18f6324` (lane 1, **shifted `1b/11/18/1c`**, req. win `0x18f6300..0x18f6340`) | Wave 28E (`42/42` Unicorn PASS) | `emulated` |
| `ILME-FX3` | `7.02` | verified | verified (Wave 28E) | `mlut_fx3_v1`: word `0x1435c80` (**lane 3**, `19/10/16/1a`, req. win `0x1435c80..0x1435cc0`) | Wave 28E (`42/42` Unicorn PASS) | `emulated` |
| `ILME-FX3A` | `2.02` | verified | verified (Wave 28E) | `mlut_fx3a_v1`: word `0x1435c80` (**lane 3**, `19/10/16/1a`, req. win `0x1435c80..0x1435cc0`) | Wave 28E (`42/42` Unicorn PASS) | `emulated` |
| `ILME-FX30` | `6.01` | verified | verified (Wave 28E) | `mlut_fx30_v1`: word `0x155d66c` (lane 1, `19/10/16/1a`, req. win `0x155d640..0x155d680`) | Wave 28E (`42/42` Unicorn PASS) | `emulated` |
| `ILME-FX6` | `6.02` | verified | verified (Wave 28E) | `mlut_fx6_v1`: word `0x1626dec` (lane 1, `19/10/16/1a`, req. win `0x1626dc0..0x1626e00`) | Wave 28E (`42/42` Unicorn PASS) | `emulated` |
| `ZV-E1` | `2.02` | verified | verified (Wave 28E) | `mlut_zv_v1`: word `0x1996784` (lane 1, `19/10/16/1a`, req. win `0x1996780..0x19967c0`) | Wave 28E (`42/42` Unicorn PASS) | `emulated` |
| `ZV-E10M2` | `1.02` | verified | verified (Wave 28E) | `mlut_zve10m2_v1`: word `0x15ff0cc` (lane 1, `19/10/16/1a`, req. win `0x15ff0c0..0x15ff100`) | Wave 28E (`42/42` Unicorn PASS) | `emulated` |

### Excluded (`ILCE-7RM5 4.00`)

`ILCE-7RM5 4.00` (`cpapp-b.bin` `3269bf6242633979`, `GetVfxMlutLookname` `0x4c9640`) ships only the **stripped 12-entry** `MLUT_LOOKNAME` table (`vintage709`, `aces`, `tando` absent). It is intentionally excluded here because it requires a dedicated `vfx_mlut` payload + `appFw.so` User LUT port analogous to `ILCE-7M4 6.02`.

> **Platform windows note:** Each of the 13 newly added `mlut_*_v1` targets requires its 64-byte aligned `inputs.coprocessor.windows` entry (listed above) added to that body's `platform.json` before loader adoption. `platform.json` is not modified by this extension. Generator/verifier: `src/gen_and_verify_mlut.py` (`588/588` Unicorn Thumb-2 PASS across all 14 29-entry bodies).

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
- **`.rela.dyn` RX cave:** The 5 position-independent AArch64 stubs (68 B) are placed at `0x16f8000..0x16f8044` inside `appFw.so` `PT_LOAD[0]` `.rela.dyn` (`0x101a8..0x170f5e8`, RX) so they no longer touch the `0x50bba58..0x50bc000` page tail used by catalogue feature `screen-cycle` (`lcdcycle_v7`). Verified with Capstone disassembly and Unicorn AArch64 emulation (`5/5` stubs + `2/2` `bl` call sites, `22/22` assertions PASS). Zero overlap with any catalogue feature across all 16 bodies.
- **Sibling coexistence on `ILCE-7M4 6.02`:**
  - `0x404b4da`, `0x404b55a`, and `0x590ab2a` share identical benign `00 -> 01` writes with `maximapple.cine-ei` (`cineei2_a7iv_v1`).
  - **Conflict (declared in `extension.json` as `"conflicts": ["maximapple.cine-ei", "maximapple.lut-custom-keys"]`):**
    - `maximapple.cine-ei` (`ILCE-7M4 6.02` only): `0x56147e0` (8-byte `R_AARCH64_RELATIVE` HAITA pointer) is redirected to `init-code+0x20` by `cineei2_a7iv_v1`, whereas `lut3d_a7iv_v1` redirects it to `appFw.so+0x50bba58`. **`ILCE-7SM3 5.01` has `0` byte overlap with `maximapple.cine-ei`.**
    - `maximapple.lut-custom-keys` (`ILCE-7M4 6.02` only): overlaps 4 identical `00 -> 01` write spans (8 bytes: `0x3f44fa4..0x3f44fa6`, `0x3f44fa9..0x3f44faa`, `0x3f9e6d0..0x3f9e6d2`, `0x3f9e6d5..0x3f9e6d8`) already written by `lut3d_a7iv_v1`. Mutual `conflicts` is declared; do not stack both on the same card.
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

### ILCE-7M4 6.02 CP hook status

The `appFw.so` LUT hooks (relocated to `.rela.dyn` RX cave `0x16f8000`) are active and offline-emulated. All 9 `cpapp-b.bin` hooks now route through a 224-byte SMP-safe one-shot MMU unlock trampoline at `cp@0x108f20..0x109000` (mapped `XN=0, AP=1 RW/NO` in Call 1; uses `DCCMVAC` on `0x01044200..0x01045000`, `TLBIALLIS`, `ICIALLU`, `BPIALL`, `DSB`, `ISB`), clearing `XN` on both payload pages `0x01044000`/`0x01045000` on first call (**OFFLINE-EMULATED ONLY — pending RAM-only hardware check of `0x108f20..0x109000`**).

## Not known / Limits

- Status labels reflect actual testing: targets marked `emulated` are **offline-emulated / statically checked only** and have not been run on physical camera hardware.
- Behavior across firmware versions other than the pinned target versions is unknown.

## Credits

Built for the [Arcane Lantern Patch Kit](https://github.com/ArcaneLantern/arcane-lantern-patch-kit) and the [Arcane Lantern](https://github.com/ArcaneLantern) camera research community.
