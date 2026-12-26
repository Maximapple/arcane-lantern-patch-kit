# Bright Monitoring in Movie Keys (`maximapple.bright-monitoring-movie`)

**LIMIT:** Custom Key assignment only. Hardware testing on ZV-E1 confirmed Sony's Movie-mode state machine blocks runtime Bright Monitoring activation. For focus magnification, use Arcane Lantern Patch Kit 0.3.2 `bright-monitoring-focus-mag`.


> **Hardware test finding (2026-12-20, ZV-E1 `2.02`):** Unlocking the `.rodata` custom-key matrix successfully exposes **Bright Monitoring** in **Custom Key (Movie)** so it can be assigned, **but pressing the assigned key in Movie mode triggers Sony's runtime caution ("not available due to Movie mode selected")**.
>
> Exact binary evidence (`ZV-E1 2.02` `appFw.so`): `EVENT_FUNC_CUSTOM_BRIGHT_MONITORING_ON` (`0x21a0036`) dispatches `MODEL_REPROCESS_FUNC_CUSTOM_BRIGHT_MONITORING_ON` (`0x1000164`), which is only accepted in Stills state-machine tables (`0x4a39e34`..`0x4af3534`), and `0x3093148`/`0x3093270` gate `bright_monitoring_state` (`0x28ba09c`) behind `0x28b3c88`. Full Movie-mode activation requires runtime state-machine work beyond `.rodata`. All 14 other bodies remain `OFFLINE-EMULATED ONLY` and likely share the same runtime gate.

Enables assigning **Bright Monitoring** to Movie custom keys on Alpha bodies where
Sony's `appFw.so` custom-key matrix marks Bright Monitoring as Stills-only
(`[1, 1, 0, 0, 0, 1, 0, 0, 0, 0, 0, 0, 0, 0]`).

Because the `Bright Monitoring` leaf descriptor already uses `modal = 0x101`
(Stills + Movie; `0x1000101` on FX3/FX3A/FX30), its availability callback permits
Movie mode, and all shooting-mode key-event dispatchers in `.text` already switch
on `EVENT_FUNC_CUSTOM_BRIGHT_MONITORING_ON` (`0x21a0038` on FX2/A7C2/A7CR/A7R5/A7M4/A7SM3;
`0x21a0036` on A1M2/ZV-E1; `0x21a0032` on ZV-E10M2; `0x21a0030` on A6700/A1/A9M3;
`0x200030` on FX3/FX3A/FX30), only the read-only `.rodata` custom-key capability
bytes need updating (`class: "data"`).

Note: on `ZV-E1@2.02` (`0x21a0036`) and `ZV-E10M2@1.02` (`0x21a0032`), the compiler
strength-reduces the constant via `add w4, w4, #0xc` from `0x21a002a` / `0x21a0026`;
on `ILME-FX3@7.02`, `ILME-FX3A@2.02`, and `ILME-FX30@6.01`, the dispatchers compare
via `sub w2, w2, #0x200, lsl #12; subs w2, w2, #0x30`. Every shooting-mode dispatcher
in all 15 targets handles the event.

(`ILME-FX6@6.02` is excluded because `EVENT_FUNC_CUSTOM_BRIGHT_MONITORING_ON` is
absent from its `appFw.so`.)

## How addresses and bytes were found

For each target firmware's `appFw.so` (`.rodata` segment, file offset equals VA, strictly
above `code_hi` from `platform.json`):

1. Resolved the model's exact custom-key column via `menu::util::util_instance`
   (`get_product_model()` -> `model_to_col[]`), calibrated 8/8 against the original
   bodies and cross-checked with `feature_manager::update_product_model()` and
   `PRODUCT_MODEL_*` codenames.
