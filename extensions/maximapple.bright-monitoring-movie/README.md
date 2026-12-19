# Bright Monitoring in Movie Keys (`maximapple.bright-monitoring-movie`)

> **OFFLINE-EMULATED ONLY — not yet tested on physical hardware.**

Enables assigning **Bright Monitoring** to Movie custom keys on Alpha bodies where
Sony's `appFw.so` custom-key matrix marks Bright Monitoring as Stills-only
(`[1, 1, 0, 0, 0, 1, 0, 0, 0, 0, 0, 0, 0, 0]`).

Because the `Bright Monitoring` leaf descriptor already uses `modal = 0x101`
(Stills + Movie), its availability callback permits Movie mode, and all 10
key-event dispatchers in `.text` already switch on `EVENT_FUNC_CUSTOM_BRIGHT_MONITORING_ON`
(`0x21a0038` on FX2/A7C2/A7R5; `0x21a0030` on A6700), only the read-only `.rodata`
custom-key capability bytes need updating (`class: "data"`).

(`ZV-E1@2.02` is excluded because its Movie key-event dispatchers omit `0x21a0036`;
`ILME-FX30@6.01` uses a different menu/custom-key layout.)

## How addresses and bytes were found

For each target firmware's `appFw.so` (`.rodata` segment, file offset equals VA, strictly
above `code_hi` from `platform.json`):

1. Found `EVENT_FUNC_CUSTOM_BRIGHT_MONITORING_ON` in the event string/ID table and
   matched `(ev_on, ev_on + 1)` in the leaf descriptor table, then resolved its `didx`
   from the `(u64 didx, u64 leaf_ptr)` map:
   - `ILME-FX2@1.01`: `col=0/19`, `didx=1299`, slot `0x405f344`, column `0x405f348`
   - `ILCE-7CM2@2.01`: `col=9/19`, `didx=1299`, slot `0x3e4eef8`, column `0x3e4ef7a`
   - `ILCE-7RM5@4.00`: `col=16/20`, `didx=1335`, slot `0x3ea1908`, column `0x3ea19ec`
   - `ILCE-6700@2.00`: `col=3/10`, `didx=1119`, slot `0x3770b3c`, column `0x3770b6a`
   - `ILCE-7M4@6.02`: write sites `0x3f35a0c`, `0x3f35a0d`, `0x3f35a11` (`targets/ILCE-7M4_6.02.json`)
   - `ILCE-7SM3@5.01`: write sites `0x3eb191e`, `0x3eb191f`, `0x3eb1923` (`targets/ILCE-7SM3_5.01.json`)
   - `ILCE-7CR@2.01`: `col=8/19`, `didx=1299`, slot `0x3e4f3e8`, column `0x3e4f45c` (write sites `0x3e4f462`, `0x3e4f463`, `0x3e4f467`)
2. Guarded the `appFw.so` ELF header (`0x0..0x10`) and every remaining byte of the
   `Bright Monitoring` custom-key slot around offsets `+6`, `+7`, and `+11`.
3. Flips offsets `+6`, `+7` (when `keys=all-movie`), and `+11` from `00` to `01`,
   matching Sony's `[1, 1, 0, 0, 0, 1, 1, 1, 0, 0, 0, 1, 0, 0]` capability mask.
