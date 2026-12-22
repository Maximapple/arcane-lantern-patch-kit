# `maximapple.og60-61mp` (`alext/1`)

4K 59.94p / 50p Open Gate (`3840x2560`) + XAVC HS 4:2:2 10-bit encoder memory (`encmem`) for the 61MP IMX455 BIONZ XR bodies:

- **`ILCE-7RM5 4.00`** — underlying PR #10 design (`og60_a7r5_v6`, `ogfile2560_60p_a7r5_v1`, `encmem_a7r5_v1`) by `@lynchseattle` (`ArcaneLantern/a7rv-open-gate-test#10`, HW-tested on A7R V 4.00 NTSC 59.94p 200M, 6m20s / 22,800 frames). **This `alext/1` package is `OFFLINE-EMULATED ONLY`.**
- **`ILCE-7CR 2.01`** — cross-port verified against unpacked `a7cr_201` firmware and Unicorn Thumb emulation of `cpapp-b.bin`'s own `drvparam` calculator. **`OFFLINE-EMULATED ONLY` — NOT tested on physical `ILCE-7CR` hardware.**

## What it does

1. **`og60_sensor` (`cp` space, 21 static sites + resolved `0x820` stored record):**
   Switches drive mode `0x820` (index `21`) from the 2x2 windowed read (col 10) to the 3x3 full-height movie read (col 6, sensor mode `0x47`), fits the 60 Hz frame to `513 1/3 x 2340` (50 Hz `525 x 2740`), updates picture records 2/3 (`3168x2112 -> 3840x2560`) and ZPD records, and patches the boot-computed `0x820` stored drive-parameter record (`0x160` B on `ILCE-7RM5`, `0x170` B on `ILCE-7CR`) via `resolve`.
2. **`ogfile_60p` (`avcam` space, 90 patches + `L19` prerequisite guards):**
   Patches height `2160 -> 2560` across the 26 XAVC HS 4K / XAVC S 4K 59.94p and 50p descriptors and profiles. Guards `UNIT`, `CLIP`, and `libmpr.so` `g_videoParamComb` on the bytes left by an encoder step (`open-gate-menu` / `L19` / `N19` / `M19`), so it refuses unless that prerequisite is applied.
3. **`encmem_hs422` (`avcam` space, 1 word, controlled by `hs422` switch):**
   Changes unit-type row 3 LD block id `0x474` (50.8 MB) -> `0x486` (100.8 MB) so XAVC HS 4K 4:2:2 10-bit at `3840x2560` 59.94p/50p (59.0 MB) can allocate. All 26 descriptors have `+0x7a == 1` (one-core CD block `0x470`).

## Key differences on `ILCE-7CR 2.01`

| Item | `ILCE-7RM5 4.00` | `ILCE-7CR 2.01` |
|---|---|---|
| `cpapp-b.bin` mode count | 37 (`0x25`) | 33 (`0x21`, index `21 = 0x820` unchanged) |
| Stored record size | `0x160` (352 B) | `0x170` (368 B) |
| `drvparam` chain | `0x1774e9c -> +0x690 -> +0x10` | `0x18ad93c -> +0x684 -> +0x10` |
| Picture record `+0x948/+0x94c/+0x950` new | `0x0, 0xd30158, 0xd30264` | `0x0, 0xd72240, 0xd7234c` |
| `av-cam.bin` table shift | `+0x0` (`UNIT=0x38ceb4`) | `+0x4938` (`UNIT=0x3917ec`) |
| `libmpr.so` `COMB` base | `0x2d1658` | `0x2cdb08` |
| Variant guard offsets | `0xec, 0xed, 0xf0, 0xf1` | `0xec, 0xed, 0xf0, 0xf1` |

## Loader compatibility note

This extension uses `space: "cp"` writes and `space: "avcam"` writes (`ogfile_60p`, `encmem_hs422`). The current ALPK loader keeps `windows: []` on non-`ILCE-7M4` bodies and allows `avcam` guards only (not writes) in card bundles; this package is staged for future `cp`-window / `avcam`-write loader support and kit verification.

## Known caveats (from PR #10)

- **Shared `col 6` (`0x47`)**: FF HD (`XAVC S HD 59.94p/50p/23.98p`) shares column 6 — do not use FF HD while `og60` is applied.
- **Shared picture records**: On `ILCE-7RM5`, records 2/3 are also selected for `0x2c2`/`0x282` (absent on `ILCE-7CR`).
- **XAVC S-I 4K 59.94p/50p**: No encoder memory step — restarts on REC.
- **In-camera playback**: Randomly reports "Movie file error" on A7R V; files decode cleanly on a computer.
- **Cold boot required** to clear suspended coprocessor/encoder state.

## Rebuild & verify

```sh
python -B src/gen_og60_61mp.py --fw-root <unpacked_fw_root> --pr10-designs <pr10_designs_dir>
python -B src/gen_og60_61mp.py --fw-root <unpacked_fw_root> --pr10-designs <pr10_designs_dir> --verify-only
node tools/alext/alext.mjs check extensions/maximapple.og60-61mp
```

## Hardware scope (all 16 unpacked BIONZ XR bodies)

Verified across all 16 unpacked `cpapp-b.bin` images: only the 2 **61MP IMX455** bodies contain the `9568x6376` full-readout geometry.

| Sensor group | Bodies | Status |
|---|---|---|
| 61MP IMX455 FF | `ILCE-7RM5 4.00`, `ILCE-7CR 2.01` | **Covered (2/2)** |
| 50MP / 33MP / 24MP / 12MP FF | `ILCE-1 4.00`, `ILCE-1M2 4.00`, `ILCE-7M4 6.02`, `ILCE-7CM2 2.01`, `ILCE-7SM3 5.01`, `ILCE-9M3 4.00`, `ILME-FX2 1.01`, `ILME-FX3 7.02`, `ILME-FX3A 2.02`, `ILME-FX6 6.02`, `ZV-E1 2.02` | N/A — different sensor |
| 26MP IMX571 APS-C | `ILCE-6700 2.00`, `ILME-FX30 6.01`, `ZV-E10M2 1.02` | N/A — APS-C sensor |
