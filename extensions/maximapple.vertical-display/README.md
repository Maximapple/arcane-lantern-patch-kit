# Vertical Shooting Display — RAM Toggle Only (`maximapple.vertical-display`)

Copyright (C) 2026 Maximapple — GPL-3.0-only. See [LICENSE](LICENSE).

> **Status: `OFFLINE-EMULATED ONLY` — PARTIAL prototype (not yet tested on physical hardware).**

Strict **RAM-only toggle** for Sony's gated `PID 0x02cf1906` Vertical Shooting Display flag in `appFw.so` RW BSS (`0x00000000 = ON`, `0x00000001 = OFF`).

## Strict `AGENTS.md` exclusion

- **NO `/usr` read-write remount** (upstream `QAQLeonard/a7c2-tools` `aliases.c` remounts `/dev/nflasha15 /usr ext2 rw` — **REJECTED**).
- **NO UXC flash symlinks** (`/usr/share/app/image_0{0,1,2}_23_IPSX.uxc` symlinks are **NOT** created).
- Portrait icon aliasing is therefore absent; this extension applies only the volatile in-memory flag flip.

## Covered targets (2/2 gated `PID 0x02cf1906` bodies)

| Body | Firmware | Getter VA (40 B guard) | RW BSS Flag VA | Write (`OFF → ON`) |
| --- | --- | --- | --- | --- |
| `ILCE-7CM2` | `2.01` | `0x286caa0` | `0x7e732b8` | `01000000 → 00000000` |
| `ILCE-7CR` | `2.01` | `0x286ce64` | `0x7e732b8` | `01000000 → 00000000` |

### Removed in v1.1.1 (`ILCE-1M2 4.00` — bug fix)

`targets/ILCE-1M2_4.00.json` was **removed** after Wave 28E proved that hardcoded integer `0x02cf1906` (`idx=0x568`, getter `0x2696bec -> 0x793a7a0`) is **`BKID_APP_MR_SETTING_LIGHT_ON_TIME`** on `ILCE-1M2 4.00`, not `VERTICAL_DISPLAY` (`0x02cf0481`, `idx=0x7c8`). Moreover, `ILCE-1M2 4.00` already ships `3/3` native portrait `23_IPSX.uxc` icons.

## Other BIONZ XR bodies

- **Already native (`3/3` `23_IPSX.uxc` or native descriptor):** `ILCE-1M2 4.00`, `ILCE-1 4.00`, `ILCE-7M4 6.02`, `ILCE-7RM5 4.00`, `ILCE-7SM3 5.01`, `ILCE-9M3 4.00`, `ILME-FX2 1.01`, `ZV-E1 2.02`, `ZV-E10M2 1.02`.
- **Absent (0 descriptor hits):** `ILCE-6700`, `ILME-FX3`, `ILME-FX3A`, `ILME-FX30`, `ILME-FX6`.

## Verify

```sh
python3 src/verify.py --fw-root <path-to-unpacked-firmwares> --verify
node tools/alext/alext.mjs check extensions/maximapple.vertical-display
node tools/alext/alext.mjs build extensions/maximapple.vertical-display --route ram --target ILCE-7CM2@2.01
```

## 16-body BKID audit

| Body | Firmware | `BKID_APP_SETTING_VERTICAL_DISPLAY` | Status |
|---|---|---|---|
| `ILCE-7CM2` | `2.01` | `0x02cf1906` | **Covered** (RAM BSS `1->0`) |
| `ILCE-7CR` | `2.01` | `0x02cf1906` | **Covered** (RAM BSS `1->0`) |
| `ILCE-1` | `4.00` | `0x02cf18a6` | Native (N/A) |
| `ILCE-1M2` | `4.00` | `0x02cf0481` (`0x02cf1906` is `LIGHT_ON_TIME`; earlier table typo `0x02cf18a6` corrected) | Native (N/A) |
| `ILCE-7M4` | `6.02` | `0x02cf1bb1` | Native (N/A) |
| `ILCE-7RM5` | `4.00` | `0x02cf1863` | Native (N/A) |
| `ILCE-7SM3` | `5.01` | `0x02cf18a6` | Native (N/A) |
| `ILCE-9M3` | `4.00` | `0x02cf1893` | Native (N/A) |
| `ILME-FX2` | `1.01` | `0x02cf19ec` | Native (N/A) |
| `ZV-E1` | `2.02` | `0x02cf16e8` | Native (N/A) |
| `ZV-E10M2` | `1.02` | `0x02cf18a6` | Native (N/A) |
| `ILCE-6700` | `2.00` | Absent | N/A |
| `ILME-FX3` | `7.02` | Absent | N/A |
| `ILME-FX30` | `6.01` | Absent | N/A |
| `ILME-FX3A` | `2.02` | Absent | N/A |
| `ILME-FX6` | `6.02` | Absent | N/A |

## Not known / Limits

- Status labels reflect actual testing: targets marked `emulated` are **offline-emulated / statically checked only** and have not been run on physical camera hardware.
- Behavior across firmware versions other than the pinned target versions is unknown.

## Credits

Built for the [Arcane Lantern Patch Kit](https://github.com/ArcaneLantern/arcane-lantern-patch-kit) and the [Arcane Lantern](https://github.com/ArcaneLantern) camera research community.
