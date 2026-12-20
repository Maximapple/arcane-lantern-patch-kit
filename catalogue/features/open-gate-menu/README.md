# Open Gate menu

Copyright (C) 2026 Arcane Lantern — https://github.com/ArcaneLantern. GPL-3.0-only, see [LICENSE](../../../LICENSE) and [NOTICE](../../../NOTICE).

An Open Gate item in the camera's own movie menu: choose Off or an open-gate state (4K 3:2; 5.7K 3:2 where the body has it) on the camera itself.

**How to use it:** Movie Settings in the camera's menu now has Open Gate (on the FX6 it is under Project › Rec Format). Choose the size in stills (photo) mode, then switch to movie: the picture follows when movie mode is entered. If you choose it while already in movie mode, switch to stills and back before you record, or the clip may not open. Check clips on a computer: nothing here changes how the camera plays 3:2 clips. The FX6 has no stills mode and takes the choice as it is made.

**What it changes (the A7 IV):** An Open Gate item in Movie Settings (Off, 4K 3:2, 5.7K 3:2). The card holds two modules, one for NTSC and one for PAL: the camera applies the one for its own setting (each starts with a WHEN record on the camera's NTSC/PAL state). The item's block keeps the chosen state, puts it back after the power switch, and puts the raw write buffer's words itself when a state is chosen on stills.

**Where the records come from.** The kit's design `ogmenu_v7` already says where every place is. Its card records are made by the
loader's own converters from the kit's generated tables, and imported with `catalogue/tools/import_design.py`:

- every place in the camera application's file (`appFw.so`) is checked against the camera's own file when it is imported and
  each time the recipe runs: a guard's bytes and a write's old bytes are read back from it, a pointer's old value is the file's
  relocation there;
- records in the coprocessor's RAM and in the av-cam image keep the bytes the kit recorded: neither is in the files the
  catalogue checks, so the loader checks them on the camera, and the card builder checks that each coprocessor write is inside
  the body's coprocessor windows (`platform.json`);
- the blocks it needs in the loader's slots are its own allocs: the card builder places them, so no slot address is written here.

**Every body.** The A7 IV's block is built for each body by `src/ogmenu.py` from a body file (`src/bodies/<MODEL>-<FW>.toml`:
every place the block uses in that body's camera application, each checked against the body's own files when it is built) and
the body's kit (its default apply's steps, as a state with its own status). `src/menu.c` is one source for every body; a body's
layout says how its menu code keeps leaves and rows. Each body's modules pass its block cases (`src/emu_block.py`), Sony's own
menu code of that body run in an emulator with the block (Arcane Lantern's research tools), and the start-up loader's emulation
with the menu on its card (`loader/emu/`). None has run on a camera but the A7 IV, where it works from the card (NTSC; the owner's report, 17 December 2026, loader 1.9);
every other body is `test`.

| Body | Where the item is | States | Families |
|---|---|---|---|
| A7 IV 6.02 | Movie Settings | Off, 4K 3:2, 5.7K 3:2 (NTSC also 6.9K 1.6x) | NTSC, PAL |
| A7C II 2.01, FX2 1.01 | Movie Settings | Off, 4K 3:2, 5.7K 3:2 | NTSC, PAL |
| A7S III 5.01 | Movie Settings | Off, 4K 3:2 | NTSC |
| A7R V 4.00, A7CR 2.01, ZV-E1 2.02 | Movie Settings | Off, 4K 3:2 | NTSC, PAL |
| ZV-E10 II 1.02, A6700 2.00 | Movie Settings | Off, 4K 3:2 | NTSC, PAL |
| FX3 7.02, FX3A 2.02 | Movie Settings (takes over the hidden Viewfinder Magnifi. leaf) | Off, 4K 3:2 | NTSC, PAL |
| FX30 6.01 | as the FX3 | Off, 4K 3:2 (XAVC S 4K only) | NTSC, PAL |
| FX6 6.02 | Project › Rec Format (a new leaf, listed last) | Off, 4K 3:2 (XAVC-I or XAVC-L, 23.98p, FF; S&Q Motion and Proxy Rec off) | NTSC |

The FX6 has no stills mode: its block writes the kit's steps while the picture runs (its USB kit writes with the picture
stopped), in the kit's order, and puts them back in the reverse order. No menu yet on the A1, A1 II and A9 III (no open-gate
state that has not failed on a camera), the A7C (no open-gate state) and the A7 III (no start-up loader). `loader/DESIGN.md`
section 29 has the details.

