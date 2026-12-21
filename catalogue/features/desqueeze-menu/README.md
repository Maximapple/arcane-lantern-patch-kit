# De-Squeeze menu

Copyright (C) 2026 Arcane Lantern — https://github.com/ArcaneLantern. GPL-3.0-only, see [LICENSE](../../../LICENSE) and [NOTICE](../../../NOTICE).

Sony's De-Squeeze Display in the camera's own menu, for anamorphic lenses: choose the ratio on the camera, and the preview follows.

**How to use it:** The camera's menu now has De-Squeeze Display with its ratios. Choose the ratio of your anamorphic lens and the preview is stretched to match; Off puts it back.

**What it changes:** The De-Squeeze Display item and its ratios in the camera's own menu. It adds the item to the menu, a block in the loader's code slot that answers it, and the hooks that call the block. Where a
body's firmware has no De-Squeeze item of its own (the ZV-E10 II), the item takes the place of a hidden one; each body's note
says which. Its movie lines need the kit's rear-screen step, which writes the coprocessor, on the bodies whose note says so.

**Where the records come from.** The kit's design (`dsqmenu_v5` on the A7 IV; each body's file names its own) already says where every place is. Its card records are made by the
loader's own converters from the kit's generated tables, and imported with `catalogue/tools/import_design.py`:

- every place in the camera application's file (`appFw.so`) is checked against the camera's own file when it is imported and
  each time the recipe runs: a guard's bytes and a write's old bytes are read back from it, a pointer's old value is the file's
  relocation there;
- records in the coprocessor's RAM and in the av-cam image keep the bytes the kit recorded: neither is in the files the
  catalogue checks, so the loader checks them on the camera, and the card builder checks that each coprocessor write is inside
  the body's coprocessor windows (`platform.json`);
- the blocks it needs in the loader's slots are its own allocs: the card builder places them, so no slot address is written here.

**Status:** by the run records of each camera (`catalogue.py matrix`). A body without a run record is `test`.

## Shared freestanding source ports (`src/`)

The ports for `ILCE-7CR/2.01`, `ILCE-7RM5/4.00` and `ILCE-7SM3/5.01` are compiled from one shared freestanding PIC AArch64 C source ([`src/dsq_menu.c`](src/dsq_menu.c)) by Maximapple, based on Arcane Lantern's `dsqmenu_v5` / `dsqmenu_c2_v1` designs and Maximapple's `dsqmenu_zv_v1` port (`GPL-3.0-only`). All injected code and read-only tables live in the loader's `code` slot (8 KiB) and all mutable state lives in the `data` slot (4 KiB), with zero relocations, zero `.data`/`.bss`/`.got` sections and zero caves in Sony binaries. Sony's native De-Squeeze commit, apply and setter paths are never referenced or called; only Sony's getter is checked (8-word guard) and read diagnostically.

**OFFLINE-EMULATED ONLY — not yet tested on physical hardware.** No `runs/*.json` records are added for these three bodies. In accordance with `CONTRIBUTING.md` Rule 6, every coprocessor site (`cpapp-b.bin`) was verified directly against the unpacked `cpapp-b.bin` of that body and exercised in Thumb-2 Unicorn emulation across all 9 states and 6 panel codes (movie and stills).

Extra dependencies for `src/` only (`catalogue/tools/` and `catalogue/tests/` remain standard-library only): `ziglang`, `pyelftools`, `capstone`, and `unicorn`.

    python catalogue/features/desqueeze-menu/src/build_dsq_menu.py --firmware-root <dir>
    python catalogue/features/desqueeze-menu/src/emu_dsq_menu.py --firmware-root <dir>
    python catalogue/features/desqueeze-menu/recipe.py build ILCE-7M4/6.02 --firmware <extracted update> --inputs inputs.json

### Bodies ported from `src/dsq_menu.c`

