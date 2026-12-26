# Cine EI & Base ISO (`maximapple.cine-ei`)

Copyright (C) 2026 Maximapple — GPL-3.0-only. See [LICENSE](LICENSE). Based on Arcane Lantern's work (https://github.com/ArcaneLantern).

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
| ILCE-7CR | 2.01 | `32013_05.2025101101` | Dedicated port from `ILCE-7CM2 2.01` | `0x56cc590` (`D-pred[0]`) | 75 / 7 | Offline-emulated only |

### Skipped — native Cinema Line bodies

`ILME-FX2 1.01`, `ILME-FX3 7.02`, `ILME-FX3A 2.02`, `ILME-FX30 6.01`, and `ILME-FX6 6.02` ship Log Shooting / Cine EI / Base ISO natively in Sony firmware and are excluded.

### Checked — not yet ported (exact binary blocker proof)

`ILCE-1 4.00`, `ILCE-1M2 4.00`, and `ILCE-9M3 4.00` all contain `BKID_APP_SETTING_LOG_SHOOTING`, `CINE_EI`, `CINE_EI_QUICK`, and `BASE_ISO`, plus 75 `NAME_OK` HAITA counters (`PRM=5, LOG=2, BI=2, SW=7, EI_A=26, EI_L=14, EI_H=20`). However, no verified per-body port exists, and four structural differences/unproven items prevent shipping a safe, Unicorn-verified `cineei2` + `ceiiso` patch without guessing:

| Field | `ILCE-1 4.00` | `ILCE-1M2 4.00` | `ILCE-9M3 4.00` |
|---|---|---|---|
| `version.txt` | `39185_14.2025110501` | `34023_06.2025100701` | `32005_07.2025101101` |
| `appFw.so` SHA-256 | `3363623b38b6b90432ca21ba11278a8fde21023c634a9ac19058986037683323` | `d04cc70b41382a147ef5c67d7e86ba706d66526aee17619767b07cbb416b77ca` | `81a40044a4a2f5ec498a3666d0ba4c1a9256d9ec9fa4cceb08227e42ea6d211d` |
| Dead `.rela.dyn` cave | `0x13394e0..0x135bd58` (141,432 B) | `0x1536688..0x1559698` (143,376 B) | `0x1792fa8..0x17b5d00` (142,680 B) |
| `Backup_write@PLT` / GOT | `0x1362a10` / `0x509fd08` (`+0` free) | `0x1560190` / `0x56d6d30` (`+0` free) | `0x17bc7f0` / `0x54d3d48` (`+0` free) |
| `THREAD_CALL` / `WRAPPER` | `0x2f70170` / `0x2f701b0` | `0x325e008` / `0x325e048` | `0x33a0a10` / `0x33a0a50` |
| `bk4_clamp_1` / `bk4_clamp_2` | `0x30254dc` / `0x302557c` (`200340b9` / `230340b9`) | `0x332c05c` / `0x332c0fc` (`200340b9` / `230340b9`) | `0x3458198` / `0x3458238` (`200340b9` / `230340b9`) |
| `RAM_LOG` / `RAM_BASE_ISO` / `ram_iso` | `0x7c25a7c` / `0x7c25620` / `0x7c25444` | `0x8333ae4` / `0x8333660` / `0x8333480` | `0x857d2f0` / `0x857ce90` / `0x857ccb0` |
| `HAITA_EVAL_FN` (`max_idx`, `stride=0xc`) | `0x20bf878` (`0xb8a`) | `0x22e73d4` (`0xbf0`) | `0x24c8d0c` (`0xbb9`) |
| `PRED[log]` (`pid` / arr / stock bytes) | `0x7d5` / `0x41ecfb8` / `01010000` | `0x7ff` / `0x470fa70` / `01010000` | `0x7d7` / `0x4409118` / **`01010100`** |
| `MenuItem` count / table cols / `Choice` stride | 1,326 / 17+1 pad / `.data.rel.ro` `0xb0` (`+0x1c`) | 1,383 / 19+1 pad / `.data.rel.ro` `0xb8` (`+0x1c`) | 1,328 / 17+1 pad / `.data.rel.ro` `0xb0` (`+0x1c`) |
| `solo`-spike col (`c[1], c[2], c[3], BASE_ISO`) | `col 4` (`solo=25`, `0,1,1,1`) | `col 3` (`solo=25`, `0,1,1,1`) | `col 8` (`solo=27`, `0,1,1,1`) |
| `MODEL_VALUE_CHANGED_..._CINE_EI_QUICK` | missing | missing | missing |
| `SHOOTING_MODE_BASE_SETTING_CINE_EI_QUICK` | missing | present | missing |
| `raw mov x1, #0x10d7` (`step8_seq`) hits | 0 | 0 | 0 |
| `ceiiso` (`DOC` / `ISO_A_M_SWITCHING_HOLD_ON`) | 0 matches (9 `iso_pid` rules checked) | 0 matches (24 `iso_pid` rules checked) | 0 matches (5 `iso_pid` rules checked) |

