# De-Squeeze menu

Copyright (C) 2026 Arcane Lantern — https://github.com/ArcaneLantern. GPL-3.0-only, see [LICENSE](../../../LICENSE) and [NOTICE](../../../NOTICE).

Sony's De-Squeeze Display in the camera's own menu, for anamorphic lenses: choose the ratio on the camera, and the preview follows.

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

**ILCE-7CR 2.01 (`dsqmenu_cr_v1`):** OFFLINE-EMULATED ONLY — not yet tested on physical hardware. Ported from `dsqmenu_c2_v1` (`ILCE-7CM2 2.01`): `libObj.so` is bit-for-bit identical, all 22 `appFw.so` `ptr` ops and 16 row handler prologues shift by `+0xe0`, menu tables in `.rodata` shift by `+0x4f0`, product column writes target column `8` (`0x3eae210`, `0x5a10c44`, `0x599e798..0x59ab718`), and the 13 coprocessor patches shift to `ILCE-7CR`'s `cpapp-b.bin` (`+0x20` for code blocks, `-0x11f4` for the frame-rectangle table). Verified via Unicorn ARM64 emulation (all 9 modes `0..8` match `dsqmenu_c2_v1` normalized diffs and restore cleanly to stock on `apply(0)`).

**Remaining bodies not added here (re-checked with all 16 unpacked firmwares, including `cpapp-b.bin`, `libmpr.so` and `av-cam.bin`):**
- `ILCE-6700 2.00`: `cpapp-b.bin` (`17,892,024` B) is present and contains `BB_VIDEO_DE_SQUEEZE`, `F18DevCmdSetDeSqueezeE` and `SendVDF_DeSqueeze`, but `appFw.so` lacks the menu/event handlers (`e_set_anamo_desqueeze_scale` = 0, `D_SET_ANAMO_DESQUEEZE_SCALE` = 0, only 3 `DE_SQUEEZE` enum strings and `m_anamo_desqueeze_scale_msg`, `0x21c6e1b`/`0x2008eff` = 0), and `libObj.so` is a different build (`3,274,464` B vs A7 IV `2,884,880` B and A7C II/A7CR `2,997,608` B). Needs a fresh body-specific design.
- `ILME-FX30 6.01`, `ILME-FX3A 2.02`, `ILME-FX3 7.02`: `cpapp-b.bin` is present (`17,220,776` B on FX30; `15,980,568` B on FX3A and FX3) and contains `BB_VIDEO_DE_SQUEEZE`, `SET_ANAMO_DESQUEEZE_SCALE` and `F18DevCmdSetDeSqueezeE`, and `appFw.so` has 44 `DE_SQUEEZE` strings (`1.3X`/`1.5X`/`1.65X`/`2.0X`), but lacks `e_set_anamo_desqueeze_scale` / `D_SET_ANAMO_DESQUEEZE_SCALE` and resource IDs `0x2008efd`/`0x2008eff`/`0x2008f0f` (= 0), and `libObj.so` is a different build (`2,876,600` B vs A7 IV `2,884,880` B). Needs a fresh body-specific design.
- `ILME-FX6 6.02`: `cpapp-b.bin` (`17,952,816` B) is present; `appFw.so` uses its own Cinema Line menu stack (`No2131_DESQUEEZE_RATIO`, `_monitoring_desqueeze`, `e_set_anamo_desqueeze_scale`, `D_SET_ANAMO_DESQUEEZE_SCALE`), has zero matches for `0x21c6e1b`/`0x2008efd`/`0x2008eff`/`0x2008f0f`, and has no `libObj.so` (`libmpr.so` is 28 MB).
- `ILCE-1 4.00`, `ILCE-9M3 4.00`: `libmpr.so` and `cpapp-b.bin` are present, but `appFw.so` has no native De-Squeeze strings/leaf (`dsq=2`/`dsq=4`).
- `ILCE-1M2 4.00`: `libmpr.so` and `cpapp-b.bin` are present and `appFw.so` has De-Squeeze strings (`dsq=37`), but no matching leaf resource IDs (`0x21c6e1b`/`0x2008efd`/`0x2008eff`/`0x2008f0f` = 0).
- `ILCE-7SM3 5.01`: uses a different `libObj.so` build and coprocessor display-scaler layout (`032014e0...` at `0x1e4f84` instead of the A7 IV's `03200be0...`, and a different `libObj.so` size `2,888,984` vs `2,884,880`), so it requires a fresh body-specific design rather than a direct offset shift.

    python catalogue/features/desqueeze-menu/recipe.py build ILCE-7M4/6.02 --firmware <extracted update> --inputs inputs.json