| Body | Design | Menu layout | Coprocessor `cpapp-b.bin` | Status |
|---|---|---|---|---|
| `ILCE-7CR/2.01` | `dsqmenu_7cr_v1` | `0xb8`-byte rows, column 9, native leaf `0x5a10c08` (setting `0x7e8`), 6 Angle donors (`1551..1546`), Display Option custom key (`0x4b7 -> 0xd4`) | `fit 0x1f8f18`, `ratio 0x1f9140` (conditional `moveq`), 3 frame tables (`0xec311c`..`0xec324c`) | OFFLINE-EMULATED ONLY (not yet tested on physical hardware) |
| `ILCE-7RM5/4.00` | `dsqmenu_7r5_v1` | `0x80`-byte rows, column 1, separate inhibit pointer array, native leaf `0x5848fb8` (setting `0x815`), 6 Angle donors (`1646..1641`), Display Option custom key (`0x4cf -> 0xd4`) | `fit 0x1f0e54`, `ratio 0x1f107c` (direct call, no native calculator; `SJ` redirects `tbb[1]` and `tbb[2]` to `SK_ins 0x1f10b0`; `SF` split `SF`+`SFb`), 3 frame tables (`0xe89794`..`0xe898c4`) | OFFLINE-EMULATED ONLY (not yet tested on physical hardware) |
| `ILCE-7SM3/5.01` | `dsqmenu_7sm3_v1` | `0x80`-byte rows, column 1, separate inhibit pointer array, native leaf `0x585ffb8` (setting `0x815`), 6 Angle donors (`1646..1641`), Display Option custom key (`0x4cf -> 0xd4`) | `fit 0x1e4c28`, `ratio 0x1e4f64` (conditional `moveq`), 3 frame tables (`0xd4d744`..`0xd4d874`) | OFFLINE-EMULATED ONLY (not yet tested on physical hardware) |

### Existing upstream bodies (unchanged)

`ILCE-7M4/6.02` (`dsqmenu_v5`), `ILCE-7CM2/2.01` (`dsqmenu_c2_v1`), `ILME-FX2/1.01` (`dsqmenu_fx2_v1`), `ZV-E1/2.02` (`dsqmenu_zv_v1`) and `ZV-E10M2/1.02` (`dsqmenu_zve10m2_v1`) are untouched.

### Bodies omitted (exact byte/symbol-level reasons)

All eight remaining bodies in the 16-body firmware matrix were inspected directly against their unpacked `appFw.so`, `libObj.so` (where present) and `cpapp-b.bin`, and cross-checked with existing `open-gate-menu.json`, `log-gamut-rows.json` and `screen-cycle.json` records. None of the eight can be ported safely without guessing an unverified leaf, product column or string mapping:

- **`ILCE-6700/2.00` (`a6700_200`)**:
  - `appFw.so`: `0x21c6e17` (De-Squeeze Display), `0x200a8a8` (Viewfinder Magnifier), `0x21c6193` (`2:1`) and `0x21c6195` (`2.39:1`) are all **absent (`0` hits)**; `0x2006072` (`Display Option`) appears once at `0x4c46aec` (`0x4c46ae8`, `u0=0x7be`), not in an Alpha `0x38`/`0x3a` custom-key group. Its leaf descriptor (`0x4bd38c0` from `open-gate-menu.json`, `ogmenu_a67_v1`) has callbacks at `+0x20/+0x28/+0x30` (`0x2351858`/`0x2378858`/`0x23421ec`), visibility `12x u16` at `+0x38` (`[0, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 0]`), and row pointers at `+0x68/+0x78/+0x88/+0x98` pointing into `0xb0`-stride option rows (`0x4c35d08 - 0x4c35c58 = 0xb0`). `ogmenu_a67_v1` does not write the visibility array, so the exact product column within `1..10` is unconfirmed.
  - `cpapp-b.bin`: Alpha `fit` (`0x1f5f48`, `A=0x1f5f9c`, `SS=0x1f5f4c`, `SF=0x1f5fb0`) and conditional-`moveq` `ratio` (`0x1f6170`, `tbb @ 0x1f617c`), but only **2** frame tables (`0xe99e68`, `0xe99ec8`) at stride **`0x60`** (vs 3 tables at stride `0x78` on the ported bodies).
  - No `string_english*.uxc` is present in the unpacked package. Repurposing an unidentified hidden leaf without a confirmed product column is unsafe.