2. Found `EVENT_FUNC_CUSTOM_BRIGHT_MONITORING_ON` in the event string/ID table and
   matched `(ev_on, ev_on + 1)` in the leaf descriptor table, then resolved its `didx`
   from the `didx -> leaf_ptr` table:
   - `ILME-FX2@1.01`: `DOC`, `col=0/19`, `didx=1299`, slot `0x405f344`, column `0x405f348`
   - `ILCE-7CM2@2.01`: `PP`, `col=9/19`, `didx=1299`, slot `0x3e4eef8`, column `0x3e4ef7a`
   - `ILCE-7RM5@4.00`: `GL`, `col=16/20`, `didx=1335`, slot `0x3ea1908`, column `0x3ea19ec`
   - `ILCE-6700@2.00`: `DZ`, `col=3/10`, `didx=1119`, slot `0x3770b3c`, column `0x3770b6a`
   - `ILCE-7M4@6.02`: `LS`, `col=19/20`, `didx=1335`, slot `0x3f358f8`, column `0x3f35a06` (write sites `0x3f35a0c`, `0x3f35a0d`, `0x3f35a11`)
   - `ILCE-7SM3@5.01`: `OT_UUD`, `col=6/20`, `didx=1335`, slot `0x3eb18c0`, column `0x3eb1918` (write sites `0x3eb191e`, `0x3eb191f`, `0x3eb1923`)
   - `ILCE-7CR@2.01`: `SP`, `col=8/19`, `didx=1299`, slot `0x3e4f3e8`, column `0x3e4f45c` (write sites `0x3e4f462`, `0x3e4f463`, `0x3e4f467`)
   - `ILCE-1@4.00`: `TK_UUD`, `col=4/17`, `didx=1205`, slot `0x370ecf8`, column `0x370ed34` (write sites `0x370ed3a`, `0x370ed3b`, `0x370ed3f`)
   - `ILCE-1M2@4.00`: `HC`, `col=3/19`, `didx=1267`, slot `0x3a7c520`, column `0x3a7c54e` (write sites `0x3a7c554`, `0x3a7c555`, `0x3a7c559`)
   - `ILCE-9M3@4.00`: `OS`, `col=8/17`, `didx=1206`, slot `0x39cf42c`, column `0x39cf4a0` (write sites `0x39cf4a6`, `0x39cf4a7`, `0x39cf4ab`)
   - `ZV-E1@2.02`: `SA`, `col=13/19`, `didx=1237`, slot `0x3ac94d0`, column `0x3ac958a` (write sites `0x3ac9590`, `0x3ac9591`, `0x3ac9595`)
   - `ZV-E10M2@1.02`: `NE`, `col=3/18`, `didx=1200`, slot `0x37a4d60`, column `0x37a4d8e` (write sites `0x37a4d94`, `0x37a4d95`, `0x37a4d99`)
   - `ILME-FX3@7.02`: `ALCIN_UUD`, `col=6/9`, `didx=1016`, slot `0x309fcb4`, column `0x309fd0c` (write sites `0x309fd12`, `0x309fd13`, `0x309fd17`)
   - `ILME-FX3A@2.02`: `ALCIN_UUD`, `col=6/9`, `didx=1016`, slot `0x309fce4`, column `0x309fd3c` (write sites `0x309fd42`, `0x309fd43`, `0x309fd47`)
   - `ILME-FX30@6.01`: `LAX`, `col=7/9`, `didx=1016`, slot `0x30a2c94`, column `0x30a2cfa` (write sites `0x30a2d00`, `0x30a2d01`, `0x30a2d05`)
3. Guarded the `appFw.so` ELF header (`0x0..0x10`) and every remaining byte of the
   `Bright Monitoring` custom-key slot around offsets `+6`, `+7`, and `+11`.
4. Flips offsets `+6`, `+7` (when `keys=all-movie`), and `+11` from `00` to `01`,
   matching Sony's `[1, 1, 0, 0, 0, 1, 1, 1, 0, 0, 0, 1, 0, 0]` capability mask.

## Credits

Built for the [Arcane Lantern Patch Kit](https://github.com/ArcaneLantern/arcane-lantern-patch-kit) and the [Arcane Lantern](https://github.com/ArcaneLantern) camera research community.
