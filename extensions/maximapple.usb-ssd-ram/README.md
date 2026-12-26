# USB-C SSD Recording — `mcmn_drv_scsi_open` RAM Patch (`maximapple.usb-ssd-ram`)

> **Status: OFFLINE-EMULATED ONLY — not yet tested on physical hardware.**

Strictly **RAM-only** `alext/1` extension applying the 5 verified AArch64 instructions inside `libInfraMediaCommon.so` -> `mcmn_drv_scsi_open` across all **16/16** unpacked BIONZ XR firmwares:

- `adrp` / `add` -> point `open64()` directly at `"/dev/sda"` in `.rodata`
- `xfer` -> `mov x0, #0x100000` (1 MB DMA unit)
- `spd` -> `mov w1, #0x2d0` (V90 = 720 Mbps)
- `type` -> `mov w0, #0x8202` (SDXC > 32 GB)

Zero flash writes, zero mounts, zero raw block writes, zero kernel/ioctl edits.

## Honest runtime caveat

Static `alext/1` records patch `libInfraMediaCommon.so` bytes only. Full end-to-end USB-C SSD recording also requires a runtime USB host helper (switching the USB controller role to host/DFP, redirecting the target slot's `devinfo` entry inside live `InfraMediaConfig` / `libObj.so` RAM, and unbinding/restoring on unplug). On `ILCE-6700 2.00`, `InfraMediaConfigMcmd::mp_infraIns` lives inside `libObj.so` rather than `libInfraMediaConfig.so`.

## Covered targets (16/16 bodies)

| Model | Firmware | `/version.txt` | Slots | `MCFG` singleton | `scsi_open` | 5 patched VAs (`adrp, add, xfer, spd, type`) |
|---|---|---|---|---|---|---|
| `ZV-E1` | `2.02` | `32000_08.2025101101` | single | `libInfraMediaConfig.so@0x1c478` | `0x3ef78` | `0x3efe4, 0x3eff0, 0x3f338, 0x3f340, 0x3f364` |
| `ILME-FX3` | `7.02` | `39180_21.2025122503` | dual | `libInfraMediaConfig.so@0x1c478` | `0x3e4f8` | `0x3e564, 0x3e570, 0x3e6f8, 0x3e708, 0x3e730` |
| `ILME-FX3A` | `2.02` | `39181_05.2025122504` | dual | `libInfraMediaConfig.so@0x1c478` | `0x3e4f8` | `0x3e564, 0x3e570, 0x3e6f8, 0x3e708, 0x3e730` |
| `ILCE-7SM3` | `5.01` | `39183_16.2026041504` | dual | `libInfraMediaConfig.so@0x1c498` | `0x3e558` | `0x3e5c4, 0x3e5d0, 0x3e758, 0x3e768, 0x3e790` |
| `ILCE-7M4` | `6.02` | `30181_18.2026041801` | dual | `libInfraMediaConfig.so@0x1c498` | `0x3e558` | `0x3e5c4, 0x3e5d0, 0x3e758, 0x3e768, 0x3e790` |
| `ILCE-7CM2` | `2.01` | `32014_05.2025101101` | single | `libInfraMediaConfig.so@0x1c478` | `0x3ef9c` | `0x3f008, 0x3f014, 0x3f35c, 0x3f364, 0x3f388` |
| `ILME-FX2` | `1.01` | `45002_02.2025101101` | dual | `libInfraMediaConfig.so@0x1c478` | `0x3f264` | `0x3f2d0, 0x3f2dc, 0x3f464, 0x3f474, 0x3f49c` |
| `ILCE-6700` | `2.00` | `32001_06.2025052401` | single | `libObj.so@0x32f408` | `0x3a4c0` | `0x3a52c, 0x3a538, 0x3a87c, 0x3a884, 0x3a8b0` |
| `ILME-FX30` | `6.01` | `31182_15.2025122501` | dual | `libInfraMediaConfig.so@0x1c478` | `0x3e4f8` | `0x3e564, 0x3e570, 0x3e6f8, 0x3e708, 0x3e730` |
| `ILCE-7RM5` | `4.00` | `31180_08.2025103103` | dual | `libInfraMediaConfig.so@0x1c498` | `0x3e558` | `0x3e5c4, 0x3e5d0, 0x3e758, 0x3e768, 0x3e790` |
| `ZV-E10M2` | `1.02` | `33002_03.2025101101` | single | `libInfraMediaConfig.so@0x1c478` | `0x3ef9c` | `0x3f008, 0x3f014, 0x3f35c, 0x3f364, 0x3f388` |
| `ILCE-7CR` | `2.01` | `32013_05.2025101101` | single | `libInfraMediaConfig.so@0x1c478` | `0x3ef9c` | `0x3f008, 0x3f014, 0x3f35c, 0x3f364, 0x3f388` |
| `ILCE-1` | `4.00` | `39185_14.2025110501` | dual | `libInfraMediaConfig.so@0x1c498` | `0x3e558` | `0x3e5c4, 0x3e5d0, 0x3e758, 0x3e768, 0x3e790` |
| `ILCE-1M2` | `4.00` | `34023_06.2025100701` | dual | `libInfraMediaConfig.so@0x1c498` | `0x3e558` | `0x3e5c4, 0x3e5d0, 0x3e758, 0x3e768, 0x3e790` |
| `ILCE-9M3` | `4.00` | `32005_07.2025101101` | dual | `libInfraMediaConfig.so@0x1c498` | `0x3e558` | `0x3e5c4, 0x3e5d0, 0x3e758, 0x3e768, 0x3e790` |
| `ILME-FX6` | `6.02` | `49186_18.2026091001` | dual | `libInfraMediaConfig.so@0x1c478` | `0x3eb2c` | `0x3eb98, 0x3eba4, 0x3ed2c, 0x3ed3c, 0x3ed64` |

## Verify

```sh
node tools/alext/alext.mjs check extensions/maximapple.usb-ssd-ram
node tools/alext/alext.mjs build extensions/maximapple.usb-ssd-ram --route ram --target ZV-E1@2.02
node tools/alext/alext.mjs build extensions/maximapple.usb-ssd-ram --route ram --target ILCE-7M4@6.02
```

## Credit and licence

Copyright (C) 2026 Maximapple. Based on Erlla Method 19. GPL-3.0-only; see `LICENSE`.

## Source (`v1.1.0` — Stage-45+ Sync, Host Unit-Tested Only)

Genuine reference `ILCE-1 4.00` sources live under `src/a1/`: `usb_ssd_ram_daemon.c`, `usb_ssd_ram_loader.c`, `usb_ssd_target.h`, `build_usb_ssd_ram.py`, and `test_usb_ssd_ram_a1.py` (matching the 5-instruction `mcmn_drv_scsi_open` patch pattern shipped across all 16 targets).

Synced to Stage-45+ hardening (**`OFFLINE-EMULATED ONLY — not yet tested on physical hardware` / `Host Unit-Tested Only`**):
- **`STARTING_STATE` zero-write refusal:** classifies live RAM as `VERIFIED_STOCK`, `PRE_MODIFIED_FULL`, `PRE_MODIFIED_PARTIAL`, or `UNEXPECTED` and refuses any non-stock state with `OUTCOME: REFUSED_NON_STOCK_START` and zero writes.
- **`SSD_IDENTITY` continuity:** captures disk `size_bytes`, exFAT `vbr_lba`, `vol_serial` (VBR `+0x64`), `vendor`, `model`, and `/sys/block/sda` devpath at arming; the 2 s hold loop performs zero block I/O during normal ticks (sysfs metadata only), and restores/tears down on change (`END_REASON: SSD_IDENTITY_CHANGED`).
- **Sync `CHECKPOINT:` markers:** flushed via `fsync(fileno(stderr))` at `PRE_USB_HOST`, `PRE_RAM_PATCH`, `POST_RAM_PATCH`, `PRE_RECOVERY`, and `POST_RECOVERY`.
- **Separated exit summary & recovery status:** logs `STARTING_STATE`, `END_REASON`, `RECOVERY_RAM`, `RECOVERY_USB`, `RECOVERY_STATUS` (`Verified` / `Failed` / `Unknown` / `Nothing to restore`), and `EXIT_CODE` (`5` = recovery failed, `6` = recovery unknown due to external modification).
- **Separated loader vs daemon outcomes:** `usb_ssd_ram_loader.c` emits `OUTCOME: USB_SSD_DAEMON_STARTED` (while preserving `EINTR`-safe raw syscall `read`/`write`); only the daemon emits `OUTCOME: USB_SSD_RAM_ARMED`.
- **Host recovery test:** run `pytest extensions/maximapple.usb-ssd-ram/src/a1/test_usb_ssd_ram_a1.py -v` (7 mock-`/proc/<pid>/mem` recovery scenarios + Stage-45 classification + loader checks).

## Not known / Limits

- Status labels reflect actual testing: targets marked `emulated` are **offline-emulated / statically checked only** and have not been run on physical camera hardware.
- Behavior across firmware versions other than the pinned target versions is unknown.

## Credits

Built for the [Arcane Lantern Patch Kit](https://github.com/ArcaneLantern/arcane-lantern-patch-kit) and the [Arcane Lantern](https://github.com/ArcaneLantern) camera research community.
