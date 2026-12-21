# Shutter Angle (loader slot)

Copyright (C) 2026 Maximapple. GPL-3.0-only, see [LICENSE](../../../LICENSE) and [NOTICE](../../../NOTICE).

Pure 8-byte pointer-hook Shutter Angle built on the loader's `code` and `data` slots (`docs/extensions/FORMAT.md` §3.5).

> **Status:** `OFFLINE-EMULATED ONLY — not yet tested on physical hardware.`

**How to use it:** In Movie or S&Q manual-Tv modes (S/M or Flexible Exposure), shutter angle starts enabled at 180 degrees. Turn the shutter dial or button to step through the 19 angles (360 to 5.6 degrees); Monitor Preview shows the active angle. Stills and auto-Tv modes stay stock.

## Design

- **One shared freestanding PIC AArch64 C block:** [`src/shutter_angle.c`](src/shutter_angle.c), compiled by [`src/shutter_angle.py`](src/shutter_angle.py) with `zig cc` (`-ffreestanding -fPIE -fno-plt -mgeneral-regs-only -Wall -Wextra -Werror`).
- **Zero `.rela.dyn` caves, zero hardcoded `.bss` addresses, zero inline `.text` writes.** Every byte of code lives in the loader's `sa-code` alloc (~2.6 KiB, `code` slot); all mutable state lives in `sa-data` (256 B, `data` slot).
- **Exact `FORMAT.md` §3.5 header at `+0x00..+0x20`:** `+0x00` branches to `+0x20`, `+0x08` receives `appFw.so` load base, `+0x10` receives `sa-data`, `+0x18` receives the original `FILE_FORMAT` setter, and hook 0 points at `{alloc: "sa-code", off: "0x20"}`.
- **Hooks are strictly last** in the module's record list so every code byte and link word is written and verified before `appFw.so` can enter the block.
- **19 shutter angles:** `360°` down to `5.6°` (default `180°`), quantized against the camera's own `build_valid_list` and shutter table in Movie `S`/`M`, S&Q `S`/`M`, and Flexible Exposure manual-Tv modes. Stills and auto-Tv modes stay stock.

## What is covered via `.data.rel.ro` `ptr` hooks

All 6 hooks per body are verified `R_AARCH64_RELATIVE` entries in `appFw.so` `.data.rel.ro`:

1. `ff_sync` — `FILE_FORMAT` `Property::set` callback (hook 0 at `sa-code +0x20`)
2. `mfps_sync` — `MOVIE_FPS` `Property::set` callback
3. `sqfps_sync` — `SQ_FPS` `Property::set` callback
4. `shut_dec0` — shutter dial/button step handler (`wrap = 0`)
5. `shut_dec1` — shutter dial/button step handler (`wrap = 1`)
6. `view_mp` — Monitor Preview widget update (`VIEW_MP_UPDATE`), formats `"180°"` etc. and hides the child descriptor badge

## Sub-hooks intentionally omitted (no direct vtable indirection)

The earlier `.rela.dyn`-cave prototype patched several inline `.text` instructions that have **no** direct `.data.rel.ro` vtable or function-pointer slot in `appFw.so`. Per `FORMAT.md` §3.5, those are **not** smuggled back as `.text` writes or caves:

- `KEY_REMAP_BL` / `KEY_REMAP_FN` (C1 button ON/OFF toggle) — only ancestor with a relocation is the key-handler thread init/loop; no per-key vtable entry. Without it, Shutter Angle starts enabled at `180°` in Movie/S&Q manual-Tv modes.
- `OSD_FORMAT` — shared `.text` helper with 27 direct `BL` callers and no vtable entry.
- `OSD_LV1` / `OSD_LV2` / `OSD_LV3` — inline branches inside LiveView builders (their enclosing view roots are in `.data.rel.ro`, left unhooked until widget-refresh timing is verified on hardware).
- `FOOTER_TOUCH_SHUTTER` — inline branch inside a shared helper with no direct vtable entry.
- `MOVIE_FPS_SYNC_B` (A7 IV) — tail branch inside a bulk sync function with no vtable entry.

## Covered bodies

| Model | Firmware | Design | `sa-code` | `sa-data` | Status |
|---|---|---|---:|---:|---|
| `ILCE-7M4` | `6.02` | `sa_slot_a7iv` | 2,528 B | 256 B | emulated |
| `ILCE-7CM2` | `2.01` | `sa_slot_a7c2` | 2,560 B | 256 B | emulated |
| `ILCE-7CR` | `2.01` | `sa_slot_a7cr` | 2,560 B | 256 B | emulated |
| `ILCE-9M3` | `4.00` | `sa_slot_a9m3` | 2,560 B | 256 B | emulated |
| `ZV-E10M2` | `1.02` | `sa_slot_zve10m2` | 2,560 B | 256 B | emulated |
| `ZV-E1` | `2.02` | `sa_slot_zve1` | 2,560 B | 256 B | emulated |
| `ILCE-7RM5` | `4.00` | `sa_slot_a7r5` | 2,592 B | 256 B | emulated |
| `ILCE-7SM3` | `5.01` | `sa_slot_a7s3` | 2,560 B | 256 B | emulated |

Three optional compile-time config macros in `src/shutter_angle.c` keep the single shared block accurate across body firmware variants while leaving the original 5 bodies unchanged (defaults: `SA_FLEX_TV_MANUAL_VAL=1u`, `SA_FF_ATTR_VAL=0xCu`, `SA_MFPS_INVALID_VAL=8u`):

- `ILCE-7RM5/4.00`: `flex_tv_manual_val = 2`, `ff_attr_val = 0xb`, `mfps_invalid_val = 7` (index `7` is invalid and falls back to `p[2]`; index `8` is `2400`).
- `ILCE-7SM3/5.01`: `flex_tv_manual_val = 2`.

### Body not yet included (`ILCE-6700/2.00`, 1 of 9)

`ILCE-6700/2.00` is intentionally omitted rather than falling back to `.text` patches or `.rela.dyn` caves:

1. **Missing `Property::set` pointer slots:** scanning `appFw.so` `.rela.dyn` finds zero `R_AARCH64_RELATIVE` slots for `ff_sync` (`0x2d93ebc`), `mfps_sync` (`0x2d9403c`), and `sqfps_sync` (`0x2d2e204`). Only `shut_dec0` (`.data` `0x4e6bc28` → `0x220a910`), `shut_dec1` (`.data` `0x4eef180` → `0x221f63c`), and `view_mp` (`.data.rel.ro` `0x4a04a48` → `0x199d348`) have relocation slots.
2. **Incompatible `build_valid_list` / `movie_fps` ABI:** `build_valid_list` (`0x30dfc74`) clears `0x130` bytes and writes 32-bit packed `(numer << 16) | denom` entries at `out_buf + 8` (vs the shared `0x3e8`-byte `struct bvl_out` with 64-bit entries at `out_buf + 0x158`), `cur_shutter` `min`/`max` sit at `+0xc`/`+0x14`, and `movie_fps` uses stride `0x18` (7 entries, invalid index `7` reads `[x0, #4]`).

## Build & verify

```sh
python catalogue/features/shutter-angle/src/shutter_angle.py build \
  catalogue/features/shutter-angle/src/bodies/ILCE-7M4-6.02.toml \
  --firmware <extracted-update> --out inputs.json

python catalogue/features/shutter-angle/recipe.py build ILCE-7M4/6.02 \
  --firmware <extracted-update> --inputs inputs.json

python catalogue/features/shutter-angle/src/emu_shutter_angle.py \
  --firmware-root <firmware-root>
```
