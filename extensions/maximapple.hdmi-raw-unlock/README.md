# HDMI RAW Unlock (`maximapple.hdmi-raw-unlock`)

> **Status: `OFFLINE-EMULATED ONLY — not tested on physical hardware`**
>
> All 7 targets were verified offline against unpacked `appFw.so` and
> `cpapp-b.bin` binaries using AArch64 and ARM32 Thumb-2 Unicorn emulation.
> None have been run on physical cameras yet.

Installs a volatile RAM-only async `Backup_write` clamp in `appFw.so`
`PT_LOAD[0]` that drops writes to the three HDMI RAW settings BKIDs
(`0x02cf0494` `RAW_OUTPUT`, `0x02cf0495` `RAW_OUTPUT_FRAME_RATE`, `0x02cf0496`
`COLOR_GAMUT_FOR_RAW_OUT`), returning `w0 = 0` without persisting anything to
`Backup.bin`, while forwarding all other BKIDs to `Backup_write@PLT` with full
register and stack preservation.

On `ZV-E1@2.02`, this extension also flips the 14 verified `col[13]` (`YT`)
`u16` menu visibility flags in `.data.rel.ro` (`0x0000 -> 0x0001`) for
`RAW Output`, `RAW Output Setting`, and `Color Gamut for RAW Output` (leaving
optional DCI `24.00p` at `0x556208e` untouched at `0x0000`). On the other 6
bodies, only the async `Backup_write` clamp is applied because their exact
`model_id -> menu_column` mapping still requires a live read-only check.

No `cpapp-b.bin` patches are applied on any body. The CP PSF selector bit-5
flag is kept **CLEAR** so firmware falls back safely to
`/usr/sabin/dcv_psf_table_movie_4k.bin`.

## Supported targets (7 bodies — `emulated`)

| Target | `version_txt` | RX Cave (32 B) | Async Hook | `Backup_write@PLT` | `BKID 0x494..496 -> PRM` | UI Descriptor Patch | CP PSF Bit-5 Byte (kept CLEAR) |
|---|---|---|---|---|---|---|---|
| `ZV-E1@2.02` | `32000_08.2025101101` | `0x4afa8c0` | `0x347926c` | `0x17deab0` | `0x7e3 / 0x7e4 / 0x7e5` | 14× `u16` `col[13]` (`hdmiraw_ui_zv_v1`) | `0x017d680d` (`sel 0x009041d0`) |
| `ILCE-7CM2@2.01` | `32014_05.2025101101` | `0x51a6d00` | `0x35aa850` | `0x165eb40` | `0x808 / 0x809 / 0x80a` | Pending live `model_id` (`opt+0x20`) | `0x01893435` (`sel 0x00922250`) |
| `ILCE-7CR@2.01` | `32013_05.2025101101` | `0x51a7250` | `0x35aad38` | `0x165ec20` | `0x808 / 0x809 / 0x80a` | Pending live `model_id` (`opt+0x20`) | `0x018921e5` (`sel 0x00922410`) |
| `ILME-FX2@1.01` | `45002_02.2025101101` | `0x4f5a430` | `0x3949a98` | `0x19915c0` | `0x811 / 0x812 / 0x813` | Pending live `model_id` (`opt+0x20`) | `0x0172fad5` (`sel 0x0099590e`) |
| `ZV-E10M2@1.02` | `33002_03.2025101101` | `0x46374c8` | `0x31b49b8` | `0x16109b0` | `0x7c8 / 0x7c9 / 0x7ca` | Pending live `model_id` (18-col, `opt+0x1c`) | `0x01439571` (`sel 0x008a8e14`) |
| `ILCE-6700@2.00` | `32001_06.2025052401` | `0x4488ef0` | `0x356ee90` | `0x176b6d0` | `0x6a6 / 0x6a7 / 0x6a8` | Pending live `model_id` (compact `0x2944`, 10-col, `item+0x2c`, `opt+0x1c`, stride `0xa0`) | `0x017df3b1` (`sel 0x00906e4c`) |
| `ILCE-9M3@4.00` | `32005_07.2025101101` | `0x4978d80` | `0x33a0a10` | `0x17bc7f0` | `BKID 0x494..496` (clamp only) | Pending live `model_id` check | `0x01937c01` (`sel 0x009a50c6`) |

### `ILCE-7CR@2.01` note on `dcv_psf_table_movie_hdmiraw.bin`

Among these 7 bodies, **`ILCE-7CR@2.01` is the only one that ships
`/usr/sabin/dcv_psf_table_movie_hdmiraw.bin`** on flash:

- Size: **`33,408` bytes** (`hdr[0x30] == 0x8280`), matching stock
  `dcv_psf_table_movie_4k.bin` geometry header `[0x30..0x8f]`.
- SHA-256: `71f9edbf49bc2383c79277c33786d1dbcf068a45c21abf86186deef28cd36d12`.
- Policy: CP PSF bit 5 (`0x018921e5`) is **still kept CLEAR** by default
  pending a live Movie-mode read-only check confirming whether stock firmware
  sets it.

## Important caveat: sync `Backup_write` wrapper is UNCLAMPED

Only the **async** `Backup_write` worker call site is hooked. Each body also
has a **synchronous** `Backup_write` wrapper that remains **UNCLAMPED** (no
`mov`/`movk` loads of `0x02cf0493..0x02cf0496` were found within 12
instructions of its direct callers, but indirect/dynamic callers cannot be
ruled out statically):

