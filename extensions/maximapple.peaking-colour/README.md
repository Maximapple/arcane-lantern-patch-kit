# Focus Peaking Colour (`maximapple.peaking-colour`)

> **Status: `OFFLINE-EMULATED ONLY — not tested on physical hardware`**
>
> All 16 targets were verified offline against unpacked `appFw.so` binaries using
> AArch64 Unicorn emulation. None have been run on physical cameras yet.

Replaces Sony's stock **Red** focus peaking colour slot (`case 0` of
`infra_wrapper_bb::detail::vdf_set_peaking`, sent over IPC `0x200d / 0x0152` as
raw BT.601 **`[Y, Cb, Cr]`** bytes) across all 16 unpacked BIONZ XR firmwares.
**Yellow**, **Blue**, and **White** peaking slots are left untouched.

## Presets (replacing stock Red `Y=81, Cb=90, Cr=240`)

| Choice ID | Label | BT.601 `[Y, Cb, Cr]` | Approx. RGB |
|---|---|---|---|
| `cyan` *(default)* | Cyan | `[170, 166, 16]` (`0xaa, 0xa6, 0x10`) | `(1, 255, 255)` |
| `neon-green` | Neon Green | `[145, 54, 34]` (`0x91, 0x36, 0x22`) | `(0, 255, 1)` |
| `magenta` | Magenta | `[106, 202, 222]` (`0x6a, 0xca, 0xde`) | `(255, 0, 254)` |
| `orange` | Orange | `[158, 44, 196]` (`0x9e, 0x2c, 0xc4`) | `(255, 143, 0)` |

Disable the extension to restore stock Red peaking (`Y=0x51, Cb=0x5a, Cr=0xf0`).

## How addresses and bytes were found

1. Located the 4-way jump table in `appFw.so` `.text` (where `file_offset == va`)
   for `infra_wrapper_bb::detail::vdf_set_peaking`:
   - `case 0` Red: `(0x51, 0x5a, 0xf0)` — 3 `mov w0, #imm; strb w0, [x29, #stk_y+k]` pairs
   - `case 1` Yellow: `(0xd2, 0x10, 0x92)` — untouched
   - `case 2` Blue: `(0x1d, 0xff, 0x53)` — untouched
   - `case 3` White: `(0xeb, 0x80, 0x80)` — untouched (shares `mov w0, #-0x80` for `Cb`/`Cr`)
2. Replaced only the three `MOVZ/MOVN W0` instructions in the Red slot with
   `MOVZ W0, #imm8` (`0x52800000 | (imm8 << 5)`).
3. Guarded the `appFw.so` ELF header (`0x0..0x10`) and every instruction
   immediately adjacent to the three patched instructions (`r0 - 4`, `r0 + 4`,
   `r1 + 4`, `r2 + 4..r2 + 12`).

## Target addresses (16 / 16 BIONZ XR bodies)

