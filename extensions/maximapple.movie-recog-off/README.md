# AF Recognition Off in Movie Keys (`maximapple.movie-recog-off`)

> **OFFLINE-EMULATED ONLY — not yet tested on physical hardware.**

Enables assigning **Tracking + Subject Recognition Off (Toggle)** and
**Subject Recognition Off (Toggle)** to Movie custom keys on Alpha bodies where
Sony's `appFw.so` custom-key matrix restricts both to Stills
(`[1, 1, 0, 0, 0, 1, 0, 0, 0, 0, 0, 0, 0, 0]`).

Because both leaf descriptors already set `modal = 0x101` (Stills + Movie), permit
Movie mode in their availability checks, and are handled in all shooting-mode
key-event dispatchers in `.text` across all 7 bodies, only the `.rodata`
custom-key capability bytes need updating (`class: "data"`).

## How addresses and bytes were found

For each target firmware's `appFw.so` (`.rodata` segment, file offset equals VA,
strictly above `code_hi` from `platform.json`):

1. Resolved `EVENT_FUNC_CUSTOM_TRACKING_FACE_OFF_TOGGLE_ON` and
   `EVENT_FUNC_CUSTOM_FACE_EYE_PRIO_OFF_TOGGLE_ON` from the event ID table through
   their `(ev_on, ev_on + 1)` leaf descriptors and `(u64 didx, u64 leaf_ptr)` map:
   - `ILME-FX2@1.01`: `col=0/19`, `didx=1348` (`0x40830f0`) & `didx=1357` (`0x408441c`)
   - `ILCE-7CM2@2.01`: `col=9/19`, `didx=1348` (`0x3e70ed8`) & `didx=1357` (`0x3e72204`)
   - `ZV-E1@2.02`: `col=13/19`, `didx=1286` (`0x3ae6830`) & `didx=1295` (`0x3ae771c`)
   - `ILCE-7RM5@4.00`: `col=16/20`, `didx=1384` (`0x3ec6edc`) & `didx=1393` (`0x3ec82e0`)
   - `ILCE-6700@2.00`: `col=3/10`, `didx=1168` (`0x377eae0`) & `didx=1177` (`0x377f2cc`)
   - `ILCE-7M4@6.02`: write sites `0x3f5afe0..5` & `0x3f5c3e4..9` (`targets/ILCE-7M4_6.02.json`)
   - `ILCE-7CR@2.01`: `col=8/19`, `didx=1348` (`0x3e713c8`) & `didx=1357` (`0x3e726f4`)
2. Verified every shooting-mode key-event dispatcher in `.text` switches on both event IDs.
3. Guarded the `appFw.so` ELF header (`0x0..0x10`) and every remaining byte of each
   slot around column offsets `+6`, `+7`, and `+11`, flipping `00` -> `01` to match
   Sony's `[1, 1, 0, 0, 0, 1, 1, 1, 0, 0, 0, 1, 0, 0]` capability mask.
