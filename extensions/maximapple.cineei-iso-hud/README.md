# Cine EI Live-View Base ISO Readout (`maximapple.cineei-iso-hud`)

Copyright (C) 2026 Maximapple — GPL-3.0-only. See [LICENSE](LICENSE) and [NOTICE](../../NOTICE).
Extension format and tooling by Arcane Lantern — https://github.com/ArcaneLantern.

> **Status: `emulated` across all 11 packaged `alext` targets.** All 11 pass 9/9 Unicorn ARM64 cases (`99/99` total). On **PAL ZV-E1 `2.02`**, the same 4-byte `0x2496990` patch has been verified on physical hardware (standalone RAM apply/read-back/put-back on 2026-12-21 with `im.elf=530` unchanged, 0 crashes, and clean final stock dump; companion ZV-E1 Cine EI tooling step `cineei_hud` `h40-h42` restores the live shooting-screen Base ISO readout such as `12800`, without the omitted FX3/FX30 Big-6 overlay). This packaged `alext` target remains `"status": "emulated"` pending an on-camera `alext` run; the other 10 bodies are **OFFLINE-EMULATED ONLY**.

Keeps the live shooting screen Base ISO readout visible when Log Shooting is set to **Cine EI** or **Cine EI Quick** on BIONZ XR bodies that omit the dedicated Big 6 / Base ISO replacement widgets.

## Scope and limitations

- **Does restore:** the live `view_mp_iso_sensitivity` readout (Base ISO value such as `800` or `12800`) on the shooting screen under Cine EI and Cine EI Quick, and clears the `hide_flag_50` byte forwarded by `view_mp_iso_sensitivity::send_to_mp_distributor`.
- **Does NOT restore:** the missing Big 6 `EI / E` string overlay widget (`scr7286_0001_presenter::update_big6_item_iso_ei`, `No121_BaseISOButton`, `No122_BaseISO`, `No1322_BackgroundOfCineEIForMovieModeIcon`). Those widgets are omitted from these bodies' `appFw.so` binaries.
- **No effect outside Cine EI movie mode:** Off, Flexible ISO, non-movie Cine EI, and unrelated visibility guards (`widget_enabled == 0`, `hide_2 != 0`) behave identically to stock.
- **RAM-only, zero flash writes:** 4 bytes in `appFw.so`, no code cave, no `.bss`, no `Backup.bin` writes.

## What it changes

One 4-byte instruction in `translator_mp_iso_sensitivity::translate` (`appFw.so`):

```asm
ldr   w0, [x3, #log_shooting_off]   ; 0=OFF, 1=FLEX, 2=CINE_EI_QUICK, 3=CINE_EI
...
sub   w0, w0, #2
cmp   w0, #1
mov   w1, #0
b.hi  +0x10                         ; Off / Flex ISO => w1 = 0
ldr   w0, [x3, #log_movie_off]
cmp   w0, #1
cset  w1, eq                        ; PATCH: mov w1, #0 (e1179f1a -> 01008052)
...
strb  w1, [x20, #0x50]              ; param_t.hide_flag_50
```

Each target guards:
1. the 16-byte ELF header at `0x0`;
2. the 56 bytes immediately before the patch site (`site - 0x38 .. site`);
3. the 16 bytes immediately after the patch site (`site + 4 .. site + 0x14`), including `strb w1, [x20, #0x50]`.

## All 16 BIONZ XR bodies scanned

### Included (11 bodies — all non-FX BIONZ XR bodies with `translator_mp_iso_sensitivity::translate`)

The first 6 bodies omit the Big 6 EI / E replacement widgets entirely; the 5 newly ported bodies (`ILCE-7M4`, `ILCE-7CM2`, `ILCE-7CR`, `ILCE-7RM5`, `ILCE-7SM3`) ship those widgets and additionally use `mov w1, #2` as the visible state in `view_mp_iso_sensitivity::update_visibility` (`send_to_mp_distributor` uses frame slot `[x29, #0x3a]` on `ILCE-7M4`, `ILCE-7SM3`, `ILCE-7RM5`). All 11 pass 9/9 Unicorn ARM64 cases (`99/99` total).

