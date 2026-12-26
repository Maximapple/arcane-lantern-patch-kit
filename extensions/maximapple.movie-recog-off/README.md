# AF Recognition Off in Movie Keys (`maximapple.movie-recog-off`)

> **OFFLINE-EMULATED ONLY — not yet tested on physical hardware.**

Enables assigning **Tracking + Subject Recognition Off (Toggle)** and
**Subject Recognition Off (Toggle)** to Movie custom keys on Alpha bodies where
Sony's `appFw.so` custom-key matrix restricts both to Stills
(`[1, 1, 0, 0, 0, 1, 0, 0, 0, 0, 0, 0, 0, 0]`).

Because both leaf descriptors already set `modal = 0x101` (Stills + Movie), permit
Movie mode in their availability checks, and are handled in all shooting-mode
key-event dispatchers in `.text` across all 11 bodies, only the `.rodata`
custom-key capability bytes need updating (`class: "data"`).

Excluded (genuinely N/A in stock firmware):
- `ILCE-7SM3@5.01` (`OT_UUD`, `col=6/20`): `didx=1384` (`0x3ed6e94`) & `didx=1393` (`0x3ed8298`) are all-zero rows (no AI subject recognition).
- `ILME-FX3@7.02` (`ALCIN_UUD`, `col=6/9`): `didx=1066` (`0x30ad394`) & `didx=1075` (`0x30adad8`) are all-zero rows (no AI subject recognition).
- `ILME-FX3A@2.02` (`ALCIN_UUD`, `col=6/9`): `didx=1066` (`0x30ad3c4`) & `didx=1075` (`0x30adb08`) are all-zero rows (no AI subject recognition).
- `ILME-FX30@6.01` (`LAX`, `col=7/9`): `didx=1066` (`0x30b0374`) & `didx=1075` (`0x30b0ab8`) are all-zero rows (no AI subject recognition).
- `ILME-FX6@6.02`: both event strings are absent from `appFw.so`.

## How addresses and bytes were found

For each target firmware's `appFw.so` (`.rodata` segment, file offset equals VA,
strictly above `code_hi` from `platform.json`):

1. Resolved the model's exact custom-key column via `menu::util::util_instance`
   (`get_product_model()` -> `model_to_col[]`), calibrated 8/8 against the original
   bodies and cross-checked with `feature_manager::update_product_model()` and
   `PRODUCT_MODEL_*` codenames.
2. Resolved `EVENT_FUNC_CUSTOM_TRACKING_FACE_OFF_TOGGLE_ON` and
   `EVENT_FUNC_CUSTOM_FACE_EYE_PRIO_OFF_TOGGLE_ON` from the event ID table through
   their `(ev_on, ev_on + 1)` leaf descriptors and `(u64 didx, u64 leaf_ptr)` map:
   - `ILME-FX2@1.01`: `DOC`, `col=0/19`, `didx=1348` (`0x40830f0`) & `didx=1357` (`0x408441c`)
   - `ILCE-7CM2@2.01`: `PP`, `col=9/19`, `didx=1348` (`0x3e70ed8`) & `didx=1357` (`0x3e72204`)
   - `ZV-E1@2.02`: `SA`, `col=13/19`, `didx=1286` (`0x3ae6830`) & `didx=1295` (`0x3ae771c`)
   - `ILCE-7RM5@4.00`: `GL`, `col=16/20`, `didx=1384` (`0x3ec6edc`) & `didx=1393` (`0x3ec82e0`)
   - `ILCE-6700@2.00`: `DZ`, `col=3/10`, `didx=1168` (`0x377eae0`) & `didx=1177` (`0x377f2cc`)
   - `ILCE-7M4@6.02`: `LS`, `col=19/20`, `didx=1384` (`0x3f5aecc`) & `didx=1393` (`0x3f5c2d0`) (write sites `0x3f5afe0..5` & `0x3f5c3e4..9`)
   - `ILCE-7CR@2.01`: `SP`, `col=8/19`, `didx=1348` (`0x3e713c8`) & `didx=1357` (`0x3e726f4`)
   - `ILCE-1@4.00`: `TK_UUD`, `col=4/17`, `didx=1254` (`0x3727e38`) & `didx=1263` (`0x3728aa8`)
   - `ILCE-1M2@4.00`: `HC`, `col=3/19`, `didx=1316` (`0x3a99770`) & `didx=1325` (`0x3a9a65c`)
   - `ILCE-9M3@4.00`: `OS`, `col=8/17`, `didx=1255` (`0x39e9694`) & `didx=1264` (`0x39ea3f8`)
   - `ZV-E10M2@1.02`: `NE`, `col=3/18`, `didx=1249` (`0x37bf350`) & `didx=1258` (`0x37c005c`)
3. Verified every shooting-mode key-event dispatcher in `.text` switches on both event IDs.
4. Guarded the `appFw.so` ELF header (`0x0..0x10`) and every remaining byte of each
   slot around column offsets `+6`, `+7`, and `+11`, flipping `00` -> `01` to match
   Sony's `[1, 1, 0, 0, 0, 1, 1, 1, 0, 0, 0, 1, 0, 0]` capability mask.

## Not known / Limits

- Status labels reflect actual testing: targets marked `emulated` are **offline-emulated / statically checked only** and have not been run on physical camera hardware.
- Behavior across firmware versions other than the pinned target versions is unknown.

## Credits

Built for the [Arcane Lantern Patch Kit](https://github.com/ArcaneLantern/arcane-lantern-patch-kit) and the [Arcane Lantern](https://github.com/ArcaneLantern) camera research community.
