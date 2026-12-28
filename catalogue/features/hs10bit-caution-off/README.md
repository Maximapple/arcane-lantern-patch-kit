# Suppress XAVC HS 10-bit playback caution (`hs10bit-caution-off`)

This feature suppresses the *"A corresponding environment is required for playback of movies recorded in XAVC HS 4:2:2 10bit."* playback-environment caution popup across **15/16** unpacked firmwares; it does not silence thermal, battery, or card-speed cautions.

**Status: Not yet run on a real camera.** No `runs/*.json` records are included.

**How to use it:** Select an XAVC HS 4:2:2 10-bit recording mode in the menu or Fn screen: the playback-environment caution popup no longer appears. Thermal, battery, and card-speed cautions stay active as stock.

Copyright (C) 2026 Maximapple. GPL-3.0-only, see [LICENSE](../../../LICENSE) and [NOTICE](../../../NOTICE).

## How it works

Each firmware assigns a caution ID for the XAVC HS 10-bit playback notice (`hs_id`) and a `CAUTION_ID_NO_CAUTION_DISPLAY` ID (`no_caution_id`). The recipe rewrites three categories of sites in `appFw.so`:

1. **Rec Setting / File Format selection branches (`branches`)**: replaces a `tbnz` / `b.ne` guard immediately before `mov w0, #<hs_id>` with an unconditional `b` to the same target. The trailing `mov w0, #<hs_id>` is guarded.
2. **Caution getters and option-row constructors (`getters`)**: rewrites `mov wD, #<hs_id>` to `mov wD, #<no_caution_id>`. Every entry MUST declare a structural anchor `kind` from the table below; bare or unanchored `mov` instructions are refused by both `verify()` (with firmware) and `modules()` (with or without firmware, via the recorded guard bytes).
3. **Menu option-row `caution_id` fields (`option_rows`)**: rewrites the `uint32_t` field in `.data.rel.ro` from `<hs_id>` to `<no_caution_id>`, guarded by the preceding 12-byte option-row header (`-1`, ptr/id, `-1`).

## Getter and constructor anchor kinds

Every `getters` entry carries adjacent `guard` ops that do not overlap any other op. Constructor kinds (`ctor_bl_*`) also guard the callee's 4-byte prologue (deduplicated per target) and `verify()` follows the `bl` target to confirm it consumes `w3`/`w5`. Epilogue-branch kinds (`branch_to_epilogue`, `csel_alt_branch_epi`) also have their branch target verified as the matching getter epilogue in `verify()`.

| Anchor `kind` | Structural pattern around `mov wD, #<hs_id>` (`at`) | Guarded anchor spans | Count (15 bodies) |
|---|---|---|---|
| `epilogue_ret` | `mov w0, #<no_id>; b.ne at+4; mov w0, #<hs_id>; ldp x19,x20; ldp x29,x30; ret` | `at-8` (8B), `at+4` (12B) | 60 |
| `csel_no_id` | `cmp; mov w1, #<hs_id>; mov w0, #<no_id>; ldp x19,x20; csel w0,w1,w0,eq; ldp x29,x30; ret` | `at-4` (4B), `at+4` (20B) | 30 |
| `csel_alt_pair` | `mov w1, #<alt>; mov w0, #<hs_id>; ldp x19,x20; csel w0,w1,w0,eq\|hi; ldp x29,x30; ret` | `at-4` (4B), `at+4` (16B) | 24 |
| `csel_alt_cmp` | `cmp; mov w1, #<hs_id>; mov w0, #<alt>; csel w0,w0,w1,hi; ldp x19,x20; ldp x29,x30; ret` | `at-4` (4B), `at+4` (20B) | 11 |
| `csel_alt_eq_w0` | `cmp; mov w1, #<alt>; mov w0, #<hs_id>; csel w0,w0,w1,eq; ldp x19,x20; ldp x29,x30; ret` | `at-8` (8B), `at+4` (16B) | 3 |
| `csel_alt_w20` | `cmp; mov w0, #<alt>; mov w20, #<hs_id>; csel w20,w20,w0,eq; mov w0,w20; ldr x21; ldp; ldp; ret` | `at-8` (8B), `at+4` (24B) | 12 |
| `csel_alt_branch_epi` | `cmp; mov w0, #<hs_id>; mov w19, #<alt>; csel w19,w19,w0,eq; b <epilogue>` | `at-4` (4B), `at+4` (12B) | 2 |
| `csel_alt_ccmp` | `cmp; mov w0, #<hs_id>; ccmp; mov w19, #<alt>; csel w19,w19,w0,eq; mov x0,x20; bl; mov w0,w19; ldp; ldp; ret` | `at-4` (4B), `at+4` (36B) | 1 |
| `branch_to_epilogue` | `b.ne <epilogue>; mov w20, #<hs_id>; b <epilogue>` or `b <x>; mov w0, #<hs_id>; b <epilogue>` | `at-4` (4B), `at+4` (4B) | 15 |
| `ctor_bl_w3` | `mov w3, #<hs_id>; bl <ctor>` (`<ctor>` stores `w3` into `[x19+...]`) | `at+4` (4B), `target` (4B) | 150 |
| `ctor_bl_w3_gap1` | `mov w3, #<hs_id>; <non-w3 setup>; bl <ctor>` (`<ctor>` stores `w3` into `[x19+...]`) | `at+4` (8B), `target` (4B) | 25 |
| `ctor_bl_w5` | `cbz x0, at+8; mov w5, #<hs_id>; bl <container_ctor>` (callee saves `w5` to `[x29+...]`) | `at-4` (4B), `at+4` (4B), `target` (4B) | 4 |