| Target | Sync Wrapper (`entry -> b PLT`) | Direct Callers | Status |
|---|---|---|---|
| `ZV-E1@2.02` | `0x34792ac -> 0x34792b8` | 5 | UNCLAMPED |
| `ILCE-7CM2@2.01` | `0x35aa890 -> 0x35aa89c` | 5 | UNCLAMPED |
| `ILCE-7CR@2.01` | `0x35aad78 -> 0x35aad84` | 5 | UNCLAMPED |
| `ILME-FX2@1.01` | `0x3949ad8 -> 0x3949ae4` | 5 | UNCLAMPED |
| `ZV-E10M2@1.02` | `0x31b49f8 -> 0x31b4a04` | 4 | UNCLAMPED |
| `ILCE-6700@2.00` | `0x356eed0 -> 0x356eedc` | 3 | UNCLAMPED |
| `ILCE-9M3@4.00` | `0x33a0a50 -> 0x33a0a5c` | dynamic | UNCLAMPED |

## Declared conflicts (symmetric)

- **`maximapple.aspect-markers`**: On `ILCE-7CM2@2.01` (`0x35aa84c`),
  `ILCE-7CR@2.01` (`0x35aad34`), and `ILCE-9M3@4.00` (`0x33a0a10`), `aspect_bkclamp_*` patches or guards the async `Backup_write` hook site,
  which conflicts directly with this extension's clamp trampoline.
- **`maximapple.dual-base-iso-toggle`**: Both extensions hook the async
  `Backup_write` call site on `ZV-E1@2.02` (`0x347926c`) and `ILME-FX2@1.01`
  (`0x3949a98`). Co-installation requires chaining the clamp trampoline tail
  branch rather than overwriting the hook directly.
- **`maximapple.waveform-v2`**: On `ZV-E1@2.02`, `hdmiraw_clamp_zv_v1` was relocated to
  `0x4afa8c0..0x4afa8e0` (guard `0x4afa8e0..0x4afa8f0`), strictly disjoint from
  `wfm2_zve1_ap`'s 4×16 B relay cave (`0x4afa880..0x4afa8c0`). The extra unused
  48 B margin guard (`0x4afa8c0..0x4afa8f0`) was dropped from `wfm2_zve1_ap_guard_v1`;
  the symmetric extension-level conflict remains conservative because both share
  the 123 B `PT_LOAD[0]` exec tail (`0x4afa87d..0x4afa8f8`).

## Blocked / excluded bodies

- **`ILCE-7M4@6.02`**: **Hardware / firmware-blocked.** `cpapp-b.bin` lacks
  `VdfDisplayCmdSetRawOut`, `SendVDF_SetRawOut`, and
  `dcv_psf_table_movie_hdmiraw.bin`; the CP PSF selector (`0x00831b10`) has no
  HDMI RAW branch; and `appFw.so` has zero code references to `0x02cf0494` or
  `0x02cf0496` (static table entries only).
- **`ILME-FX6@6.02`**: **Hardware / firmware-blocked.** No CP
  `VdfDisplayCmdSetRawOut` / `SendVDF_SetRawOut` / PSF HDMI RAW branch.

## Offline verification

Run the AArch64 + ARM32 Thumb-2 Unicorn harness against unpacked firmwares:

```sh
python extensions/maximapple.hdmi-raw-unlock/src/emu_hdmi_raw.py --firmware-root <dir>
```

Or set `AL_FIRMWARE_ROOT=<dir>`. For each target, the harness validates every
guard and `old` byte, executes the patched clamp trampoline for blocked and
pass-through BKIDs (plus the real async worker sequence), checks the real CP
Thumb-2 PSF selector fallback with bit 5 clear and set, checks `ZV-E1@2.02`'s
real `col[13]` UI chain and 14 descriptor sites (confirming DCI `24.00p` stays
`0x0000`), verifies `opt+0x20` on `ILCE-7CM2`/`ILCE-7CR`/`ILME-FX2`, checks
`ILCE-7CR`'s `sabin/dcv_psf_table_movie_hdmiraw.bin` header/hash, restores the
original bytes, and verifies exact SHA-256 equality and restored forwarding.

## Pending hardware checks

- Live Movie-mode `PRM 0xce` HAITA behavior with an HDMI RAW-capable recorder
  attached (and physical HDMI TX / EDID negotiation on every body).
- Live read-only `PRM 0x0000` / `model_id -> menu_column` check on
  `ILCE-7CM2@2.01`, `ILCE-7CR@2.01`, `ILME-FX2@1.01`, `ZV-E10M2@1.02`,
  `ILCE-6700@2.00`, and `ILCE-9M3@4.00` before enabling their UI visibility patches.
- Confirmation of whether any synchronous `Backup_write` caller passes
  `0x02cf0494..0x02cf0496`.

### `.rela.dyn` RX cave relocation

All 7 targets place their 32-byte AArch64 stub inside a verified `appFw.so` `.rela.dyn` RX cave strictly `< PT_LOAD[0].p_memsz` (Core API 1+ compatible), verified with Capstone and Unicorn ARM64 emulation.

## Not known / Limits

- Status labels reflect actual testing: targets marked `emulated` are **offline-emulated / statically checked only** and have not been run on physical camera hardware.
- Behavior across firmware versions other than the pinned target versions is unknown.

## Credits

Built for the [Arcane Lantern Patch Kit](https://github.com/ArcaneLantern/arcane-lantern-patch-kit) and the [Arcane Lantern](https://github.com/ArcaneLantern) camera research community.
