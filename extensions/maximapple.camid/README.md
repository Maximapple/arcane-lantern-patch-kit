# Camera ID, Reel & Position (`maximapple.camid`)

Copyright (C) 2026 Maximapple — GPL-3.0-only. See [LICENSE](LICENSE).

Unlocks **Camera ID**, **Reel Number**, **Camera Position**, and **Cam ID + Reel#** file naming on non-Cinema-Line BIONZ XR bodies (v2 with `0x30fe`/`0x3400`/`0x35dd` `UNSETTLED` setter skips + `Backup_write` safety clamp).

In this `alext/1` package, the single runtime `.bss` inhibit byte (`old: 0x01 -> new: 0x00`) on `ZV-E1`, `ILCE-7M4`, `ILCE-7CM2`, and `ILCE-7SM3` is replaced with the exact static 1-instruction `.text` bypass (`ldrb w20, [x0, #0x16] -> mov w20, #0`) used by `camid_a7r5_v1`, making every target **100% static file-backed `appFw.so`**.

> **OFFLINE-EMULATED ONLY — not yet tested on physical hardware through the ALPK loader.** (The underlying `ZV-E1 2.02` USB-kit `camid` v2 stack with `.bss` inhibit clear was hardware-verified on PAL ZV-E1 2.02.)

## Targets

| Body | Firmware | Clamp Module | Main Module | Inhibit Bypass (`.text`) | Clamped BKIDs | PLT Hook |
|---|---|---|---|---|---|---|
| ZV-E1 | 2.02 | `camid_bkclamp_zv_v1` | `camid_zv_v1` | `0x1d13fe0` (`0x7e49c10+0x16`) | `0x02cf1728`, `0x02cf02a3` | `0x17deab4` (`STUB+4`) |
| ILCE-7M4 | 6.02 | `camid_bkclamp_a7iv_v1` | `camid_a7iv_v1` | `0x1c855d8` | `0x02cf1be3`, `0x02cf0240` | `0x1716a44` (`STUB+4`) |
| ILCE-7CM2 | 2.01 | `camid_bkclamp_c2_v1` | `camid_c2_v1` | `0x1bd6df4` | `0x02cf1945`, `0x02cf02a3` | `0x165eb44` (`STUB+4`) |
| ILCE-7CR | 2.01 | `camid_bkclamp_cr_v1` | `camid_cr_v1` | `0x1bd6ed4` | `0x02cf1945`, `0x02cf02a3` | `0x165ec24` (`STUB+4`) |
| ILCE-7SM3 | 5.01 | `camid_bkclamp_s3_v1` | `camid_s3_v1` | `0x1c384ec` | `0x02cf173e`, `0x02cf02a7` | `0x16d9104` (`STUB+4`) |
| ILCE-7RM5 | 4.00 | `camid_bkclamp_a7r5_v1` | `camid_a7r5_v1` | `0x1c3a5c0` | `0x02cf1895`, `0x02cf029c`, `0x02cf1703`, `0x02cf1704`, `0x02cf18b0`, `0x02cf1894` | `0x16db040` (`STUB+0`) |
| ILCE-1M2 | 4.00 | `camid_bkclamp_a1m2_v1` | `camid_a1m2_v1` | `0x1aa20b0` | `0x02cf18ef`, `0x02cf02a5` | `0x1560194` (`STUB+4`) |

### Other bodies