**Exact blockers:**

1. **Different `MenuItem`/`Choice` schema & unproven runtime `model_col`:** Unlike `ILCE-7RM5 4.00` (`.rodata` `Choice` stride `0x80`, 20 cols where `col 16` = `0` for `BASE_ISO` and `LOG_SHOOTING` `c[2]`/`c[3]`), all three flagships store `Choice` rows in `.data.rel.ro` (stride `0xb0`/`0xb8`, `cols` at `+0x1c`, 17+1 or 19+1 `u16`). Their `solo`-item spike columns (`col 4` / `col 3` / `col 8`, including sentinel `pid=0x308a`/`0x3294`/`0x3128`) already hold `c[1]=0, c[2]=1, c[3]=1, BASE_ISO=1`, whereas the consumer `Flex ISO` columns hold `c[1]=1, c[2]=0, c[3]=0` (`[5,6,7,9..16]` on `ILCE-1`/`ILCE-9M3`; `[7,8,9,11..18]` on `ILCE-1M2`). The runtime `model_col` reader in `.text` is not yet proven (0 matches for `add #0x2c/#0x1c` + `ldrh [reg, lsl #1]`), so patching `D-ui` bytes would risk modifying the wrong column or no-oping.
2. **State-machine & `PRED` divergence:** `MODEL_VALUE_CHANGED_BY_EXCLUSION_BASE_ISO_OF_CINE_EI_QUICK` is absent on all three flagships; `SHOOTING_MODE_BASE_SETTING_CINE_EI_QUICK` is absent on `ILCE-1 4.00` and `ILCE-9M3 4.00`; and `ILCE-9M3 4.00` uniquely ships `PRED[0x7d7]` = `01010100` (Cine EI Quick already enabled at predicate level).
3. **Unresolved `step8_seq_1/2` & Base ISO enum indices:** `ILCE-7RM5`'s sequence-builder signature (`str w0, [x19, #0x12c]; bl stub(mov x1, #0x10d7)`) has 0 matches on all three flagships (`0xd2821ae1` occurs 0 times). The `.rodata` ISO table (`100..20000` at `0x42e2318` / `0x4815d50` / `0x44fd878`) places `800` at index `9` and `2500` at `14`, whereas `ILCE-7RM5` uses `0x0e` / `0x13` — exact Low/High Base ISO enum indices (especially for global-shutter `ILCE-9M3`) are not yet proven.
4. **No matched `ceiiso` slot:** None of the `iso_pid`-targeted HAITA rules (`9` / `24` / `5`) matches `ISO_A_M_SWITCHING_HOLD_ON` (`0x4da9cf0` / `0x53b6520` / `0x50006f0` area) or the `ILCE-7M4`/`ILCE-7CM2` `DOC` class-map slot layout.

Sibling collision check: `Backup_write@PLT + 0` has **0** overlap on all three flagships against sibling ALPK branches (`maximapple.camid` has no `ILCE-1`/`ILCE-1M2`/`ILCE-9M3` targets; `ntsc30-hevc` touches only `0x2f31338..0x2f37b20` / `0x321e5e0..0x3225014` / `0x3361a94..0x336827c`). All findings above are **OFFLINE-EMULATED ONLY — not yet tested on physical hardware**.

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

## Not known / Limits

- Status labels reflect actual testing: targets marked `emulated` are **offline-emulated / statically checked only** and have not been run on physical camera hardware.
- Behavior across firmware versions other than the pinned target versions is unknown.
