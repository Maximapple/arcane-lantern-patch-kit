# Menus expansion status (`desqueeze-menu` and `screen-cycle`)

Offline expansion pass (`feat/alpk-menus-expansion`) covering all 16 unpacked Sony firmwares. No `platform.json` and no file modified by `#7` (`feat/catalogue-matrix-fill`) or `#8` (`feat/catalogue-community-features`) was touched.

## Summary

| Feature | Upstream (`2eb127b`) | In `#7` (untouched here) | Added here | Total | Remaining (documented below) |
|---|---:|---:|---:|---:|---:|
| `desqueeze-menu` | 5/16 | 2/16 (`ILCE-7CR`, `ILCE-7RM5`) | **2/16** (`ILCE-7SM3`, `ILCE-6700`) | **9/16** | 7/16 |
| `screen-cycle` | 6/16 | 0/16 | **0/16** | **6/16** | 10/16 |

All new entries are marked `"on": "emulator"`, `"route": null`, `"result": "passes"` (`OFFLINE-EMULATED ONLY — not yet tested on physical hardware`).

## `desqueeze-menu`

### Added here (2 bodies)

| Body | Design | Source | Catalogue output | Verification |
|---|---|---|---|---|
| `ILCE-7SM3/5.01` | `dsqmenu_s3_v1` | `a7siii-open-gate-test@feat/dsqmenu-s3` (`e6783e0`) | `catalogue/cameras/ILCE-7SM3/5.01/desqueeze-menu.json` (`core_api_min=1`, `code=8192B`, `data=4096B`, 26 guards, 29 writes, 14 `R_AARCH64_RELATIVE` ptr hooks, 8 tree entries) | `import_design.py` + `recipe.py build` + `catalogue.py card` + Unicorn AArch64 block emulation (116 cases), real `appFw.so` menu emulation (6 scenarios), ARM32 Thumb-2 `cpapp-b.bin` geometry emulation (9 states) |
| `ILCE-6700/2.00` | `dsqmenu_a6700_v1` | `a6700-open-gate-test@feat/dsqmenu-a6700` (`cb565b7`) | `catalogue/cameras/ILCE-6700/2.00/desqueeze-menu.json` (`core_api_min=1`, `code=8192B`, `data=4096B`, 24 guards, 26 writes, 14 `R_AARCH64_RELATIVE` ptr hooks, 7 tree entries) | `import_design.py` + `recipe.py build` + `catalogue.py card` + Unicorn AArch64 block emulation (109 cases), real `appFw.so` menu emulation (6 scenarios), ARM32 Thumb-2 `cpapp-b.bin` geometry emulation (9 states). Movie lines go with `lcdfill_a6700_v2`; stills lines work standalone |

Both catalogue `DSQM` v1 blocks match their source design JSONs byte-for-byte (`b4f15d65b2f5538a...` 5608 B for `ILCE-7SM3/5.01`; `b90a559ae7c0d941...` 5592 B for `ILCE-6700/2.00`).

### Remaining 7 bodies — binary proofs

Resource ID probes below count little-endian `uint32` hits in `appFw.so` for the A7 IV/A7S III/A6700 family (`0x21c6e1a`, `0x21c6e1b`, `0x21c6e1c`, `0x2008efd`, `0x2008eff`, `0x2008f0f`).