- **`ILCE-1/4.00` (`a1_400`), `ILCE-1M2/4.00` (`a1m2_400`), `ILCE-9M3/4.00` (`a9m3_400`)**:
  - `cpapp-b.bin`: All three have compatible Alpha `fit`, conditional-`moveq` `ratio`, and **3** frame tables at stride `0x78`:
    - `ILCE-1/4.00`: `fit 0x1e5700`, `ratio 0x1e5a3c` (`tbb @ 0x1e5a48`), `A 0x1e5754`, `SS 0x1e5704`, `T = (0xd8b884, 0xd8b8fc, 0xd8b974)`.
    - `ILCE-1M2/4.00`: `fit 0x1fac50`, `ratio 0x1faf70` (`tbb @ 0x1faf7c`), `A 0x1faca4`, `SS 0x1fac54`, `T = (0xf82404, 0xf8247c, 0xf824f4)`.
    - `ILCE-9M3/4.00`: `fit 0x1fb624`, `ratio 0x1fb84c` (`tbb @ 0x1fb858`), `A 0x1fb678`, `SS 0x1fb628`, `T = (0x115d44c, 0x115d4c4, 0x115d53c)`.
  - `appFw.so` & `libObj.so`: All three use the Alpha `option_index` array with `Angle` `2:1`/`2.39:1` rows and `libObj.so` `sys_getInstance`:
    - `ILCE-1/4.00`: `option_index @ 0x47c2ca0` (`7319` entries, `0xb0`-byte rows), `2:1` alias `0x537` (`0x4f010d0`), `2.39:1` alias `0x539` (`0x4f01230`), `libObj inst 0x170b18`, `0x200a8a8 @ 0x4f0c758` (`vis = [1, 1, 1, 0, 1, 1, 1, 1, 1, 0, 1, 1]`), `anamo_desqueeze` string hits: `0`.
    - `ILCE-1M2/4.00`: `option_index @ 0x4d27948` (`7636` entries, `0xb8`-byte rows), `2:1` alias `0x551` (`0x551c718`), `2.39:1` alias `0x553` (`0x551c888`), `libObj inst 0x1716d8`, `0x200a8a8 @ 0x550bd28` (`vis = [0, 0, 0, 1, 0, 1, 1, 0, 0, 0, 1, 0]`), shared imaging strings `PID_SET_ANAMO_DESQUEEZE_SCALE @ 0x47cbb50` and `sequence_set_anamo_desqueeze_scale @ 0x47c3270`.
    - `ILCE-9M3/4.00`: `option_index @ 0x4991540` (`7334` entries, `0xb0`-byte rows), `2:1` alias `0x534` (`0x5335f68`), `2.39:1` alias `0x536` (`0x53360c8`), `libObj inst 0x171668`, shared imaging string `PID_SET_ANAMO_DESQUEEZE_SCALE @ 0x451d478`.
  - Blocker: `0x21c6e17` (De-Squeeze Display), `0x21c6e16` and `0x21c6e1a` are **completely absent (`0` hits)** on all three. Unlike `ZV-E10M2/1.02` (which has no EVF and repurposed the hidden Viewfinder Magnifier leaf `0x4f4f098`/`0x200a8e5`), all three flagship bodies have EVFs, no `string_english*.uxc` is present, and neither `log-gamut-rows.json` nor `screen-cycle.json` pins a product column. Repurposing an unverified hidden leaf without hardware column confirmation is unsafe.

