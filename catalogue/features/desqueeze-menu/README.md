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

### Bodies omitted (exact structural reasons)

- **`ILCE-6700/2.00`**: No native De-Squeeze Display leaf (`0x21c6e17` absent from `appFw.so`), no Viewfinder Magnifier leaf (`0x200a8a8` absent), and no `Display Option` (`0x38`/`0x3a` + `0x2006072`) custom-key group. Uses an earlier `0xa0`-byte-row menu layout with leaf callbacks shifted `-0x10` (`+0x48/+0x60/+0x68/+0x70/+0x78/+0x98`, 580 leaves) and `0x60`-stride coprocessor frame tables (2 tables at `0xe99e68`/`0xe99ec8`, vs `0x78`-stride on the ported bodies). Repurposing an unidentified hidden leaf without `string_english*.uxc` or hardware column confirmation is unsafe.
- **`ILCE-1/4.00`, `ILCE-1M2/4.00`, `ILCE-9M3/4.00`**: All three use the Alpha menu framework and have matching `cpapp-b.bin` `fit`/conditional-`moveq` `ratio` functions with 3 frame tables, but have no native De-Squeeze Display leaf (`0x21c6e17` absent from `appFw.so`). Unlike `ZV-E10M2/1.02` (which has no viewfinder and repurposed the hidden Viewfinder Magnifier leaf), these three flagship bodies all have viewfinders, and their active product column is not confirmed on hardware. Repurposing an unverified hidden leaf without `string_english*.uxc` or hardware confirmation is unsafe.
- **`ILME-FX3/7.02`, `ILME-FX30/6.01`, `ILME-FX3A/2.02`**: Use the Cinema Line `7792`-option / `0x90`-byte-row menu framework rather than the Alpha `+0x58/+0x78/+0x80/+0x88/+0xa8` leaf descriptor (`0x21c6e17` appears once at `0x43c066c`/`0x43c466c` in a record with relocations only at `+0x38` and `+0x78`). Their `cpapp-b.bin` ratio calculator uses a different two-stage `tbb` dispatch (`0x1df6ae`/`0x1df7a6` on FX3/FX3A, `0x1e2f3e`/`0x1e3036` on FX30).
- **`ILME-FX6/6.02`**: Broadcast Cinema Line architecture — no `libObj.so` (uses `liblibra.so`/`libuxengine.so`), no Alpha option index array in `appFw.so`, and neither the Alpha `fit` function nor the `ST_STOCK`/`STOCK_T` frame tables exist in `cpapp-b.bin`.