Total anchored getter/constructor sites across all 15 bodies: **337**.

## Per-body breakdown

| Camera | `hs_id` | `no_caution_id` | Branches | Getters / Ctors | Option rows | Ops (`G`+`W`) | Anchor breakdown |
|---|---|---|---|---|---|---|---|
| `ILCE-1/4.00` | `0x426` | `0x487` | 2 | 11 | 18 | 74 (43G+31W) | 4 `epilogue_ret`, 2 `csel_no_id`, 2 `csel_alt_pair`, 1 `csel_alt_cmp`, 1 `csel_alt_w20`, 1 `branch_to_epilogue` |
| `ILCE-1M2/4.00` | `0x439` | `0x49c` | 2 | 11 | 18 | 74 (43G+31W) | 4 `epilogue_ret`, 2 `csel_no_id`, 2 `csel_alt_pair`, 1 `csel_alt_cmp`, 1 `csel_alt_w20`, 1 `branch_to_epilogue` |
| `ILCE-6700/2.00` | `0x3e1` | `0x42b` | 2 | 53 | 13 | 191 (123G+68W) | 4 `epilogue_ret`, 2 `csel_no_id`, 1 `csel_alt_ccmp`, 1 `csel_alt_w20`, 1 `branch_to_epilogue`, 36 `ctor_bl_w3`, 7 `ctor_bl_w3_gap1`, 1 `ctor_bl_w5` |
| `ILCE-7CM2/2.01` | `0x44a` | `0x4b7` | 2 | 12 | 17 | 75 (44G+31W) | 4 `epilogue_ret`, 2 `csel_no_id`, 2 `csel_alt_pair`, 1 `csel_alt_cmp`, 1 `csel_alt_w20`, 1 `csel_alt_branch_epi`, 1 `branch_to_epilogue` |
| `ILCE-7CR/2.01` | `0x44a` | `0x4b7` | 2 | 12 | 17 | 75 (44G+31W) | 4 `epilogue_ret`, 2 `csel_no_id`, 2 `csel_alt_pair`, 1 `csel_alt_cmp`, 1 `csel_alt_w20`, 1 `csel_alt_branch_epi`, 1 `branch_to_epilogue` |
| `ILCE-7M4/6.02` | `0x45c` | `0x4cf` | 2 | 11 | 18 | 74 (43G+31W) | 4 `epilogue_ret`, 2 `csel_no_id`, 2 `csel_alt_pair`, 1 `csel_alt_cmp`, 1 `csel_alt_w20`, 1 `branch_to_epilogue` |
| `ILCE-7RM5/4.00` | `0x45c` | `0x4cf` | 2 | 11 | 18 | 74 (43G+31W) | 4 `epilogue_ret`, 2 `csel_no_id`, 2 `csel_alt_pair`, 1 `csel_alt_cmp`, 1 `csel_alt_w20`, 1 `branch_to_epilogue` |
| `ILCE-7SM3/5.01` | `0x45c` | `0x4cf` | 2 | 11 | 18 | 74 (43G+31W) | 4 `epilogue_ret`, 2 `csel_no_id`, 2 `csel_alt_pair`, 1 `csel_alt_cmp`, 1 `csel_alt_w20`, 1 `branch_to_epilogue` |
| `ILCE-9M3/4.00` | `0x427` | `0x48b` | 2 | 11 | 18 | 74 (43G+31W) | 4 `epilogue_ret`, 2 `csel_no_id`, 2 `csel_alt_pair`, 1 `csel_alt_cmp`, 1 `csel_alt_w20`, 1 `branch_to_epilogue` |
| `ILME-FX2/1.01` | `0x44e` | `0x4bb` | 2 | 11 | 17 | 72 (42G+30W) | 4 `epilogue_ret`, 2 `csel_no_id`, 2 `csel_alt_pair`, 1 `csel_alt_cmp`, 1 `csel_alt_w20`, 1 `branch_to_epilogue` |
| `ILME-FX3/7.02` | `0x3bd` | `0x407` | 2 | 53 | 10 | 185 (120G+65W) | 4 `epilogue_ret`, 2 `csel_no_id`, 1 `csel_alt_eq_w0`, 1 `branch_to_epilogue`, 38 `ctor_bl_w3`, 6 `ctor_bl_w3_gap1`, 1 `ctor_bl_w5` |
| `ILME-FX30/6.01` | `0x3bd` | `0x407` | 2 | 53 | 10 | 185 (120G+65W) | 4 `epilogue_ret`, 2 `csel_no_id`, 1 `csel_alt_eq_w0`, 1 `branch_to_epilogue`, 38 `ctor_bl_w3`, 6 `ctor_bl_w3_gap1`, 1 `ctor_bl_w5` |
| `ILME-FX3A/2.02` | `0x3bd` | `0x407` | 2 | 53 | 10 | 185 (120G+65W) | 4 `epilogue_ret`, 2 `csel_no_id`, 1 `csel_alt_eq_w0`, 1 `branch_to_epilogue`, 38 `ctor_bl_w3`, 6 `ctor_bl_w3_gap1`, 1 `ctor_bl_w5` |
| `ZV-E1/2.02` | `0x42a` | `0x48b` | 1 | 12 | 13 | 65 (39G+26W) | 4 `epilogue_ret`, 2 `csel_no_id`, 3 `csel_alt_pair`, 1 `csel_alt_cmp`, 1 `csel_alt_w20`, 1 `branch_to_epilogue` |
| `ZV-E10M2/1.02` | `0x415` | `0x46d` | 1 | 12 | 13 | 65 (39G+26W) | 4 `epilogue_ret`, 2 `csel_no_id`, 3 `csel_alt_pair`, 1 `csel_alt_cmp`, 1 `csel_alt_w20`, 1 `branch_to_epilogue` |