| Body | `appFw.so` (size / SHA-256 prefix) | `libObj.so` (size / SHA-256 prefix) | `cpapp-b.bin` (size / SHA-256 prefix) | Key string / ID evidence | Reason not added |
|---|---|---|---|---|---|
| `ILME-FX3/7.02` | `79,015,712` B (`545c5053a74e`) | `2,876,600` B (`c4681d209a7f`) | `15,980,568` B (`c90d00d80787`) | `DE_SQUEEZE=44`, `PRM_setting_de_squeeze_disp=1`, `SET_DE_SQUEEZE_DISP=6`, `e_set_anamo_desqueeze_scale=0`, `D_SET_ANAMO_DESQUEEZE_SCALE=0`; `0x2008efd/eff/f0f` all `0` (`0x21c6e1a=2, b=5, c=5`) | Ships Sony's native Cinema Line `setting_de_squeeze_disp` menu stack (`1.3X`/`1.5X`/`1.6X`/`1.65X`/`2.0X`) and lacks the A7 IV/S3/A6700 menu/event stack (`0x2008efd/eff/f0f` = 0, different `libObj.so`). Needs a Cinema Line-specific design if extending native ratios |
| `ILME-FX3A/2.02` | `79,015,712` B (`1c69fa202820`) | `2,876,600` B (`c4681d209a7f`) | `15,980,568` B (`7dd27e9d1b2e`) | Identical counts to `ILME-FX3/7.02` (`DE_SQUEEZE=44`, `PRM_setting_de_squeeze_disp=1`, `SET_DE_SQUEEZE_DISP=6`, `0x2008efd/eff/f0f` all `0`) | Same as `ILME-FX3/7.02`; shares byte-identical `libObj.so` (`c4681d209a7f`) |
| `ILME-FX30/6.01` | `79,032,104` B (`72d9136ff0ac`) | `2,876,600` B (`b8c1cd83c697`) | `17,220,776` B (`2877ba56332e`) | Identical counts to `ILME-FX3/7.02` (`DE_SQUEEZE=44`, `PRM_setting_de_squeeze_disp=1`, `SET_DE_SQUEEZE_DISP=6`, `0x2008efd/eff/f0f` all `0`) | Same Cinema Line native `setting_de_squeeze_disp` stack; distinct `libObj.so` (`b8c1cd83c697`) |
| `ILCE-1M2/4.00` | `94,665,016` B (`d04cc70b4138`) | `2,893,088` B (`9e5dd2479083`) | `19,190,024` B (`96b41427958c`) | `DE_SQUEEZE=22`, `PRM_setting_de_squeeze_disp=1`, `SET_DE_SQUEEZE_DISP=0`, `e_set_anamo_desqueeze_scale=3`, `D_SET_ANAMO_DESQUEEZE_SCALE=3`; all 6 resource IDs = `0` | Ships a newer `setting_de_squeeze_disp` + `de_squeeze_disp_hdmi_onoff_t` + `anamo_desqueeze_scale` stack with none of the 6 matching leaf/option resource IDs (`0x21c6e1a/b/c`, `0x2008efd/eff/f0f` = 0); distinct `libObj.so` |
| `ILME-FX6/6.02` | `50,520,424` B (`626431e07130`) | **none** (`libmpr.so` is `28,930,040` B) | `17,952,816` B (`b432af7212a4`) | `DE_SQUEEZE=17`, `No2131_DESQUEEZE_RATIO=1`, `e_set_anamo_desqueeze_scale=3`, `D_SET_ANAMO_DESQUEEZE_SCALE=3`; all 6 resource IDs = `0` | Completely different Cinema Line UI architecture (no `libObj.so`; `BKID_APP_USER_MENU_ANAMO_DE_SQUEEZE` / `No2005_monitoring_desqueeze` / `No2131_DESQUEEZE_RATIO`) |
| `ILCE-1/4.00` | `87,727,872` B (`3363623b38b6`) | `2,888,992` B (`94a6a1e53343`) | `16,743,272` B (`5c8528f46f5a`) | `DE_SQUEEZE=4`, `desqueeze=0`, `PRM_setting_de_squeeze_disp=0`, `e_set_anamo_desqueeze_scale=0`, `D_SET_ANAMO_DESQUEEZE_SCALE=0`; only `0x21c6e1b=2`, `0x2008efd=3` | No native De-Squeeze menu/event stack (only `BKID_APP_EXTERN_DE_SQUEEZE_DISP` and 3 `EXTERN_VAL_*` enum strings); requires a fresh body-specific design |
| `ILCE-9M3/4.00` | `97,216,960` B (`81a40044a4a2`) | `2,893,104` B (`34be19279ea4`) | `20,872,312` B (`5da0e9124aa9`) | `DE_SQUEEZE=4`, `desqueeze=1` (`m_anamo_desqueeze_scale_msg`), `PRM_setting_de_squeeze_disp=0`, `e_set_anamo_desqueeze_scale=0`, `D_SET_ANAMO_DESQUEEZE_SCALE=1`; only `0x2008efd=1` | No native De-Squeeze menu/event stack; requires a fresh body-specific design |

## `screen-cycle`

Existing 6/16 (`ILCE-1`, `ILCE-1M2`, `ILCE-7CM2`, `ILCE-7M4`, `ILCE-7SM3`, `ZV-E1`) remain unchanged. Only `ILCE-7M4/6.02` has `inputs.coprocessor != null` in `platform.json`; `catalogue/tools/catalogue.py` refuses card builds containing `space: "avcam"` guards on every body whose coprocessor facts are `null`.

