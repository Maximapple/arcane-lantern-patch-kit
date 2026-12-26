# Worldwide 5GHz Wi-Fi Unlock (`maximapple.wifi-5ghz-unlock`)

RAM-only `alext/1` extension overriding the Wi-Fi sales-region lookup to **Region 03** and forcing `isValidWifi5GHz()` to return `1` across all **16** BIONZ XR camera firmwares.

## Two Wi-Fi hardware families

| Family | Bodies (count) | `libWlanResource.so` patch (8 B) | Region 03 meaning | `libNetService.so` patch (8 B) |
|---|---|---|---|---|
| **BCM4339** | `ILCE-6700`, `ILCE-7CM2`, `ILCE-7CR`, `ILCE-7M4`, `ZV-E1`, `ZV-E10M2` (6) | `_Z22get_bcmdhd_insmod_argshPcbch`: `mov w3, #3; strb w3, [x29, #0x4f]` (`63008052a33f0139`) | `bcm4339_*_03.txt`: `ccode=XR, regrev=77` | `isValidWifi5GHz()`: `mov w0, #1; ret` (`20008052c0035fd6`) |
| **QCA6174A** | `ILCE-1`, `ILCE-1M2`, `ILCE-7RM5`, `ILCE-7SM3`, `ILCE-9M3`, `ILME-FX2`, `ILME-FX3`, `ILME-FX30`, `ILME-FX3A`, `ILME-FX6` (10) | `_Z16setting_iw_ccodeh`: `mov w3, #3; strb w3, [x29, #0x43]` (`63008052a30f0139`) | `ccodeno.txt`: `3,BA` (`db.txt` W52 active without NO-IR + W53/W56/W58) | `isValidWifi5GHz()`: `mov w0, #1; ret` (`20008052c0035fd6`) |

On both families, **both** STA (`Backup_read(0x00A5000B)`) and AP/GO (`Backup_read(0x00A5000C)`) funnel through the single patched `bl Backup_read; tbnz w0, #31, fail` site, followed immediately by `ldrb w3, [x29, #stk]; cmp w3, #0x1d; b.gt fail`.

## Regulatory & safety notice

- **100% RAM-only, zero flash writes.** Removing the battery returns the camera to its exact factory region.
- **Note on `appFw.so` live cache:** On `ILCE-6700 2.00`, `appFw.so` `.bss` `0x08d7eb00/04` caches `wi_fi_frequency_band_dst`. Toggle `Network -> Wi-Fi -> Wi-Fi Connect` OFF -> ON once after applying so the camera re-reads `isValidWifi5GHz()`.
- Users remain responsible for complying with local 5 GHz radio / DFS regulations in their jurisdiction.

## Status

**OFFLINE-EMULATED ONLY — not yet tested on physical hardware.**

Based on `Mehanna98/Project-Wildcard-a6700` (`src/a6700_og_menu_ram.c`, verified and generalized to all 16 BIONZ XR bodies).

## Source

Genuine per-body C sources (`*_wifi5ghz.c`) live under `src/` for 14/16 targets. Separate C source files for `ILCE-7CR` and `ILME-FX3A` are not present in the local workspace.

## Not known / Limits

- Status labels reflect actual testing: targets marked `emulated` are **offline-emulated / statically checked only** and have not been run on physical camera hardware.
- Behavior across firmware versions other than the pinned target versions is unknown.

## Credits

Built for the [Arcane Lantern Patch Kit](https://github.com/ArcaneLantern/arcane-lantern-patch-kit) and the [Arcane Lantern](https://github.com/ArcaneLantern) camera research community.