| Body | Firmware | `cset w1, eq` VA | `model_t` offsets | `big6_ei` | `No1322` | `No121/122` | `No1285` | `vis_shown` | Notes |
|---|---|---|---|---|---|---|---|---|---|
| `ZV-E1` | `2.02` | `0x02496990` | `0x388`, `0x3d0` | no | no | no | yes | `0` | Omits Big 6 widgets (0x2496990 verified on PAL ZV-E1 2.02 via standalone RAM / `h40-h42`; packaged `alext` status: `emulated`) |
| `ZV-E10M2` | `1.02` | `0x0229888c` | `0x388`, `0x3d0` | no | no | no | yes | `0` | Omits Big 6 widgets |
| `ILCE-6700` | `2.00` | `0x02ca3dec` | `0x218`, `0x234` | no | no | no | yes | `0` | Omits Big 6 widgets |
| `ILCE-1` | `4.00` | `0x0207fb74` | `0x388`, `0x3d0` | no | no | no | yes | `0` | Omits Big 6 widgets |
| `ILCE-1M2` | `4.00` | `0x022666dc` | `0x388`, `0x3d0` | no | no | no | yes | `0` | Omits Big 6 widgets |
| `ILCE-9M3` | `4.00` | `0x02488630` | `0x388`, `0x3d0` | no | no | no | yes | `0` | Omits Big 6 widgets |
| `ILCE-7M4` | `6.02` | `0x0244d608` | `0x388`, `0x3d0` | yes | yes | yes | yes | `2` | Optional; also ships Big 6 widgets (offline-emulated only) |
| `ILCE-7CM2` | `2.01` | `0x023e75d8` | `0x388`, `0x3d0` | yes | yes | yes | yes | `2` | Optional; also ships Big 6 widgets (offline-emulated only) |
| `ILCE-7CR` | `2.01` | `0x023e779c` | `0x388`, `0x3d0` | yes | yes | yes | yes | `2` | Optional; also ships Big 6 widgets (offline-emulated only) |
| `ILCE-7RM5` | `4.00` | `0x0240e154` | `0x388`, `0x3d0` | yes | yes | yes | yes | `2` | Optional; also ships Big 6 widgets (offline-emulated only) |
| `ILCE-7SM3` | `5.01` | `0x0240c030` | `0x388`, `0x3d0` | yes | yes | yes | yes | `2` | Optional; also ships Big 6 widgets (offline-emulated only) |

### Excluded (5 Cinema Line bodies — native Cine EI HUD or different UI stack)

| Body | Firmware | `cset w1, eq` VA | `model_t` offsets | `big6_ei` | `No1322` | `No121/122` | `No1285` | Reason omitted |
|---|---|---|---|---|---|---|---|---|
| `ILME-FX2` | `1.01` | `0x0274e93c` | `0x388`, `0x3d0` | yes | yes | yes | yes | Native Cinema Line Cine EI HUD |
| `ILME-FX3` | `7.02` | `0x026fea38` | `0x20c`, `0x228` | yes | no | yes | no | Native Cinema Line Cine EI HUD |
| `ILME-FX30` | `6.01` | `0x026fe6c4` | `0x20c`, `0x228` | yes | no | yes | no | Native Cinema Line Cine EI HUD |
| `ILME-FX3A` | `2.02` | `0x026fea38` | `0x20c`, `0x228` | yes | no | yes | no | Native Cinema Line Cine EI HUD |
| `ILME-FX6` | `6.02` | — | — | no | no | no | no | Different UI stack (no `translator_mp_iso_sensitivity`) |

## Verify

```sh
python3 extensions/maximapple.cineei-iso-hud/src/emu_cineei_iso_hud.py --firmware-root <extracted updates dir>
node tools/alext/alext.mjs check extensions/maximapple.cineei-iso-hud
node tools/alext/alext.mjs build extensions/maximapple.cineei-iso-hud --route ram --target ZV-E1@2.02 --target ZV-E10M2@1.02 --target ILCE-6700@2.00 --target ILCE-1@4.00 --target ILCE-1M2@4.00 --target ILCE-9M3@4.00
```
