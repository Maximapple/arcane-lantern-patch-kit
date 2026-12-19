# Shutter Angle (`shutter-angle`)

Adds lock-free dual-plane 180-degree shutter angle OSD and a unified `set_shut_seq` hook in `appFw.so` (PAL/NTSC/S&Q/Flexible Exposure support) for non-native BIONZ XR bodies.

## Covered bodies (7, offline-emulated only)

- `ILCE-6700` 2.00 (`shutter_angle_a6700`, 177 patches in `appFw.so`)
- `ILCE-7CM2` 2.01 (`shutter_angle_c2`, 174 patches in `appFw.so`)
- `ILCE-7M4` 6.02 (`shutter_angle_a7iv`, 179 patches in `appFw.so`)
- `ILCE-7RM5` 4.00 (`shutter_angle_a7r5`, 200 patches in `appFw.so`)
- `ILCE-7SM3` 5.01 (`shutter_angle_s3`, 174 patches in `appFw.so`)
- `ZV-E1` 2.02 (`shutter_angle_zv`, 177 patches in `appFw.so`)
- `ZV-E10M2` 1.02 (`shutter_angle_zv10m2`, 173 patches in `appFw.so`)

## Skipped bodies

- **Native shutter angle (no patch needed):** `ILME-FX2` 1.01, `ILME-FX3` 7.02, `ILME-FX3A` 2.02, `ILME-FX30` 6.01, `ILME-FX6` 6.02, `ILCE-1M2` 4.00.
- **Not yet ported (no complete RX cave / RW state / verified build):** `ILCE-1` 4.00, `ILCE-7CR` 2.01 (47/47 static sites resolved, cave/RW not finalized), `ILCE-9M3` 4.00.

## Status

All 7 targets are **emulated** (Unicorn ARM64 verification from the source kit designs) and **not yet run on a real camera**.
Every patch address and stock byte is verified against the camera's own `appFw.so` by `catalogue.py check --firmware-root`.
