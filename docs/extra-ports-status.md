# Extra Ports Pack Status (`feat/alpk-extra-ports-pack`)

Summary of extensions packaged in this pack and features explicitly deferred under ALPK Core API 4 policy (does not modify `PR7`'s `docs/percam-port-status.md`).

| Feature / Extension | Format | Bodies Covered | Bodies Skipped / Pending | Status |
|---|---|---|---|---|
| `maximapple.usb-ssd-ram` | `alext/1` (`extensions/maximapple.usb-ssd-ram/`) | **16/16** BIONZ XR (`libInfraMediaCommon.so` 5-instruction `mcmn_drv_scsi_open` patch) | None (runtime USB host/devinfo redirection requires separate host helper; on `ILCE-6700`, `MCFG` lives in `libObj.so`) | Emulated (`app` / `libInfraMediaCommon.so`, Core API 1, zero flash/mount/block writes) |
| `maximapple.arri-red-curves` | `alext/1` (`extensions/maximapple.arri-red-curves/`) | **10/16** (`ILCE-6700`, `ILCE-7CM2`, `ILCE-7M4`, `ILCE-7RM5`, `ILME-FX2`, `ILCE-7SM3`, `ILME-FX3`, `ILME-FX30`, `ZV-E1`, `ZV-E10M2`) | Unported: `ILME-FX3A`, `ILCE-7CR`, `ILCE-1`, `ILCE-1M2`, `ILCE-9M3`, `ILME-FX6` | Emulated (`space: "cp"`, Core API 4; awaits `platform.json` windows; `0x02a4000d` Table A caveat) |
| `maximapple.ntsc-pal-popup-off` | `alext/1` (`extensions/maximapple.ntsc-pal-popup-off/`) | **10/16** (`ILCE-6700`, `ILCE-7CM2`, `ILCE-7M4`, `ILCE-7RM5`, `ILME-FX2`, `ILCE-7SM3`, `ILME-FX3`, `ILME-FX30`, `ZV-E1`, `ZV-E10M2`) | Unported: `ILME-FX3A`, `ILCE-7CR`, `ILCE-1`, `ILCE-1M2`, `ILCE-9M3`, `ILME-FX6` | Emulated (`appFw.so`, Core API 1; warm standby/resume cycles; companion to `#8` `hs10bit-caution-off`) |
| `hbr` | Deferred (no package emitted) | 0 | `hbr_a6700_v1`, `hbr_a7r5_v1`, `hbr_fx2_v1`, `hbr_zve10m2_v1` | **Blocked by ALPK Core API 4 read-only `avcam` policy** |
| `play57` (`av-cam.bin` parts) | Deferred (no package emitted) | 0 | `a7iv`, `a7cii`, `a6700`, `zve10m2` | **Blocked by ALPK Core API 4 read-only `avcam` policy** |
| `og60p-12mp` (`av-cam.bin` parts) | Deferred (no package emitted) | 0 | `ILCE-7SM3`, `ILME-FX3`/`ILME-FX3A`, `ZV-E1` | **Blocked by ALPK Core API 4 read-only `avcam` policy** |

## Why `hbr`, `play57`, and `og60p-12mp` (`av-cam.bin` parts) are deferred

ALPK Core API 4 explicitly makes `space: "avcam"` **read-only (guards only)**:

- `loader/core/interp.c:61`: `AVCAM and the rest: never written`
- `loader/core/algate.c:76`: `THE AV-CAM IMAGE (space AVCAM) is read only: its pages are mapped read-only through /dev/mem on first use.`
- `catalogue/tools/kits.py:12`: `in the av-cam image guards only.`

Affected designs whose core patch writes target `av-cam.bin`:

- **`hbr`:** All 4 verified designs (`hbr_a6700_v1.json`, `hbr_a7r5_v1.json`, `hbr_fx2_v1.json`, `hbr_zve10m2_v1.json`) write 160 entries exclusively to `av-cam.bin`. No AP-side or `cpapp-b.bin`-only variant exists.
- **`play57`:** `test_play57_a7iv.py`, `test_play57_c2.py`, `test_play57_a6700.py`, and `test_play57_zve10m2.py` combine `libmpr.so` playback checks with `av-cam.bin` encoder/playback descriptor writes; the `av-cam.bin` writes cannot be emitted under Core API 4.
- **`og60p-12mp`:** The 12MP full-height `3840x2560` 59.94p/50p open-gate prototypes (`a7siii-open-gate-test@87c02df`, `fx3-open-gate-test@776619b`, `zve1-open-gate-test@c5073a5`) require `av-cam.bin` writes for `ogfile2560_60p_*_v1` (90 descriptor sites) and `encmem_*_v1` (1-word `unit_table[3][1]` LD pool switch from `0x474` to `0x486`), alongside `cpapp-b.bin` and `libmpr.so` layers. Shipping only the non-`avcam` parts without `encmem`/`ogfile2560_60p` would not produce a working 12MP 60p open-gate mode.

Accordingly, zero `avcam` writes are emitted in this pack.

## `platform.json` policy

No `platform.json` file was modified in this pack. Only `catalogue/cameras/ILCE-7M4/6.02/platform.json` currently populates `inputs.coprocessor` windows.
