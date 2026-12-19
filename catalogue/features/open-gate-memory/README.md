# Raw buffer for open gate

Copyright (C) 2026 Arcane Lantern — https://github.com/ArcaneLantern. GPL-3.0-only, see [LICENSE](../../../LICENSE) and [NOTICE](../../../NOTICE).

Makes the camera's raw write buffer tall enough for the 3:2 open-gate read-out. Open gate and the Open Gate menu need it.

**What it changes:** The raw write buffer's size, made tall enough for the 3:2 read-out. Four words in the coprocessor's memory manager, after a check compiled into the loader that no unit of the present division is in force. In movie mode one is, and the check refuses: a card puts this feature after the ones that do not need it, since the loader tries no module after a refused one. Leaving movie mode frees the units, so it can be put on stills.

**Where the records come from.** The kit's design `dmmwb4688_v1` already says where every place is. Its card records are made by the
loader's own converters from the kit's generated tables, and imported with `catalogue/tools/import_design.py`:

- every place in the camera application's file (`appFw.so`) is checked against the camera's own file when it is imported and
  each time the recipe runs: a guard's bytes and a write's old bytes are read back from it, a pointer's old value is the file's
  relocation there;
- records in the coprocessor's RAM and in the av-cam image keep the bytes the kit recorded: neither is in the files the
  catalogue checks, so the loader checks them on the camera, and the card builder checks that each coprocessor write is inside
  the body's coprocessor windows (`platform.json`);
- the blocks it needs in the loader's slots are its own allocs: the card builder places them, so no slot address is written here.

**Status:** by the run records of each camera (`catalogue.py matrix`). A body without a run record is `test`.

**Remaining 11 XR bodies not added here (verified offline):** `ILCE-7CR`, `ILCE-7RM5`, `ILCE-7SM3`, `ILME-FX3`, `ILME-FX3A`, `ILME-FX30`, `ZV-E10M2`, `ILCE-1`, `ILCE-1M2`, `ILCE-9M3` and `ILME-FX6` (as well as `ILCE-6700`, `ILCE-7CM2`, `ILME-FX2` and `ZV-E1`) all have `inputs.coprocessor = null` in `platform.json`. Only `ILCE-7M4 6.02` has runtime coprocessor windows read on hardware, and `catalogue.py` refuses any `space: "cp"` op when `inputs.coprocessor` is `null`. Moreover, `dmmwb4688_v1`'s `0x1f7xxxx` addresses and `dmm_units_free` values (`0x01a92d00`, `0x01472abc`, `0x01472610`, `0x000107e0`) do not appear statically in `cpapp-b.bin` (0 occurrences on `ILCE-7M4`): they live in runtime coprocessor DMM RAM and must be read on physical hardware (never guessed offline).

    python catalogue/features/open-gate-memory/recipe.py build ILCE-7M4/6.02 --firmware <extracted update> --inputs inputs.json
