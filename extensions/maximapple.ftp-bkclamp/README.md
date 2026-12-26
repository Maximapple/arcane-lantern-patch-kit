# FTP Backup Clamp (`maximapple.ftp-bkclamp`)

Copyright (C) 2026 Maximapple — GPL-3.0-only. See [LICENSE](LICENSE).

Volatile RAM-only `appFw.so` `Backup_write` safety clamp from the hardened Wi-Fi FTP Transfer UI v2 stack (`ftpbkclamp`). Intercepts calls storing `BKID_APP_SETTING_FTP_FUNCTION` (`0x02cf03e0`) and `BKID_APP_SETTING_AUTO_FTP_TRANSFER` (`0x02cf03e8`) and clamps low byte `0x00` (ON) to `0x01` (OFF) using a read-only constant inside each body's dead `.rela.dyn` cave (0 bytes writable `.bss`, zero flash writes).

> **OFFLINE-EMULATED ONLY — not yet tested on physical hardware through the ALPK loader.** (The underlying `ZV-E1 2.02` USB-kit steps `f36`/`f37`/`f38` were hardware-verified on a PAL ZV-E1 2.02 on 2026-12-03, including battery-pull safety.)

## Targets

| Body | Firmware | Module | Cave | Hooks | Status |
|---|---|---|---|---|---|
| ZV-E1 | 2.02 | `ftpbkclamp_zv_v1` | `0x17d4310..0x17d4370` | 5 callers + Backup thread (`0x3479228`) | Offline-emulated (`alext/1`; USB-kit HW-verified; relocated from `0x17d4208` to avoid `camid_bkclamp_zv_v1`) |
| ILCE-6700 | 2.00 | `ftpbkclamp_a6700_v1` | `0x1753000..0x1753060` | 3 callers + Backup thread (`0x356ee4c`) | Offline-emulated only (relocated from `0x1752010` to avoid `aspect_bkclamp_a6700_v1`) |
| ZV-E10M2 | 1.02 | `ftpbkclamp_zve10m2_v1` | `0x15f8010..0x15f8070` | 4 callers + Backup thread (`0x31b4974`) | Offline-emulated only |

### Skipped — native FTP Transfer bodies

The remaining 13 unpacked BIONZ XR bodies (`ILCE-1 4.00`, `ILCE-1M2 4.00`, `ILCE-7CM2 2.01`, `ILCE-7CR 2.01`, `ILCE-7M4 6.02`, `ILCE-7RM5 4.00`, `ILCE-7SM3 5.01`, `ILCE-9M3 4.00`, `ILME-FX2 1.01`, `ILME-FX3 7.02`, `ILME-FX3A 2.02`, `ILME-FX30 6.01`, `ILME-FX6 6.02`) ship FTP Transfer natively in stock Sony firmware.

### Note on runtime UI steps

On ZV-E1 2.02, the full FTP Transfer UI stack also includes runtime `.bss` counter/byte clears (`ftpinhibit4`, `ftpbytes`) and menu table edits (`ftpsub`, `ftpcols2`, `ftprecs2`) that require live post-boot `.bss` state and Wi-Fi Connect = On. Only the static, safe-at-boot `ftpbkclamp` layer is packaged here; it composes with `maximapple.cine-ei` (`bkclamp3`) with zero overlapping bytes or guard collisions.

## Verify

```sh
node tools/alext/alext.mjs check extensions/maximapple.ftp-bkclamp
node tools/alext/alext.mjs build extensions/maximapple.ftp-bkclamp --route ram --target ZV-E1@2.02 --target ILCE-6700@2.00 --target ZV-E10M2@1.02
```

## Source

All 3/3 genuine generator scripts live under `src/`: `src/zve1/gen_ftpbkclamp_zv.py`, `src/a6700/gen_ftpbkclamp_a6700.py`, and `src/zve10m2/gen_ftpbkclamp_zve10m2.py`.

## 16-body audit summary

All 16 unpacked BIONZ XR `appFw.so` binaries contain numeric references to `0x02cf03e0` and `0x02cf03e8`, but only the 3 covered non-native bodies (`ZV-E1 2.02`, `ILCE-6700 2.00`, `ZV-E10M2 1.02`) require the Backup safety clamp. The remaining 13 bodies ship FTP Transfer natively in stock Sony firmware; clamping them would disable native FTP settings.

## Not known / Limits

- Status labels reflect actual testing: targets marked `emulated` are **offline-emulated / statically checked only** and have not been run on physical camera hardware.
- Behavior across firmware versions other than the pinned target versions is unknown.

## Credits

Built for the [Arcane Lantern Patch Kit](https://github.com/ArcaneLantern/arcane-lantern-patch-kit) and the [Arcane Lantern](https://github.com/ArcaneLantern) camera research community.
