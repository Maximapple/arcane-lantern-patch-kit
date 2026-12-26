# Full-Frame HEVC 4K 29.97p (`maximapple.ntsc30-hevc`)

Switches XAVC S 4K `VideoParamComb` (VPC) selectors in `appFw.so` `PT_LOAD[0]` (`space: "app"`, Core API 1) from AVC to HEVC 10-bit in both `mpr_SetMovieRecParam` (record path) and `convert2MovieMainParams` (status / remaining-time path):

- **4:2:0 path:** `VPC 0` (AVC 4:2:0 8-bit) → `VPC 5` (HEVC 4:2:0 10-bit)
- **4:2:2 path:** `VPC 2` (AVC 4:2:2 10-bit) → `VPC 7` (HEVC 4:2:2 10-bit)

Both paths are updated together with zero code caves, preserving `w23` at the join label in `convert2MovieMainParams`.

## Covered bodies (15/16 BIONZ XR, offline-emulated only)

| Body | Firmware | Module | Mode | Sites | Source |
|---|---|---|---|---|---|
| `ILCE-1` | `4.00` | `ntsc30hevc_a1` | 6-site direct | 6 | Newly ported & Unicorn-emulated |
| `ILCE-1M2` | `4.00` | `ntsc30hevc_a1m2` | 6-site direct | 6 | Newly ported & Unicorn-emulated |
| `ILCE-6700` | `2.00` | `ntsc30hevc_a6700` | 5-site branch-retarget | 5 | `ntsc30_hevc_a6700_v1` |
| `ILCE-7CM2` | `2.01` | `ntsc30hevc_c2` | 6-site direct | 6 | `ntsc30_hevc_c2_v1` |
| `ILCE-7CR` | `2.01` | `ntsc30hevc_cr` | 6-site direct | 6 | Newly ported & Unicorn-emulated |
| `ILCE-7M4` | `6.02` | `ntsc30hevc_a7iv` | 6-site direct | 6 | `ntsc30_hevc_a7iv_v1` |
| `ILCE-7RM5` | `4.00` | `ntsc30hevc_a7r5` | 6-site direct | 6 | `ntsc30_hevc_a7r5_v1` |
| `ILCE-7SM3` | `5.01` | `ntsc30hevc_s3` | 6-site direct | 6 | `ntsc30_hevc_s3_v1` |
| `ILCE-9M3` | `4.00` | `ntsc30hevc_a9m3` | 6-site direct | 6 | Newly ported & Unicorn-emulated |
| `ILME-FX2` | `1.01` | `ntsc30hevc_fx2` | 6-site direct | 6 | `ntsc30_hevc_fx2_v1` |
| `ILME-FX3` | `7.02` | `ntsc30hevc_fx3` | 5-site branch-retarget | 5 | `ntsc30_hevc_fx3_v1` |
| `ILME-FX30` | `6.01` | `ntsc30hevc_fx30` | 5-site branch-retarget | 5 | `ntsc30_hevc_fx30_v1` |
| `ILME-FX3A` | `2.02` | `ntsc30hevc_fx3a` | 5-site branch-retarget | 5 | `ntsc30_hevc_fx3a_v1` |
| `ZV-E1` | `2.02` | `ntsc30hevc_zv` | 6-site direct | 6 | `ntsc30_hevc_zv_v1` |
| `ZV-E10M2` | `1.02` | `ntsc30hevc_zve10m2` | 6-site direct | 6 | `ntsc30_hevc_zve10m2_v1` |

- **6-site direct:** patches `rd_420_mov`, `rd_420_b` (`-4` bytes to hit `str w0, [x29, #frame_off]`), `rd_422_mov`, `s_420_mov`, `s_420_b` (`-4` bytes to hit `str w0, [x19]`), and `s_422_mov`. On all 4 newly ported bodies, `rd_420_mov` and `rd_422_mov` each have a single caller (`cbz` and `b.eq` inside `mpr_SetMovieRecParam`).
- **5-site branch-retarget:** retargets `cbz`/`b.eq` (`rd_420_br`, `rd_422_br`) in `mpr_SetMovieRecParam` so the shared jump-table `mov w0, #2` instruction remains untouched, plus the 3 `convert2MovieMainParams` sites.

## Skipped body (binary proof)

- **`ILME-FX6` 6.02**: cinema firmware build (`appFw.so` SHA-256 `626431e071302ff7b092273c1f2b30773ec049c0195adafac822dca4c659196a`, 50,520,424 bytes; `libmpr.so` SHA-256 `f3c0e3c8c12415b7ec6225736f847a27ac320b761ef88c7c63a8616349df09a3`, 28,930,040 bytes). Neither `mov w0, #0x96; str w0, [x1, #-4]!` nor `ldr w0, [x0, #0xc]; str w0, [x20]` nor `str wzr, [x19]; b #-44` appears anywhere in `appFw.so`. Separate cinema XAVC-L/I reverse engineering is required.

## `libmpr.so` rate-check note

This extension patches **`appFw.so` only** (zero `libmpr.so` writes). Note that in `libmpr.so`, `getMediaTransferRateCheckType_Normal_HEVC_Long_4K` contains rows only for `fps_cls` `0` (50/60p), `3` (24p), and `4` (100/120p). NTSC 29.97p (`fps_code` 4/6 → `fps_cls` 1) returns `rate_class = 0` unless the card-speed check is bypassed or `norm_fps` maps `4, 6 -> 3`.

## Status

All 15 targets are **emulated** (offline Unicorn ARM64 verification; source kit designs for the 11 Wave 2B/4B bodies and direct Unicorn emulation for the 4 newly ported bodies `ILCE-1`, `ILCE-1M2`, `ILCE-7CR`, `ILCE-9M3`). **Not yet run on a real camera.**

## Source

The shared reference helper C source lives at `src/ntsc30_hevc.c` (identical across the `ntsc30_hevc` per-body builds).

### Relationship to Patch Kit 0.3.2 `hevc-25p`

`ntsc30-hevc` switches XAVC S 4K 29.97p selectors to HEVC 10-bit 4:2:0 only (requiring `cardspeed-off` from the 0.3.2 catalogue when using slower cards). It is separate from the 0.3.2 `hevc-25p` feature.

## Not known / Limits

- Status labels reflect actual testing: targets marked `emulated` are **offline-emulated / statically checked only** and have not been run on physical camera hardware.
- Behavior across firmware versions other than the pinned target versions is unknown.

## Credits

Built for the [Arcane Lantern Patch Kit](https://github.com/ArcaneLantern/arcane-lantern-patch-kit) and the [Arcane Lantern](https://github.com/ArcaneLantern) camera research community.
