# Grid Line Colour (`maximapple.grid-line-colour`)

> **Status: `OFFLINE-EMULATED ONLY — not tested on physical hardware`**
>
> All 15 targets were verified offline against unpacked `appFw.so` binaries using
> AArch64 Unicorn emulation. None have been run on physical cameras yet.

Replaces Sony's stock opaque white grid lines (`stella::CColor` **`[R, G, B, A]`**
= `[255, 255, 255, 255]`) inside `appFw.so` `view_grid_line` across 15 of the 16
unpacked BIONZ XR firmwares by zeroing selected `R`/`G`/`B` channel stores with
`strb wzr, [xN, #imm]` while keeping **`A=255` guarded and untouched**.

`ILME-FX6@6.02` is **excluded** because its `appFw.so` does not contain the
`14view_grid_line` class (15 / 16 bodies covered).

## Presets (replacing stock white `[255, 255, 255, 255]`)

| Choice ID | Label | `stella::CColor [R, G, B, A]` | Channels zeroed |
|---|---|---|---|
| `cyan` *(default)* | Cyan | `[0, 255, 255, 255]` | `R` |
| `green` | Green | `[0, 255, 0, 255]` | `R`, `B` |
| `magenta` | Magenta | `[255, 0, 255, 255]` | `G` |
| `yellow` | Yellow | `[255, 255, 0, 255]` | `B` |
| `red` | Red | `[255, 0, 0, 255]` | `G`, `B` |
| `blue` | Blue | `[0, 0, 255, 255]` | `R`, `G` |

Disable the extension to restore stock white grid lines `[255, 255, 255, 255]`.

## How addresses and bytes were found

1. Resolved the `14view_grid_line` RTTI string -> typeinfo -> vtable inside each
   `appFw.so` binary and located the four consecutive byte stores writing
   `stella::CColor` `[R, G, B, A]` to offsets `+0x40..+0x43` from `0xff`
   (`mov wR, #-1`):
   - `11` bodies use `w0, [x19, #0x40..0x43]`
   - `4` bodies (`ILCE-6700`, `ILME-FX3`, `ILME-FX3A`, `ILME-FX30`) use
     `w2, [x1, #0x40..0x43]`
2. Each preset writes `strb wzr, [xN, #imm]` (`0x3900001f | (imm << 10) | (rn << 5)`)
   only to the zeroed `R`/`G`/`B` store instruction(s).
3. Guarded the `appFw.so` ELF header (`0x0..0x10`), the `mov wR, #-1` setup
   block preceding `+0x40`, and the `+0x43` alpha store plus following
   instruction so `A=0xff` cannot be altered.

## Target addresses (15 / 16 BIONZ XR bodies)

| Target | Encoding | `mov #-1` | `R` (`+0x40`) | `G` (`+0x41`) | `B` (`+0x42`) | `A` guarded (`+0x43`) |
|---|---|---|---|---|---|---|
| `ILCE-1@4.00` | `w0, [x19]` | `0x15461f0` | `0x1546200` | `0x1546204` | `0x1546208` | `0x154620c` |
| `ILCE-1M2@4.00` | `w0, [x19]` | `0x16cb108` | `0x16cb118` | `0x16cb11c` | `0x16cb120` | `0x16cb124` |
| `ILCE-6700@2.00` | `w2, [x1]` | `0x196cd90` | `0x196cd98` | `0x196cd9c` | `0x196cda0` | `0x196cda4` |
| `ILCE-7CM2@2.01` | `w0, [x19]` | `0x17e4a78` | `0x17e4a88` | `0x17e4a8c` | `0x17e4a90` | `0x17e4a94` |
| `ILCE-7CR@2.01` | `w0, [x19]` | `0x17e4b58` | `0x17e4b68` | `0x17e4b6c` | `0x17e4b70` | `0x17e4b74` |
| `ILCE-7M4@6.02` | `w0, [x19]` | `0x1880ca4` | `0x1880cb4` | `0x1880cb8` | `0x1880cbc` | `0x1880cc0` |
| `ILCE-7RM5@4.00` | `w0, [x19]` | `0x1841ba4` | `0x1841bb4` | `0x1841bb8` | `0x1841bbc` | `0x1841bc0` |
| `ILCE-7SM3@5.01` | `w0, [x19]` | `0x183fbac` | `0x183fbbc` | `0x183fbc0` | `0x183fbc4` | `0x183fbc8` |
| `ILCE-9M3@4.00` | `w0, [x19]` | `0x194645c` | `0x1946464` | `0x1946468` | `0x194646c` | `0x1946470` |
| `ILME-FX2@1.01` | `w0, [x19]` | `0x1b177d8` | `0x1b177e8` | `0x1b177ec` | `0x1b177f0` | `0x1b177f4` |
| `ILME-FX3@7.02` | `w2, [x1]` | `0x1741568` | `0x1741570` | `0x1741574` | `0x1741578` | `0x174157c` |
| `ILME-FX30@6.01` | `w2, [x1]` | `0x1741138` | `0x1741140` | `0x1741144` | `0x1741148` | `0x174114c` |
| `ILME-FX3A@2.02` | `w2, [x1]` | `0x1741568` | `0x1741570` | `0x1741574` | `0x1741578` | `0x174157c` |
| `ZV-E1@2.02` | `w0, [x19]` | `0x195b450` | `0x195b458` | `0x195b45c` | `0x195b460` | `0x195b464` |
| `ZV-E10M2@1.02` | `w0, [x19]` | `0x179a708` | `0x179a710` | `0x179a714` | `0x179a718` | `0x179a71c` |

*Not supported:* `ILME-FX6@6.02` (`14view_grid_line` absent from `appFw.so`).

## Offline verification

Run the AArch64 Unicorn verification harness against unpacked firmwares:

```sh
python extensions/maximapple.grid-line-colour/src/emu_grid_line_colour.py --firmware-root <dir>
```

Or set `AL_FIRMWARE_ROOT=<dir>`. For each body the harness checks every guard
op, executes the real `view_grid_line` `mov wR, #-1` through `strb [xN, #0x43]`
sequence in AArch64 Unicorn, verifies stock `(255, 255, 255, 255)` and all 6
presets with `A=255` preserved, restores the original bytes, and checks exact
`appFw.so` SHA-256 equality.

## Caveats

- Offline-emulated only; on-screen visibility across Rule of 3rds, Square, and
  Diag+Square grids has not yet been checked on physical hardware.
- Only primary colour channels (`0` or `255`) are used so each channel edit is a
  single in-place `strb wzr` with no code cave or extra register needed.

## Not known / Limits

- Status labels reflect actual testing: targets marked `emulated` are **offline-emulated / statically checked only** and have not been run on physical camera hardware.
- Behavior across firmware versions other than the pinned target versions is unknown.

## Credits

Built for the [Arcane Lantern Patch Kit](https://github.com/ArcaneLantern/arcane-lantern-patch-kit) and the [Arcane Lantern](https://github.com/ArcaneLantern) camera research community.