### Remaining 10 bodies — binary proofs

No existing `lcdcycle_*` design exists for any of the 10 remaining bodies in `upstream/master`, `#7`, `#8`, or the sibling `*-open-gate-test` repos. Below are the exact `platform.json` and `av-cam.bin` checks:
- `P1` = `01000000000f00007008000017000000` (A1/A1M2/C2/S3/ZV-E1 guard pattern)
- `P1_M4` = `01000000000f00007008000010000000` (A7 IV guard pattern)
- `P2` = `8604000074040000770400007a040000` (shared guard pattern)
- Smallest existing `lcdcycle_*` routine is `1,440` B (`ILCE-7M4/6.02`, `lcdcycle_v7`); `ILCE-7CM2`'s `.rela.dyn` placement (`1,484` B) is noted in its file as not working on hardware.

| Body | `platform.json` `coprocessor` | `appFw.so` `exec_tail` (all-zero) | `av-cam.bin` SHA-256 prefix | `av-cam.bin` guard matches | Blocker |
|---|---|---|---|---|---|
| `ILCE-6700/2.00` | `null` | `275` B | `d31bdf03e736` | `P1@0x3915bc`, `P2@0x393668` (×2) | Runtime `coprocessor` facts `null`; `exec_tail` `< 1,440` B; no body-specific `lcdcycle_*` design |
| `ILCE-7CR/2.01` | `null` | `1,225` B | `f14f6f89f6ee` | `P1@0x38f760`, `P2@0x39180c` (×2) | Runtime `coprocessor` facts `null`; `exec_tail` `< 1,440` B; `ILCE-7CM2`'s `.rela.dyn` design is marked non-working on hardware |
| `ILCE-7RM5/4.00` | `null` | `1,097` B | `640740f3bbd7` | `P1@0x38ae28`, `P2@0x38ced4` (×2) | Runtime `coprocessor` facts `null`; `exec_tail` `< 1,440` B; no body-specific `lcdcycle_*` design |
| `ILCE-9M3/4.00` | `null` | `643` B | `a0b15e2573ef` | `P1@0x390560`, `P2@0x39260c` (×2) | Runtime `coprocessor` facts `null`; `exec_tail` `< 1,440` B; no body-specific `lcdcycle_*` design |
| `ILME-FX2/1.01` | `null` | `3,025` B | `93fc40d6e8f1` | `P1@0x3aaf04`, `P2@0x3acfb0` (×2) | Runtime `coprocessor` facts `null`; no body-specific `lcdcycle_*` design (button hook + `cpapp-b.bin` geometry unported) |
| `ILME-FX3/7.02` | `null` | `2,147` B | `0cb7e03a59b4` | `P1@0x3933ac`, `P2@0x395088` (×2) | Runtime `coprocessor` facts `null`; no body-specific `lcdcycle_*` design |
| `ILME-FX30/6.01` | `null` | `1,035` B | `35a17d2db013` | `P1@0x39066c`, `P2@0x3926d8` (×2) | Runtime `coprocessor` facts `null`; `exec_tail` `< 1,440` B; no body-specific `lcdcycle_*` design |
| `ILME-FX3A/2.02` | `null` | `2,099` B | `0cb7e03a59b4` | `P1@0x3933ac`, `P2@0x395088` (×2) | Runtime `coprocessor` facts `null`; shares `av-cam.bin` with `ILME-FX3/7.02`; no body-specific `lcdcycle_*` design |
| `ILME-FX6/6.02` | `null` | `1,209` B | `56684d830eab` | `P1_M4@0x3776a8`, `P2@0x37817c` (×2) | Runtime `coprocessor` facts `null`; `exec_tail` `< 1,440` B; no body-specific `lcdcycle_*` design |
| `ZV-E10M2/1.02` | `null` | `2,872` B | `e5c82df3a5f4` | `P1@0x3a648c`, `P2@0x3a84b8` (×2) | Runtime `coprocessor` facts `null`; no body-specific `lcdcycle_*` design |

All 10 bodies expose `dmm_alloc`, `dmm_free`, and `sen_dma_transfer` in `libsencore.so` (`platform.json` `facts.coprocessor.functions`), so once runtime coprocessor facts are recorded on hardware and body-specific `lcdcycle_*` designs are ported (into `exec_tail` where it fits, or into the `.code` slot), they can be imported via `catalogue/features/screen-cycle/recipe.py`.