- Cinema Line bodies (`ILME-FX2`, `ILME-FX3`, `ILME-FX3A`, `ILME-FX30`, `ILME-FX6`) ship Camera ID / Reel Number natively.
- `ILCE-1 4.00` & `ILCE-9M3 4.00`: no `REEL_NUMBER`, `BKID_APP_UPDATE_REQUIRED_XAVCS_FILE_NAME_REEL_NUMBER`, `FILE_NAME_FORMAT`, or `0xc9..0xd0` File Settings menu leaf in `appFw.so` (only `CAMERA_ID`/`CAMERA_POSITION` enum/BKID strings exist).
- `ILCE-1M2 4.00`: **covered** (`7/7` non-Cinema-Line Reel-capable bodies, **`7/16`** total). Support-table column-index proven via `.data.rel.ro` struct `0x521fda0` (`ptr=0x47113e0, len=5`, matching `ILCE-7RM5 4.00` `0x555fb38`); reel-scan skips `0x3041f98` and `0x304b24c`; 34/34 menu flags; pure `R_AARCH64_RELATIVE` cave `0x151f680..0x151f730` (`176 B`, 0 overlaps with existing `pr_c` targets). **OFFLINE-EMULATED ONLY** (9/9 bkclamp + 3/3 inhibit/skip Unicorn AArch64 PASS).
- `ILCE-6700 2.00`: no Camera ID / Camera Position / Reel Number feature compiled in `appFw.so` (0 matches for `FILE_NAME_CAMID_CAMERA_ID`, `FILE_NAME_CAMID_CAMERA_POSITION`, `REEL_NUMBER`, `FILE_NAME_FORMAT`, `APP_UPDATE_REQUIRED_XAVCS_FILE_NAME_REEL`; only `asrid_func_xavcs_file_name_setting_*` auto-naming/titleprefix strings and `g_XAVCS_AUTO_NAMING_REEL` exist).
- `ZV-E10M2 1.02`: skipped for the same reason as `ILCE-1 4.00` / `ILCE-9M3 4.00` — `appFw.so` contains `FILE_NAME_CAMID_CAMERA_ID` (27) and `FILE_NAME_CAMID_CAMERA_POSITION` (4) enum strings, but 0 matches for `REEL_NUMBER`, `APP_UPDATE_REQUIRED_XAVCS_FILE_NAME_REEL`, `XAVCS_FILE_NAME_REEL`, and `FILE_NAME_FORMAT` (only `g_XAVCS_AUTO_NAMING_REEL` matches `*reel*`).

> **Chaining with `bkclamp3` (`maximapple.cine-ei`):** `camid_bkclamp_*` hooks `Backup_write@PLT+4` (`ldr x17, [x16, #got_off]`) on `ZV-E1`, `ILCE-7M4`, `ILCE-7CM2`, `ILCE-7CR`, `ILCE-7SM3`, and `ILCE-1M2` (replaying `adrp x16; ldr x17; b STUB+8`) so it stacks cleanly with `bkclamp3` at `STUB+0` with **0 byte overlap**. On `ILCE-7RM5`, `camid_bkclamp_a7r5_v1` sits at `STUB+0` and chains directly into `bkclamp3_a7r5_v1` at `STUB+4`.

## Verify

```sh
node tools/alext/alext.mjs check extensions/maximapple.camid
node tools/alext/alext.mjs build extensions/maximapple.camid --route ram --target ZV-E1@2.02 --target ILCE-7M4@6.02 --target ILCE-7CM2@2.01 --target ILCE-7CR@2.01 --target ILCE-7SM3@5.01 --target ILCE-7RM5@4.00 --target ILCE-1M2@4.00
```

## Source

Genuine per-body `camid_bkclamp_pb.c`, `build_camid_*.py`, `gen_camid_*.py`, and `gen_camid_bkclamp_*.py` sources live under `src/` for 4/7 targets (`a7cii`, `a7iv`, `a7siii`, `zve1`). Generators for `ILCE-7RM5`, `ILCE-7CR`, and `ILCE-1M2` are not present in this repository.

## 16-body audit summary

All 16 unpacked BIONZ XR `appFw.so` binaries were scanned for `FILE_NAME_CAMID_CAMERA_ID`, `FILE_NAME_CAMID_CAMERA_POSITION`, `REEL_NUMBER`, and `APP_UPDATE_REQUIRED_XAVCS_FILE_NAME_REEL`:

- **Covered (7/7 non-Cinema-Line Reel-capable bodies):** `ZV-E1 2.02`, `ILCE-7M4 6.02`, `ILCE-7CM2 2.01`, `ILCE-7CR 2.01`, `ILCE-7SM3 5.01`, `ILCE-7RM5 4.00`, `ILCE-1M2 4.00` (all have `id=27, pos=4, reel=10, upd_req_reel=1`).
- **Native Cinema Line (5):** `ILME-FX2 1.01`, `ILME-FX3 7.02`, `ILME-FX3A 2.02`, `ILME-FX30 6.01`, `ILME-FX6 6.02`.
- **No Reel support compiled in (3):** `ILCE-1 4.00`, `ILCE-9M3 4.00`, `ZV-E10M2 1.02` (`id=27, pos=4, reel=0, upd_req_reel=0`).
- **No CamID compiled in (1):** `ILCE-6700 2.00` (`id=0, pos=0, reel=0, upd_req_reel=0`).

## Not known / Limits

- Status labels reflect actual testing: targets marked `emulated` are **offline-emulated / statically checked only** and have not been run on physical camera hardware.
- Behavior across firmware versions other than the pinned target versions is unknown.

## Credits

Built for the [Arcane Lantern Patch Kit](https://github.com/ArcaneLantern/arcane-lantern-patch-kit) and the [Arcane Lantern](https://github.com/ArcaneLantern) camera research community.
