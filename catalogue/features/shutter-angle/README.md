# Shutter Angle (`shutter-angle`)

Adds lock-free dual-plane 180-degree shutter angle OSD and a unified `set_shut_seq` hook in `appFw.so` (PAL/NTSC/S&Q/Flexible Exposure support) for non-native BIONZ XR bodies.

## Covered bodies (8, offline-emulated only)

- `ILCE-6700` 2.00 (`shutter_angle_a6700`, 177 patches in `appFw.so`)
- `ILCE-7CM2` 2.01 (`shutter_angle_c2`, 174 patches in `appFw.so`)
- `ILCE-7CR` 2.01 (`shutter_angle_cr`, 174 patches in `appFw.so`, ported from `shutterangle3_c2_v1`; RX cave `0x01648000..0x01648e00` R_AARCH64_ABS64 / 0 ADRP refs, RW `.bss` `0x09880000` / 0 ADRP refs, `.rodata` UI IDs `0x02066026`/`0x0200a0c2`/`0x0200a0b3` byte-identical to `ILCE-7CM2` 2.01, Unicorn A1-A5 pass)
- `ILCE-7M4` 6.02 (`shutter_angle_a7iv`, 179 patches in `appFw.so`)
- `ILCE-7RM5` 4.00 (`shutter_angle_a7r5`, 200 patches in `appFw.so`)
- `ILCE-7SM3` 5.01 (`shutter_angle_s3`, 174 patches in `appFw.so`)
- `ZV-E1` 2.02 (`shutter_angle_zv`, 177 patches in `appFw.so`)
- `ZV-E10M2` 1.02 (`shutter_angle_zv10m2`, 173 patches in `appFw.so`)

## Skipped / pending bodies

- **Native shutter angle (no patch needed):** `ILME-FX2` 1.01, `ILME-FX3` 7.02, `ILME-FX3A` 2.02, `ILME-FX30` 6.01, `ILME-FX6` 6.02, `ILCE-1M2` 4.00.
- **Not yet ported (binary proof; requires full 47-site RE port):**
  - `ILCE-1` 4.00 (`appFw.so` SHA-256 `3363623b38b6b90432ca21ba11278a8fde21023c634a9ac19058986037683323`, 87,727,872 bytes): `ShutterAngle` string absent (non-native). Has exact `SHUTTER_TABLE` at `0x04234888` and raw UI format IDs (`0x02066026`: 3254 hits, `0x0200a0c2`: 79 hits, `0x0200a0b3`: 110 hits), `.rela.dyn` tail `R_AARCH64_ABS64` clean (`0x1347000..0x135a000`), but `OSD_FORMAT`, `OSD_VIEW_MP`, `VIEW_MP_UPDATE`, `GET_SYSMODE`, `GET_FLEX_TV_MANUAL`, `GET_CUR_SHUTTER`, and `GET_EXP_MODE` do not match `ILCE-7CM2` 2.01 signatures.
  - `ILCE-9M3` 4.00 (`appFw.so` SHA-256 `81a40044a4a2f5ec498a3666d0ba4c1a9256d9ec9fa4cceb08227e42ea6d211d`, 97,216,960 bytes): `ShutterAngle` string absent (non-native). Has exact `SHUTTER_TABLE` at `0x0444e100` and raw UI format IDs (`0x02066026`: 3264 hits, `0x0200a0c2`: 79 hits, `0x0200a0b3`: 110 hits), `.rela.dyn` tail `R_AARCH64_ABS64` clean (`0x17a0000..0x17b3000`), but the same 7 core UI/getter functions diverge structurally from `ILCE-7CM2` 2.01.

## Status

All 8 targets are **emulated** (Unicorn ARM64 verification from the source kit designs) and **not yet run on a real camera**.
Every patch address and stock byte is verified against the camera's own `appFw.so` by `catalogue.py check --firmware-root`.
