# Cine EI live-view Base ISO readout

Copyright (C) 2026 Maximapple. GPL-3.0-only, see [LICENSE](../../../LICENSE) and [NOTICE](../../../NOTICE).
Catalogue format and tooling by Arcane Lantern — https://github.com/ArcaneLantern.

**Status: OFFLINE-EMULATED ONLY — not yet run on a real camera.**

Keeps the live shooting screen Base ISO readout visible when Log Shooting is set to Cine EI or Cine EI Quick on BIONZ XR
bodies that omit the dedicated Big 6 / Base ISO replacement widgets.

**How to use it:** Switch to movie mode with Log Shooting set to Cine EI or Cine EI Quick. The bottom shooting-screen ISO slot keeps showing the live Base ISO readout (for example 800 or 12800) instead of going blank. This does not add the Big 6 EI / E overlay widget. Offline-emulated only; not yet run on a real camera.

## Scope and limitations

- **Does restore:** the live `view_mp_iso_sensitivity` readout (Base ISO value such as `800` or `12800`) on the shooting
  screen under Cine EI and Cine EI Quick, and clears the `hide_flag_50` byte forwarded by
  `view_mp_iso_sensitivity::send_to_mp_distributor`.
- **Does NOT restore:** the missing Big 6 `EI / E` string overlay widget (`scr7286_0001_presenter::update_big6_item_iso_ei`,
  `No121_BaseISOButton`, `No122_BaseISO`, `No1322_BackgroundOfCineEIForMovieModeIcon`). Those widgets are omitted from
  these bodies' `appFw.so` binaries.
- **No effect outside Cine EI movie mode:** Off, Flexible ISO, non-movie Cine EI, and unrelated visibility guards
  (`widget_enabled == 0`, `hide_2 != 0`) behave identically to stock.
- **No camera run yet:** no `runs/*.json` records are included because this feature has not been run on physical
  hardware or through the repository's full-body loader emulation.
- **Placeholder build id:** `RECIPE["build"]` in [`recipe.py`](recipe.py) is a placeholder (`0000...0000`) per
  [CONTRIBUTING.md](../../../CONTRIBUTING.md); maintainers assign the real id on merge.

## What it changes

One 4-byte instruction in `translator_mp_iso_sensitivity::translate` (`appFw.so`), volatile RAM only (no flash writes,
no code cave, no BSS):

```asm
ldr   w0, [x3, #log_shooting_off]   ; 0=OFF, 1=FLEX, 2=CINE_EI_QUICK, 3=CINE_EI
...
sub   w0, w0, #2
...
cmp   w0, #1
...
mov   w1, #0
b.hi  +0x10                         ; Off / Flex ISO => w1 = 0
ldr   w0, [x3, #log_movie_off]
cmp   w0, #1
cset  w1, eq                        ; PATCH: mov w1, #0 (e1179f1a -> 01008052)
...
strb  w1, [x20, #0x50]              ; param_t.hide_flag_50
```

`cset w1, eq` writes `w1` only and leaves condition flags unchanged, so replacing it with `mov w1, #0` has no side
effects on any other register, flag, or branch.

[`recipe.py`](recipe.py) guards:
1. the 16-byte ELF header at `0x0`;
2. the 56 bytes immediately before the patch site (`site - 0x38 .. site`);
3. the 16 bytes immediately after the patch site (`site + 4 .. site + 0x14`), including `strb w1, [x20, #0x50]`.

## All 16 BIONZ XR bodies scanned

Every unpacked BIONZ XR `appFw.so` in the catalogue was scanned for the `translator_mp_iso_sensitivity::translate`
hide-flag sequence and for the four replacement-widget markers (`update_big6_item_iso_ei`, `No121_BaseISOButton`,
`No122_BaseISO`, `No1322_BackgroundOfCineEIForMovieModeIcon`), plus `No1285_BackgroundOfISOForMovieModeIcon` and
`No*_CineEIBaseISO`:

### Included (6 bodies — lack all four replacement widgets)