**Rebuilding the blocks (`src/design2hdr.py`).** `src/ogmenu.py` reads the kit's `expected_{dmm,mp,sites,words}_*.h` tables.
`src/design2hdr.py` converts modding design JSONs into those headers (with optional `--guards-json` / `--record-json` sidecars for
minimal design JSONs that omit RAM guards or a stored drive-parameter record, and `--av-tables` for table-style `av-cam.bin`/`libmpr.so`
guards). After the `CLOCK_BOOTTIME` + SMP atomic seqlock update to `src/menu.c`, **13/13 bodies** rebuild cleanly inside `core_api 4`'s
`61440` B `code` slot limit with `non_code_eq=True` and `ptr_eq=True`:

- **11/13** bodies have full `expected_*.h` headers in their kit trees (`ILCE-6700`, `ILCE-7CM2`, `ILCE-7RM5`, `ILCE-7SM3`,
  `ILME-FX2`, `ILME-FX3`, `ILME-FX30`, `ILME-FX3A`, `ILME-FX6`, `ZV-E1`, `ZV-E10M2`).
- **`ILCE-7M4 6.02`** (12th body) rebuilds cleanly via `src/design2hdr.py` from its 11 regenerated headers + 2 existing `expected_mp_*.h`
  headers (`ogmenu_v7` 36,336 B / `ogmenu_pal_v7` 33,408 B, both within the 36,864 B alloc) and passes Unicorn `emu_block.py`
  (`ntsc`: 198/198, `pal`: 168/168; `OFFLINE-EMULATED ONLY`).
- **`ILCE-7CR 2.01`** (13th body) rebuilds cleanly from the 5 headers checked in under `src/tables/ILCE-7CR-2.01/`
  (`expected_mp_ogfile2560_hs_s_a7cr_v2.h`, `expected_mp_ogfilesi2560_a7cr_v1.h`, `expected_sites_ogsq_a7cr_v1.h`,
  `expected_words_lcdfill_a7cr_v1.h`, `expected_words_outsz2560_a7cr_v1.h`). **Provenance note:** no upstream `a7cr` kit design JSONs
  exist locally, so these 5 headers were reconstructed from the prebuilt `catalogue/cameras/ILCE-7CR/2.01/open-gate-menu.json` `.rodata`
  pool tables and cross-checked 100% against unpacked `ILCE-7CR 2.01` firmware (`cpapp-b.bin`, `av-cam.bin`, `libmpr.so`), with the
  `l19` rows grouped in `expected_mp_ogfile2560_hs_s_a7cr_v2.h` and `expected_mp_ogfilesi2560_a7cr_v1.h` left as an empty stub. Replace
  them verbatim if upstream kit design JSONs are published. Rebuilt blocks (`ogmenu_cr_v1` / `ogmenu_pal_cr_v1`) match all non-code ops
  and pointers (`19/19` ops, `allocs` unchanged at `24576`/`4096` B, rebuilt block `23200` B <= `24576` B) and pass Unicorn
  `emu_block.py` (`ntsc`: 114/114, `pal`: 114/114; `OFFLINE-EMULATED ONLY`).

All 13 prebuilt `open-gate-menu.json` files and the `ILCE-7M4 6.02` 2026-12-17 camera run record remain untouched (the 2026-12-17 camera
run applies to the prebuilt block, not the rebuilt one).

**Status:** by the run records of each camera (`catalogue.py matrix`). A body without a run record is `test`.

    python catalogue/features/open-gate-menu/recipe.py build ILCE-7M4/6.02 --firmware <extracted update> --inputs inputs.json
