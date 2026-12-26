# Animal Eye AF in Movie (`maximapple.animal-eye-af`)

Copyright (C) 2026 Maximapple — GPL-3.0-only. See [LICENSE](LICENSE).

Enables **Animal Eye AF during movie recording** on gen-1 BIONZ XR bodies that ship Animal Eye AF for stills only. Each target combines:
1. **`appFw.so` (`space: "app"`)**: Flips `PRM_FEATURE_MANAGER_animal_eye_af_in_movie` from `NOT_SUPPORT (1)` to `SUPPORT (0)` and clears the HAITA `general_shooting_mode=MOVIE` exclusion action count to `0`.
2. **`cpapp-b.bin` (`space: "cp"`, Core API 4)**: Bypasses the two movie-mode gates in `Camera::FC_Sync::CameraParamImpl::vfn2` (`cbnz -> b`, `cbz -> b`).

> **OFFLINE-EMULATED ONLY — not yet tested on physical hardware.** Coprocessor writes require `inputs.coprocessor` windows in `platform.json` (not modified by this branch).

## Targets

| Body | Firmware | `appFw.so` matrix / HAITA | `cpapp-b.bin` (`cp` RAM) | Required `cp` window |
|---|---|---|---|---|
| ILME-FX3 | 7.02 | `0x2f9a130` (`1->0`), `0x3dbe3c0` (`1->0`) | `0x784342`, `0x784362` | `0x784330..0x784380` |
| ILME-FX3A | 2.02 | `0x2f9a160` (`+0x30` shift, `1->0`), `0x3dbe3c0` (`1->0`) | `0x784342`, `0x784362` | `0x784330..0x784380` |
| ILCE-7SM3 | 5.01 | `0x371f6c0` (`1->0`), `0x5158d20` (`2->0`) | `0x799798`, `0x7997b8` | `0x799780..0x7997d0` |

### Skipped — native Animal Eye AF in movie / no `animal_eye_af_in_movie`

The remaining 12 hybrid/cinema bodies (`ILCE-1 4.00`, `ILCE-1M2 4.00`, `ILCE-6700 2.00`, `ILCE-7CM2 2.01`, `ILCE-7CR 2.01`, `ILCE-7M4 6.02`, `ILCE-7RM5 4.00`, `ILCE-9M3 4.00`, `ILME-FX2 1.01`, `ILME-FX30 6.01`, `ZV-E1 2.02`, `ZV-E10M2 1.02`) ship Animal Eye AF in movie natively; `ILME-FX6 6.02` has no `animal_eye_af_in_movie` string in `appFw.so`.

## Verify

```sh
node tools/alext/alext.mjs check extensions/maximapple.animal-eye-af
node tools/alext/alext.mjs build extensions/maximapple.animal-eye-af --route ram --target ILME-FX3@7.02 --target ILME-FX3A@2.02 --target ILCE-7SM3@5.01
```

## 16-body CP signature audit

The exact gen-1 disabled-movie CP gate (`01210125026c20469047` preceded by `08b1 0025 0fe0`) appears only on the 3 covered targets (`ILME-FX3 7.02`, `ILME-FX3A 2.02`, `ILCE-7SM3 5.01`).

- `ILCE-1 4.00` (`cpapp-b.bin` file offset `0x6bc04c`) uses a distinct branch shape (`0026 0025 78b9` `cbnz r0, #0x7c40a2`) and ships Animal Eye AF in movie natively in stock firmware (added in v1.30; Bird in v2.00).
- `ILME-FX6 6.02` (`cpapp-b.bin` file offset `0x685ef8`) shares the `0026 0025 78b9` shape but has no `animal_eye_af_in_movie` string in `appFw.so`.
- All remaining 11 bodies (`ILCE-1M2`, `ILCE-6700`, `ILCE-7CM2`, `ILCE-7CR`, `ILCE-7M4`, `ILCE-7RM5`, `ILCE-9M3`, `ILME-FX2`, `ILME-FX30`, `ZV-E1`, `ZV-E10M2`) have neither CP gate signature and ship Animal Eye AF in movie natively.

## Not known / Limits

- Status labels reflect actual testing: targets marked `emulated` are **offline-emulated / statically checked only** and have not been run on physical camera hardware.
- Behavior across firmware versions other than the pinned target versions is unknown.

## Credits

Built for the [Arcane Lantern Patch Kit](https://github.com/ArcaneLantern/arcane-lantern-patch-kit) and the [Arcane Lantern](https://github.com/ArcaneLantern) camera research community.
