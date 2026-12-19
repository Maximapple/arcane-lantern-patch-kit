# Cine EI & Base ISO (`maximapple.cine-ei`)

Copyright (C) 2026 Maximapple, Arcane Lantern — GPL-3.0-only. See [LICENSE](LICENSE).

Unlocks Sony's built-in **Cine EI**, **Cine EI Quick**, **Exposure Index**, **Base ISO auto-switching** (`ceiiso`), and **Backup clamping** (`bkclamp3`) on non-Cinema-Line BIONZ XR bodies, 100% volatile RAM-only (zero flash writes).

> **Developer-mode code extension.** Every target ships static `appFw.so` patches from the verified per-body Cine EI ports plus a small position-independent AArch64 one-shot initializer (`src/cineei_init.S`) placed in the loader's `code` slot to lower live HAITA exclusion counters (`1..3 -> val - 1`), clear grey-out cell bytes (`1 -> 0`), and set Base ISO High (`0x13` = 2500 on A6700 / ZV-E10 II) on the first call after boot.

## Modules per camera

1. **`cineei2_<cam>_v1`** (`app-code`): Static cave (`S-cave`), UI bytes (`D-ui`), predicate pointers (`D-pred`), branch hooks (`S-hook`), and the `init_code` + `state` alloc one-shot HAITA initializer hooked last via an `R_AARCH64_RELATIVE` `appFw.so` function pointer.
2. **`ceiiso_<cam>_v1`** (`app-code`): Single guarded 8-byte `ptr` update linking the body's Cine EI class slot so Base ISO is forced automatically when Cine EI is active (or clearing the HAITA rule slot on `ILCE-7RM5`).
3. **`bkclamp3_<cam>_v1`** (`app-code`): Clamps Backup writes of `BKID_APP_SETTING_LOG_SHOOTING` from Cine EI / Cine EI Quick back to stock Flexible ISO so cold boots and sudden battery pulls stay safe.

## Targets & status

Every `alext/1` target below has status **`test`** (not yet run through the ALPK loader on a physical camera).

| Body | Firmware | `version.txt` | Upstream verified source | `init_hook` (`appFw.so`) | HAITA counters / spans | Status |
|---|---|---|---|---|---|---|
| ZV-E1 | 2.02 | `32000_08.2025101101` | `zve1-open-gate-test` (`43f9959`, PR #50) | `0x4ffcdd8` (`D-pred[0]`) | 75 / 7 | USB kit hardware-tested on PAL ZV-E1 2.02; `alext/1` build offline-emulated only |
| ILCE-6700 | 2.00 | `32001_06.2025052401` | `a6700-open-gate-test` (`78750ad`) | `0x4c1a550` (`0x467` row handler) | 113 / 6 (+ `B-bih` `0x13`) | Offline-emulated only |
| ILCE-7CM2 | 2.01 | `32014_05.2025101101` | `a7cii-open-gate-test` (`859dff2`) | `0x56cc590` (`D-pred[0]`) | 75 / 7 | Offline-emulated only |
| ILCE-7M4 | 6.02 | `30181_18.2026041801` | `a7iv-open-gate-test` (`bcaa1d1`) | `0x56147e0` (`D-pred[0]`) | 76 / 7 | Offline-emulated only |
| ILCE-7SM3 | 5.01 | `39183_16.2026041504` | `a7siii-open-gate-test` (`50b3239`) | `0x5577708` (`D-pred[0]`) | 76 / 7 | Offline-emulated only |
| ILCE-7RM5 | 4.00 | `31180_08.2025103103` | `a7rv-open-gate-test` (`3800b78`) | `0x5563760` (`PRED[0x849]`) | 76 / 0 | Offline-emulated only |
| ZV-E10M2 | 1.02 | `33002_03.2025101101` | `zve10ii-open-gate-test` (`2e7bb1e`) | `0x4aafba0` (`D-pred[0]`) | 75 / 6 (+ `B-bih` `0x13`) | Offline-emulated only |

### Skipped — native Cinema Line bodies

`ILME-FX2 1.01`, `ILME-FX3 7.02`, `ILME-FX3A 2.02`, `ILME-FX30 6.01`, and `ILME-FX6 6.02` ship Log Shooting / Cine EI / Base ISO natively in Sony firmware and are excluded.

### Checked — not yet ported

- `ILCE-7CR 2.01`: shares the same `appFw.so` size (`99,960,744` B), `LOAD[1]` layout, `ceiiso` table, and `D-ui` bytes (`57/57`) with `ILCE-7CM2 2.01`, but `.text` shifts split across functions (`+0xe0` at `Backup_write@PLT` and hook 1, `+0x3cc` at `D-pred`, different layouts at hooks 2–4), so it requires a dedicated body-specific port rather than a uniform offset shift.
- `ILCE-1 4.00`, `ILCE-1M2 4.00`, `ILCE-9M3 4.00`: Cine EI tokens and `BKID_APP_SETTING_LOG_SHOOTING` are present in `appFw.so`, with no verified per-body port yet.

## Rebuild & verify

```sh
# Rebuild resources/*.bin, targets/*.json, and extension.json (no cross-compiler required)
python3 extensions/maximapple.cine-ei/tools/build_cineei.py --repos-dir <repos> --fw-root <unpacked-fw>

# Disassemble (Capstone) and emulate all 7 init blobs in Unicorn ARM64
python3 extensions/maximapple.cine-ei/tools/emu_verify.py

# Check and build with alext
node tools/alext/alext.mjs check extensions/maximapple.cine-ei
node tools/alext/alext.mjs build extensions/maximapple.cine-ei --route ram --target ILCE-7M4@6.02 --target ZV-E1@2.02
```

Notice: this extension is not yet tested on a physical camera through the ALPK start-up or RAM-only loader. Always cold-boot and test via RAM try-out before putting on a card.