| Target | Stack `Y` off | Red `(Y, Cb, Cr)` *(patched)* | Yellow *(untouched)* | Blue *(untouched)* | White `(Y, Cb=Cr)` *(untouched)* |
|---|---|---|---|---|---|
| `ILCE-1@4.00` | `0x5d` | `0x2ebcda8`, `0x2ebcdb0`, `0x2ebcdb8` | `0x2ebce04`, `0x2ebce0c`, `0x2ebce14` | `0x2ebce1c`, `0x2ebce24`, `0x2ebce2c` | `0x2ebce34`, `0x2ebce3c` |
| `ILCE-1M2@4.00` | `0x5d` | `0x319b4ec`, `0x319b4f4`, `0x319b4fc` | `0x319b548`, `0x319b550`, `0x319b558` | `0x319b560`, `0x319b568`, `0x319b570` | `0x319b578`, `0x319b580` |
| `ILCE-6700@2.00` | `0x5d` | `0x34afb6c`, `0x34afb74`, `0x34afb7c` | `0x34afbc8`, `0x34afbd0`, `0x34afbd8` | `0x34afbe0`, `0x34afbe8`, `0x34afbf0` | `0x34afbf8`, `0x34afc00` |
| `ILCE-7CM2@2.01` | `0x5d` | `0x34e8150`, `0x34e8158`, `0x34e8160` | `0x34e81ac`, `0x34e81b4`, `0x34e81bc` | `0x34e81c4`, `0x34e81cc`, `0x34e81d4` | `0x34e81dc`, `0x34e81e4` |
| `ILCE-7CR@2.01` | `0x5d` | `0x34e8638`, `0x34e8640`, `0x34e8648` | `0x34e8694`, `0x34e869c`, `0x34e86a4` | `0x34e86ac`, `0x34e86b4`, `0x34e86bc` | `0x34e86c4`, `0x34e86cc` |
| `ILCE-7M4@6.02` | `0x3d` | `0x35b9b6c`, `0x35b9b74`, `0x35b9b7c` | `0x35b9bc0`, `0x35b9bc8`, `0x35b9bd0` | `0x35b9bd8`, `0x35b9be0`, `0x35b9be8` | `0x35b9bf0`, `0x35b9bf8` |
| `ILCE-7RM5@4.00` | `0x3d` | `0x35223fc`, `0x3522404`, `0x352240c` | `0x3522450`, `0x3522458`, `0x3522460` | `0x3522468`, `0x3522470`, `0x3522478` | `0x3522480`, `0x3522488` |
| `ILCE-7SM3@5.01` | `0x3d` | `0x351b84c`, `0x351b854`, `0x351b85c` | `0x351b8a0`, `0x351b8a8`, `0x351b8b0` | `0x351b8b8`, `0x351b8c0`, `0x351b8c8` | `0x351b8d0`, `0x351b8d8` |
| `ILCE-9M3@4.00` | `0x5d` | `0x32e43fc`, `0x32e4404`, `0x32e440c` | `0x32e4458`, `0x32e4460`, `0x32e4468` | `0x32e4470`, `0x32e4478`, `0x32e4480` | `0x32e4488`, `0x32e4490` |
| `ILME-FX2@1.01` | `0x5d` | `0x387e918`, `0x387e920`, `0x387e928` | `0x387e974`, `0x387e97c`, `0x387e984` | `0x387e98c`, `0x387e994`, `0x387e99c` | `0x387e9a4`, `0x387e9ac` |
| `ILME-FX3@7.02` | `0x5d` | `0x2dea0a8`, `0x2dea0b0`, `0x2dea0b8` | `0x2dea104`, `0x2dea10c`, `0x2dea114` | `0x2dea11c`, `0x2dea124`, `0x2dea12c` | `0x2dea134`, `0x2dea13c` |
| `ILME-FX30@6.01` | `0x5d` | `0x2dea244`, `0x2dea24c`, `0x2dea254` | `0x2dea2a0`, `0x2dea2a8`, `0x2dea2b0` | `0x2dea2b8`, `0x2dea2c0`, `0x2dea2c8` | `0x2dea2d0`, `0x2dea2d8` |
| `ILME-FX3A@2.02` | `0x5d` | `0x2dea0e4`, `0x2dea0ec`, `0x2dea0f4` | `0x2dea140`, `0x2dea148`, `0x2dea150` | `0x2dea158`, `0x2dea160`, `0x2dea168` | `0x2dea170`, `0x2dea178` |
| `ILME-FX6@6.02` | `0x3d` | `0x20f0148`, `0x20f0150`, `0x20f0158` | `0x20f019c`, `0x20f01a4`, `0x20f01ac` | `0x20f01b4`, `0x20f01bc`, `0x20f01c4` | `0x20f01cc`, `0x20f01d4` |
| `ZV-E1@2.02` | `0x5d` | `0x33c4044`, `0x33c404c`, `0x33c4054` | `0x33c40a0`, `0x33c40a8`, `0x33c40b0` | `0x33c40b8`, `0x33c40c0`, `0x33c40c8` | `0x33c40d0`, `0x33c40d8` |
| `ZV-E10M2@1.02` | `0x5d` | `0x30fb1b0`, `0x30fb1b8`, `0x30fb1c0` | `0x30fb20c`, `0x30fb214`, `0x30fb21c` | `0x30fb224`, `0x30fb22c`, `0x30fb234` | `0x30fb23c`, `0x30fb244` |

## Offline verification

Run the AArch64 Unicorn verification harness against unpacked firmwares:

```sh
python extensions/maximapple.peaking-colour/src/emu_peaking_colour.py --firmware-root <dir>
```

Or set `AL_FIRMWARE_ROOT=<dir>`. For each body the harness checks every guard
op, executes the real `vdf_set_peaking` jump-table dispatch for cases `0..3`,
verifies stock `(Red, Yellow, Blue, White)`, applies each of the 4 presets
(checking `Red` matches the preset and `Yellow`/`Blue`/`White` remain stock),
restores the original bytes, and checks exact `appFw.so` SHA-256 equality.

## Caveats

- Offline-emulated only; subjective peaking contrast on LCD/EVF/HDMI has not yet
  been checked on physical hardware.
- Only the Red menu slot is replaced so Yellow, Blue, and White remain
  available as stock options.

## Not known / Limits

- Status labels reflect actual testing: targets marked `emulated` are **offline-emulated / statically checked only** and have not been run on physical camera hardware.
- Behavior across firmware versions other than the pinned target versions is unknown.

## Credits

Built for the [Arcane Lantern Patch Kit](https://github.com/ArcaneLantern/arcane-lantern-patch-kit) and the [Arcane Lantern](https://github.com/ArcaneLantern) camera research community.
