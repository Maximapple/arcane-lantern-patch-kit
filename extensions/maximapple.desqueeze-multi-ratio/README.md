# De-Squeeze Multi-Ratio Selector (`maximapple.desqueeze-multi-ratio`)

> **Status: OFFLINE-EMULATED ONLY — not yet tested on physical hardware.**

Declarative `alext/1` `choice` extension (Core API 4, **RAM-only**) overriding the VDF De-Squeeze **Mode 1 (`1.3x` menu slot)** height/width ratio constants in `cpapp-b.bin` across **14/16** BIONZ XR firmwares:

- **Formulas:** `height/width = 1 / (source_aspect × lens_factor)` where `1.33x` uses `4/3` and `1.3x` uses `13/10`.
- **Mode 2 (`2.0x` crop):** Left untouched at stock `3/8` (horizontal crop to ~4:3 yields `2.67:1` on both `16:9` and `3:2`).
- **DCI 17:9 (`aspect == 5`):** On Family A (5 bodies) paired with `desqueeze-photo-protect`, Mode 1 routes `17:9` through `M1_MAIN`. On Family B/B2/C (9 bodies), the separate stock `17:9` branch stays untouched.
- **FX6 note:** `ILME-FX6 6.02` has no `HDMI_MANUAL` helper function; only `DSQ_CALC` Mode 1 is patched.
- **Conflicts:** Declares `"conflicts": ["maximapple.hdmi32"]` because both extensions override Mode 1 `DSQ_CALC` / `HDMI_MANUAL` ratio constants.
- **Compatibility:** **0 B overlap** with `maximapple.desqueeze-photo-protect` (expanded 14-body version) and `maximapple.desqueeze-af`.
- **Not supported (2/16):** `ILCE-7M4 6.02` (`cpapp-b.bin` `7b9b137d696e5972`) and `ILCE-7RM5 4.00` (`cpapp-b.bin` `3269bf6242633979`) have **0** VDF De-Squeeze receivers compiled into `cpapp-b.bin` (Worker 28B binary proof: `0` `squeeze`/`de_squeeze`/`DeSqueeze`/`DE_SQUEEZE`/`DevCmdSetDeSqueezeE`/`SendVDF_DeSqueeze`/`MSG_ID_INFRABB_VIDEO_DE_SQUEEZE` hits; `VdfInputCmdSet*` counts are `12` and `13` with no `DeSqueezeE`, vs `15` on `ILCE-6700 2.00`).

## Presets (12 choices)

| Choice ID | Lens | Base | Height/Width | LCD (720×480) | Effective Ratio |
|---|---|---|---:|---:|---:|
| `r133-169` | `1.33x` | `16:9` | `27/64` | `720×304` | `2.37:1` |
| `r130-169` | `1.3x` (stock) | `16:9` | `45/104` | `720×312` | `2.31:1` |
| `r150-169` | `1.5x` (default) | `16:9` | `3/8` | `720×272` | `2.67:1` |
| `r160-169` | `1.6x` | `16:9` | `45/128` | `720×252` | `2.84:1` |
| `r180-169` | `1.8x` | `16:9` | `5/16` | `720×224` | `3.20:1` |
| `r200-169` | `2.0x` full | `16:9` | `9/32` | `720×204` | `3.56:1` |
| `r133-32` | `1.33x` | `3:2 OG` | `1/2` | `720×360` | `2.00:1` |
| `r130-32` | `1.3x` | `3:2 OG` | `20/39` | `720×368` | `1.95:1` |
| `r150-32` | `1.5x` | `3:2 OG` | `4/9` | `720×320` | `2.25:1` |
| `r160-32` | `1.6x` | `3:2 OG` | `5/12` | `720×300` | `2.40:1` |
| `r180-32` | `1.8x` | `3:2 OG` | `10/27` | `720×268` | `2.70:1` |
| `r200-32` | `2.0x` full | `3:2 OG` | `1/3` | `720×240` | `3.00:1` |

## Build & Verify

```sh
python3 src/build_and_verify.py --fw-root <unpacked_fw_root>
node tools/alext/alext.mjs check extensions/maximapple.desqueeze-multi-ratio
```

## Not known / Limits

- Status labels reflect actual testing: targets marked `emulated` are **offline-emulated / statically checked only** and have not been run on physical camera hardware.
- Behavior across firmware versions other than the pinned target versions is unknown.

## Credits

Built for the [Arcane Lantern Patch Kit](https://github.com/ArcaneLantern/arcane-lantern-patch-kit) and the [Arcane Lantern](https://github.com/ArcaneLantern) camera research community.
