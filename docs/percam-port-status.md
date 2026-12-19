# Per-Camera Feature Port Pack Status

Summary of the 7 per-camera features evaluated for `arcane-lantern-patch-kit`:

| Feature | Format | Bodies Covered | Bodies Skipped / Pending | Status |
|---|---|---|---|---|
| `shutter-angle` | `alcat/1` (`catalogue/features/shutter-angle/`) | 8/10 non-native (`ILCE-6700`, `ILCE-7CM2`, `ILCE-7CR`, `ILCE-7M4`, `ILCE-7RM5`, `ILCE-7SM3`, `ZV-E1`, `ZV-E10M2`) | Native skipped: `ILME-FX2`, `ILME-FX3`, `ILME-FX3A`, `ILME-FX30`, `ILME-FX6`, `ILCE-1M2`. Divergent (binary proof): `ILCE-1`, `ILCE-9M3`. | Emulated (`appFw.so`, Core API 1) |
| `xml3x2` | `alext/1` (`extensions/maximapple.xml3x2/`) | 16/16 BIONZ XR (all bodies incl. `ILME-FX6`) | None | Emulated (`libmpr.so`, Core API 1; awaits non-`appFw.so` loader write support) |
| `ntsc30-hevc` | `alext/1` (`extensions/maximapple.ntsc30-hevc/`) | 15/16 BIONZ XR (all bodies except `ILME-FX6`) | Divergent cinema build (binary proof): `ILME-FX6` 6.02. | Emulated (`appFw.so`, Core API 1) |
| `ibis-roll-lock` | `alext/1` (`extensions/maximapple.ibis-roll-lock/`) | 12/14 IBIS (`ILCE-1`, `ILCE-6700`, `ILCE-7CM2`, `ILCE-7CR`, `ILCE-7M4`, `ILCE-7RM5`, `ILCE-7SM3`, `ILCE-9M3`, `ILME-FX3`, `ILME-FX3A`, `ILME-FX30`, `ZV-E1`) | No IBIS: `ZV-E10M2`, `ILME-FX6`. Refactored 2025 CP (binary proof): `ILME-FX2`, `ILCE-1M2`. | Emulated (`space: "cp"`, Core API 4; awaits `platform.json` windows) |
| `ddxbase` | `alext/1` (`extensions/maximapple.ddxbase/`) | 12/16 (`ILCE-6700`, `ILCE-7CM2`, `ILCE-7CR`, `ILCE-7M4`, `ILCE-7RM5`, `ILCE-7SM3`, `ILME-FX2`, `ILME-FX3`, `ILME-FX3A`, `ILME-FX30`, `ZV-E1`, `ZV-E10M2`) | `ILCE-1` 4.00 (exact hook at `0x7d6ca0`, lookup `0x7d6cae`, apply `0x7d626e`, helper `0x7d5f86`; awaits open-gate height threshold). `ILCE-1M2`, `ILCE-9M3`, `ILME-FX6`: `0` matches on gen-1/2 signature. | Emulated (`space: "cp"`, Core API 4; awaits `platform.json` windows) |
| `lens-af` | `alext/1` (`extensions/maximapple.lens-af/`) | 11/16 (`ILCE-1M2`, `ILCE-6700`, `ILCE-7CM2`, `ILCE-7CR`, `ILCE-7M4`, `ILCE-7RM5`, `ILCE-9M3`, `ILME-FX2`, `ILME-FX30`, `ZV-E1`, `ZV-E10M2`) | 5 gen-1 (`ILCE-1`, `ILCE-7SM3`, `ILME-FX3`, `ILME-FX3A`, `ILME-FX6`): `NO_MODEL_ID_FILTER`. | Emulated (`space: "cp"`, Core API 4; awaits `platform.json` windows) |
| `avdec32` | Deferred (no package emitted) | 0 | All bodies (3 kit designs exist: `avdec32_zv_v2`, `avdec32_s3_v2`, `avdec32_fx3_v1`) | Blocked by ALPK Core API 4 read-only `avcam` policy |

## Why `avdec32` is deferred

All three existing `avdec32` designs (`avdec32_zv_v2.json` — 10 code sites, hardware-verified on PAL ZV-E1 2.02; `avdec32_s3_v2.json` — 10 code sites, emulated; `avdec32_fx3_v1.json` — 11 code sites + 1 data site, hardware-verified on ILME-FX3 7.02) target **`av-cam.bin` exclusively** (`avcam_phys: 0x401000000`). None contain any AP-side `appFw.so` or `libmpr.so` writes.

ALPK Core API 4 explicitly makes `space: "avcam"` **read-only (guards only)**:

- `loader/core/interp.c:61`: `AVCAM and the rest: never written`
- `loader/core/algate.c:76`: `THE AV-CAM IMAGE (space AVCAM) is read only: its pages are mapped read-only through /dev/mem on first use.`
- `catalogue/tools/kits.py:12`: `in the av-cam image guards only.`

Accordingly, no `avdec32` module or extension was added.

## `platform.json` `inputs.coprocessor` status

Only `catalogue/cameras/ILCE-7M4/6.02/platform.json` currently populates `inputs.coprocessor` (with 5 narrow windows for `lcdfill_v2`, `nrsoff_v1`, and `dmmwb4688_v1`); the other 15 `platform.json` files leave `inputs.coprocessor` unset. No `platform.json` was modified in this pack to avoid conflicting with sibling PRs or authorizing un-emulated coprocessor windows. Exact window ranges required for each body are listed in:

- `extensions/maximapple.ibis-roll-lock/README.md`
- `extensions/maximapple.ddxbase/README.md`
- `extensions/maximapple.lens-af/README.md`