| Body | Firmware | `cset w1, eq` VA | `model_t` offsets | `big6_ei` | `No1322` | `No121/122` | `No1285` | `CineEIBaseISO` |
|---|---|---|---|---|---|---|---|---|
| `ZV-E1` | `2.02` | `0x02496990` | `0x388`, `0x3d0` | no | no | no | yes | 10 names |
| `ZV-E10M2` | `1.02` | `0x0229888c` | `0x388`, `0x3d0` | no | no | no | yes | 10 names |
| `ILCE-6700` | `2.00` | `0x02ca3dec` | `0x218`, `0x234` | no | no | no | yes | 10 names |
| `ILCE-1` | `4.00` | `0x0207fb74` | `0x388`, `0x3d0` | no | no | no | yes | 10 names |
| `ILCE-1M2` | `4.00` | `0x022666dc` | `0x388`, `0x3d0` | no | no | no | yes | 10 names |
| `ILCE-9M3` | `4.00` | `0x02488630` | `0x388`, `0x3d0` | no | no | no | yes | 10 names |

### Excluded (10 bodies — ship replacement widgets or use a different UI stack)

| Body | Firmware | `cset w1, eq` VA | `model_t` offsets | `big6_ei` | `No1322` | `No121/122` | `No1285` | Reason omitted |
|---|---|---|---|---|---|---|---|---|
| `ILCE-7M4` | `6.02` | `0x0244d608` | `0x388`, `0x3d0` | yes | yes | yes | yes | Ships Big 6 / Base ISO widgets |
| `ILCE-7CM2` | `2.01` | `0x023e75d8` | `0x388`, `0x3d0` | yes | yes | yes | yes | Ships Big 6 / Base ISO widgets |
| `ILCE-7CR` | `2.01` | `0x023e779c` | `0x388`, `0x3d0` | yes | yes | yes | yes | Ships Big 6 / Base ISO widgets |
| `ILCE-7RM5` | `4.00` | `0x0240e154` | `0x388`, `0x3d0` | yes | yes | yes | yes | Ships Big 6 / Base ISO widgets |
| `ILCE-7SM3` | `5.01` | `0x0240c030` | `0x388`, `0x3d0` | yes | yes | yes | yes | Ships Big 6 / Base ISO widgets |
| `ILME-FX2` | `1.01` | `0x0274e93c` | `0x388`, `0x3d0` | yes | yes | yes | yes | Native Cinema Line Cine EI HUD |
| `ILME-FX3` | `7.02` | `0x026fea38` | `0x20c`, `0x228` | yes | no | yes | no | Native Cinema Line Cine EI HUD |
| `ILME-FX30` | `6.01` | `0x026fe6c4` | `0x20c`, `0x228` | yes | no | yes | no | Native Cinema Line Cine EI HUD |
| `ILME-FX3A` | `2.02` | `0x026fea38` | `0x20c`, `0x228` | yes | no | yes | no | Native Cinema Line Cine EI HUD |
| `ILME-FX6` | `6.02` | — | — | no | no | no | no | Different UI stack (no `translator_mp_iso_sensitivity`) |

## Offline verification harness

`catalogue.py check` and `catalogue/tests/` use the Python standard library only.

An optional Unicorn ARM64 harness lives at [`src/emu_cineei_iso_hud.py`](src/emu_cineei_iso_hud.py) (requires the
`unicorn` Python package). It executes the real `appFw.so` machine code for
`translator_mp_iso_sensitivity::translate`, `view_mp_iso_sensitivity::update_visibility`, and
`view_mp_iso_sensitivity::send_to_mp_distributor` on every covered body, comparing stock vs patched across 9 test
cases per body (OFF, Flexible ISO, Cine EI Quick, Cine EI, non-movie Cine EI, AUTO with `cur_iso`, AUTO with zero
`cur_iso`, disabled widget guard, and `hide_2` guard):

    python catalogue/features/cineei-iso-hud/src/emu_cineei_iso_hud.py --firmware-root <extracted updates dir>

Or set `AL_FIRMWARE_ROOT` instead of passing `--firmware-root`.

    python catalogue/features/cineei-iso-hud/recipe.py build ZV-E1/2.02 --firmware <extracted update> --inputs inputs.json