No existing site was dropped as a false positive; all 337 getter/constructor sites match strict structural anchors (and scanning the entire first load segment of `ILCE-6700/2.00` and `ILME-FX3/7.02` rejected all other occurrences of `0x3e1` / `0x3bd`: 10/10 on A6700 and 32/32 on FX3). On `ZV-E1/2.02`, `0x1d6a004` (`csel_alt_pair` in `0x1d69fd4..0x1d6a018`) was confirmed to match `ZV-E10M2/1.02` `0x1b8c944` (`0x1b8c914..0x1b8c958`) instruction-for-instruction (including the 5 `R_AARCH64_RELATIVE` option-row table slots at matching row offsets) and added.

## Genuinely omitted / N/A (1/16)

- **`ILME-FX6/6.02`:** `appFw.so` contains no XAVC HS / HS 4:2:2 / *"corresponding environment"* playback caution strings.

## Testing status

- **OFFLINE-EMULATED ONLY — not yet tested on physical hardware.**
- Emulated offline with Unicorn ARM64 (`src/emu_hs10bit_caution_off.py`), which executes all 15/15 bodies' stock vs patched `branches`, anchored `getters`/constructors, and verifies `option_rows` in memory:

  ```sh
  python catalogue/features/hs10bit-caution-off/src/emu_hs10bit_caution_off.py \
      --firmware-root /path/to/extracted-firmwares
  ```

  (or set `AL_FIRMWARE_ROOT` instead of `--firmware-root`). Requires `unicorn`.
- Checked offline with `catalogue/tools/catalogue.py check --firmware-root`, stdlib unit tests (`catalogue/tests/test_hs10bit_caution_off.py`), `loader/tests/test_records.py` (interpreter check on `ILCE-7M4/6.02`, `ILCE-6700/2.00`, `ILME-FX3/7.02`, `ZV-E1/2.02`), and `node tools/alext/alext.mjs check`.
- `RECIPE["build"]` is a placeholder; maintainers replace it when merging (`CONTRIBUTING.md` rule 3).

## Attribution

Based on the `suppress_popups` / `hs10bit` caution-suppression method from `Erlla/sony-a7m4-custom-firmware` (https://github.com/Erlla/sony-a7m4-custom-firmware, GPL-3.0, `methods/13-suppress-ntsc-pal-popup/`), hardened and ported across the 15 matching bodies by Maximapple (GPL-3.0-only).
