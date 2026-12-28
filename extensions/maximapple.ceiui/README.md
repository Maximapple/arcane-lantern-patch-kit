# Cine EI UI Enhancements (`maximapple.ceiui`)

**Status: OFFLINE-EMULATED ONLY — not yet run on physical hardware.**

Adds Main 1 Base ISO and Exposure Index dashboard tiles plus a Control Wheel Right shortcut cave (`0x17d5000..0x17d50d8`, hooked at `0x1f7c718`) in `appFw.so` for Sony ZV-E1 (firmware 2.02).

## ASLR Safety & Notes
- `tbl1` (`0x5855050`) and `tbl2` (`0x58487b0`) write only the 28-byte non-pointer tail (leaving the relocated pointer prefix untouched).
- `ptr1` (`0x59babf8`) and `ptr2` (`0x59bb970`) use `op: "ptr"` records for ASLR safety.
- **Conflict:** Shares hook `appFw.so+0x1f7c718` with button-hooked `shutterangle3`. Do not install both together.
- **Scope:** Ships `ZV-E1 2.02` only; other BIONZ XR bodies have different Main 1 tile tables and presenter IDs and have not yet been verified.
- **Runtime EI index normalization:** Initial EI index normalization (`0x7e4b1a0`/`0x7e4b1d8`) is performed by the USB kit helper `c50` (`ceiui_zv_v1`), not in this static `alext/1` target.

## Loader-Slot Feasibility Proof (`ZV-E1 2.02`)

The `.rela.dyn` cave (`0x17d5000..0x17d50d8`, 216 B) is kept untouched because no indirect pointer-table or vtable hook exists for the Wheel Right call path:

- Callee `0x1910cd8`: 0 `.dynsym` entries, 0 `.rela.dyn` references, 1 direct `BL` caller (`0x1f7c718`).
- Enclosing function `0x1f7c61c`: 0 `.rela.dyn` references, 4 direct `BL/B` callers (`0x1916c5c`, `0x1f7ca98`, `0x1f7cb18`, `0x1f7cb7c`).
- Because the `.code` slot is `mmap`'d inside `im.elf` outside ±128 MiB of `appFw.so`, a direct `BL` at `0x1f7c718` cannot reach it.

## Multi-Body Compatibility Scan (15 Other Bodies)

| Group | Bodies | Findings |
|---|---|---|
| Partial near-twin | `ZV-E10M2 1.02` | Matches Wheel Right hook (`0x1d95bb0 -> 0x1751c14`, first 24 prologue instructions structurally identical with body-specific branch targets), Main 1 tile rect (`0x52cd6a0`/`0x52d9340`, `0x0200651c+0x02066025`), `slot1` (`0x4f04c74`), `slot2` (`0x4f500d4`), and `CineEI` string count (`168`). Excluded because `ptr1`/`ptr2` (`0x3baf068`/`0x3bb6260` -> `0x3bb06d0`) have 0 matches for the 31B/40B prefix or pointer-diff table, and the 6 cave BSS globals sit in anonymous getter/setter vtables with 20–30 identical candidates. |
| Wheel Right hook only | `ILCE-1 4.00` (`0x1b64ba8`), `ILCE-1M2 4.00` (`0x1d22260`), `ILCE-7CM2 2.01` (`0x1e79e60`), `ILCE-7CR 2.01` (`0x1e79f40`), `ILCE-9M3 4.00` (`0x1f619b8`), `ILME-FX2 1.01` (`0x21b04c0`) | Match Wheel Right call + identical callee prologue (`fd7bbaa9fd030091f55b02a9b6630191`), but differ in Main 1 tile geometry/presenter IDs (`0x0200653b+0x02066025` appears only on `ILCE-9M3` with different rect bytes). |
| No Wheel Right match | `ILCE-6700 2.00`, `ILCE-7M4 6.02`, `ILCE-7RM5 4.00`, `ILCE-7SM3 5.01`, `ILME-FX3 7.02`, `ILME-FX30 6.01`, `ILME-FX3A 2.02`, `ILME-FX6 6.02` | Do not match the Wheel Right call pattern (`ILME-FX3`/`FX30`/`FX3A` have `CineEI` string count `30` and `0` `0x02010009` data entries). |

## Regenerate

```bash
python src/gen_ceiui_alpk.py /path/to/zve1_appFw.so /path/to/ceiui_zv_v1.json catalogue/cameras extensions/maximapple.ceiui
```
