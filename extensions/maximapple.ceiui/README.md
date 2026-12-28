# Cine EI UI Enhancements (`maximapple.ceiui`)

**Status: OFFLINE-EMULATED ONLY — not yet run on physical hardware.**

Adds Main 1 Base ISO and Exposure Index dashboard tiles plus a Control Wheel Right shortcut cave (`0x17d5000..0x17d50d8`, hooked at `0x1f7c718`) in `appFw.so` for Sony ZV-E1 (firmware 2.02).

## ASLR Safety & Notes
- `tbl1` (`0x5855050`) and `tbl2` (`0x58487b0`) write only the 28-byte non-pointer tail (leaving the relocated pointer prefix untouched).
- `ptr1` (`0x59babf8`) and `ptr2` (`0x59bb970`) use `op: "ptr"` records for ASLR safety.
- **Conflict:** Shares hook `appFw.so+0x1f7c718` with button-hooked `shutterangle3`. Do not install both together.
- **Scope:** Ships `ZV-E1 2.02` only; other BIONZ XR bodies have different Main 1 tile tables and presenter IDs and have not yet been verified.
- **Runtime EI index normalization:** Initial EI index normalization (`0x7e4b1a0`/`0x7e4b1d8`) is performed by the USB kit helper `c50` (`ceiui_zv_v1`), not in this static `alext/1` target.

## Regenerate

```bash
python src/gen_ceiui_alpk.py /path/to/zve1_appFw.so /path/to/ceiui_zv_v1.json catalogue/cameras extensions/maximapple.ceiui
```
