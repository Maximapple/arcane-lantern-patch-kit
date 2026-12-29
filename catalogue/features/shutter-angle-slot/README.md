# Shutter Angle (loader slot, `shutter-angle-slot`)

Copyright (C) 2026 Maximapple. GPL-3.0-only, see [LICENSE](../../../LICENSE) and [NOTICE](../../../NOTICE).

Standalone pure 8-byte pointer-hook Shutter Angle extracted for `ILCE-9M3` `4.00` under distinct feature ID `shutter-angle-slot` so it does not collide with upstream `shutter-angle`. Built on the loader's `code` and `data` slots (`docs/extensions/FORMAT.md` §3.5).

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

## `180°@23.98p` quantization (third-stop vs half-stop)

In the `ILCE-9M3` `4.00` 91-entry shutter table (`0x444e100`), entries around `1/47.96` (`180°` at `23.98p`) are:

- `[45]` `1/40` (`flags = 0x1`, third-stop only)
- `[46]` `1/45` (`flags = 0x100`, half-stop only)
- `[47]` `1/48` (`flags = 0x10101`, cinema-skipped)
- `[48]` `1/50` (`flags = 0x1`, third-stop only)
- `[49]` `1/60` (`flags = 0x101`, both third- and half-stop)

So `180°@23.98p` resolves to **`1/50`** when `build_valid_list` is called in third-stop mode (`w1 == 0`) and **`1/45`** when called in half-stop mode (`w1 != 0`). In `src/emu_shutter_angle.py`, `g_exp_mode` is initialized to `9` (nonzero), which passes `w1 = 9` to `build_valid_list` and selects the half-stop list (`1/45`).

## Static-audit caveats on `ILCE-9M3-4.00.toml`

This branch preserves the exact pure pointer-hook artifact from `feat/catalogue-shutter-angle-slot` (`a2dd8a2`) under `shutter-angle-slot` for comparison and slot-budget validation. Independent PRM-table verification against `ILCE-9M3` `4.00` `appFw.so` (`names=0x4f80ed8`, `types=0x3b53808`, `ranges=0x3b86920`, `records=0x4eb7d00`) flags the following mismatches in `src/bodies/ILCE-9M3-4.00.toml` that should be corrected before any physical-hardware test (compare with the PRM-verified upstream-architecture `shutter-angle` port on branch `feat/cat-shutter-angle-a9m3`):

- `get_sysmode` (`0x28490ac` → `0x7b7f8a8`) is `system_mode` (`3` = `_REC_MOVIE`), not `exposure_mode` (`0x28614d8` → `0x7ba1740`).
- `get_exp_mode` (`0x2852d5c` → `0x7b91fe0`) is `setting_exposure_step` (matching `shutter_angle.c`'s `build_valid_list` `w1` argument), while `emu_shutter_angle.py` drives it with exposure-mode value `9`.
- `get_flex_tv_manual` (`0x28607e0` → `0x7ba0c20`) is not `setting_shutter_speed_a_m_switching` (`0x2852c6c` → `0x7b91ef8`).
- `get_limit_mode` (`0x285631c` → `0x7b94ea0`) is not `set_bulb_enable_state` (`0x2876b84` → `0x7c0e758`).
- `model_notify` (`0x254ddd4`) is the neighboring helper (`mov w1, #1; b #0x254dc10`), not `sony_notify` (`0x254eb54`).
- `widget_set_mode` (`0x17bc480`) is `Widget::setMode(ENS1_10WidgetModeE)`, whereas the shutter view calls `0x17be0f0` (`ENS0_10WidgetModeE`).
- `hooks.view_mp` (`0x50a1140` → `0x197b0f8`) targets a different widget than the shutter view (`0x197c58c` / `0x197c7a4`).

## Covered body on this branch

| Model | Firmware | Design | `sa-code` | `sa-data` | Status |
|---|---|---|---:|---:|---|
| `ILCE-9M3` | `4.00` | `sa_slot_a9m3` | 2,560 B | 256 B | `OFFLINE-EMULATED ONLY — not yet tested on physical hardware` |

## Build & verify

```sh
python catalogue/features/shutter-angle-slot/src/shutter_angle.py build \
  catalogue/features/shutter-angle-slot/src/bodies/ILCE-9M3-4.00.toml \
  --firmware <extracted-update> --out inputs.json

python catalogue/features/shutter-angle-slot/recipe.py build ILCE-9M3/4.00 \
  --firmware <extracted-update> --inputs inputs.json

python catalogue/features/shutter-angle-slot/src/emu_shutter_angle.py \
  --firmware-root <firmware-root> --body ILCE-9M3-4.00.toml
```