- **`ILME-FX3/7.02` (`fx3_702`), `ILME-FX30/6.01` (`fx30_601`), `ILME-FX3A/2.02` (`fx3a_202`)**:
  - `cpapp-b.bin` (correction to earlier note): All three **do** have the same `fit`, `ratio` and 3 `0x78`-stride frame tables as `ILCE-7RM5/4.00` (`SHARED_RATIO = 1`):
    - `ILME-FX3/7.02` & `ILME-FX3A/2.02`: `fit 0x1df458` (`A 0x1df4ac`, `SS 0x1df45c`), `ratio 0x1df794` (`tbb @ 0x1df7a0`, first `0x40` bytes identical to `ILCE-7RM5/4.00` `0x1f107c`), `T = (0xd2e550, 0xd2e5c8, 0xd2e640)`. A separate Cinema Line native desqueeze helper `0x1df680` (`tbb @ 0x1df6ae`) is called only when `bl #0x60eb6e` returns `1`; otherwise `0x1dfaf8` / `0x5f9394` fall through to `0x1df794`.
    - `ILME-FX30/6.01`: `fit 0x1e2ce8` (`A 0x1e2d3c`, `SS 0x1e2cec`), `ratio 0x1e3024` (`tbb @ 0x1e3030`, first `0x40` bytes identical to `ILCE-7RM5/4.00` `0x1f107c`), `T = (0xde791c, 0xde7994, 0xde7a0c)`; separate native helper `0x1e2f10` (`tbb @ 0x1e2f3e`).
  - Blocker (`appFw.so` menu architecture): They use the Cinema Line `0x98`-byte row framework (`4594` row pointers at `0x4802eb8..0x480be40` on FX3/FX3A, `4595` at `0x4806eb8..0x480fe48` on FX30; `4055` rows tagged `0x407`/`0x1e71` across `508` settings on FX3), not the Alpha `option_index` / `+0x58/+0x78/+0x80/+0x88/+0xa8` leaf descriptor. Their `ux` string IDs are numerically renumbered relative to Alpha (`0x200a094` `3:2` is absent; `0x21c6e17` appears once at `0x43c0660+0x0c` / `0x43c4660+0x0c` as row 1 of the 2-row On/Off leaf `0x43bd8b0`/`0x43c18b0`, `set=0x408`, relocations only at `+0x38` and `+0x78`; `0x21c6e18` is the 2-row leaf `0x4399218`/`0x439d218`, `set=0x4b2`; `0x21c6e16` is the help string of two 0-row leaves `0x43c4148`/`0x43d8e48`, `set=0x58b`/`0x56f`; `0x21c6e1b`/`0x21c6e1c` appear in 5 identical 5-row settings `0x64e/0x652/0x656/0x659/0x65c`; `0x21c6193` hits two non-menu records with `set=0x0` and no relocations). Although `set_param_anamo_desqueeze_scale_msg` exists (`0x3979e37` FX3, `0x397d277` FX30, `0x3979e67` FX3A) and `libObj.so` exports `sys_getInstance` (`0x16ebb8` FX3/FX3A, `0x16ebc8` FX30), there is no verified De-Squeeze Display leaf, no Alpha `Angle` donor group, no `string_english*.uxc` to confirm row identity, and `open-gate-menu.json` does not pin a single product column.

- **`ILME-FX6/6.02` (`fx6_602`)**: Broadcast Cinema Line architecture — no `libObj.so` (uses `libInfraMediaCommon.so`, `libMWF.so`, `liblibra.so`, `libmpr.so`, `libsencore.so`, `libuxengine.so`). `appFw.so` has `0` hits for `0x21c6e17`, `0x200a8a8` and `0x2006072` (`4` raw substring hits for `anamo_desqueeze`). `cpapp-b.bin` (`17,952,816` bytes) has `0` hits for the Alpha `fit` prologue (`02468a42...`) and `0` hits for `STOCK_T` (`0, 38, 640, 404`).
