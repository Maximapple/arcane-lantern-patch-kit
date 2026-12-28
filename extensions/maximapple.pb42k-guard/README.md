# Stateless 4.2K Playback Guard (`maximapple.pb42k-guard`)

**Status: OFFLINE-EMULATED ONLY — not yet run on physical hardware.**

Places a stateless 8-instruction (32-byte) leaf cave in `libmpr.so`'s `.rela.dyn` tail (strictly disjoint from `maximapple.xml3x2`) and hooks `ConvertLibSizeAndFrameRateToMprStreamProperty` (`cmp w1, #0x5a0`) to return `w0 = 0` for any clip with `width > 4096` or `height > 2560`.

| Body | Guard cave | `xml3x2` cave | Hook |
|---|---|---|---|
| ILCE-1 4.00 | `0x6e0c0..0x6e0e0` | `0x6e030..0x6e084` | `0x10a3e4` |
| ILCE-1M2 4.00 | `0x6f4c0..0x6f4e0` | `0x6f430..0x6f484` | `0x10e810` |
| ILCE-6700 2.00 | `0x64560..0x64580` | `0x645b8..0x6460c` | `0xeae20` |
| ILCE-7CM2 2.01 | `0x6e2e0..0x6e300` | `0x6e260..0x6e2b4` | `0x10c958` |
| ILCE-7CR 2.01 | `0x6e740..0x6e760` | `0x6e6c0..0x6e714` | `0x10c958` |
| ILCE-7M4 6.02 | `0x6e240..0x6e260` | `0x6e1c0..0x6e214` | `0x10ccec` |
| ILCE-7RM5 4.00 | `0x6a040..0x6a060` | `0x69fb8..0x6a00c` | `0x10cfdc` |
| ILCE-7SM3 5.01 | `0x6e4c0..0x6e4e0` | `0x6e440..0x6e494` | `0x10d110` |
| ILCE-9M3 4.00 | `0x6e0e0..0x6e100` | `0x6e060..0x6e0b4` | `0x10bd74` |
| ILME-FX2 1.01 | `0x6e740..0x6e760` | `0x6e6c0..0x6e714` | `0x10c94c` |
| ILME-FX30 6.01 | `0x6f200..0x6f220` | `0x6f180..0x6f1d4` | `0x10aea8` |
| ILME-FX3 7.02 | `0x6ed40..0x6ed60` | `0x6ecc0..0x6ed14` | `0x10aea8` |
| ILME-FX3A 2.02 | `0x6f200..0x6f220` | `0x6f180..0x6f1d4` | `0x10aea8` |
| ILME-FX6 6.02 | `0xdd500..0xdd520` | `0xdd470..0xdd4c4` | `0x1a2b84` |
| ZV-E10M2 1.02 | `0x66f20..0x66f40` | `0x66ea0..0x66ef4` | `0xf4ecc` |
| ZV-E1 2.02 | `0x67280..0x672a0` | `0x67208..0x6725c` | `0xf9270` |

## Loader-Slot / `.got.plt` Feasibility Proof

The `.rela.dyn` cave version is kept untouched because of two Core API 4 loader blockers, even though a clean indirect pointer slot exists on every body:

- **Indirect slot exists (16/16 bodies):** `_ZN16XavcsMovieReader45ConvertLibSizeAndFrameRateToMprStreamPropertyEjjN10libXavcMp414VideoFrameRateEN3mpr8ScanModeE` has `direct = 0` and exactly 1 `.plt` caller across all 16 bodies. Its `R_AARCH64_JUMP_SLOT` `.got.plt` entry lies strictly past `PT_GNU_RELRO` (writable RW memory) on every body (for example: ZV-E1 2.02 `got = 0x2e1328`, `relro_end = 0x2e1000`, `init = 0x732b0`, `plt = 0x73920`, caller `0xff5b8`, `fn = 0xf9270`).
- **Blocker 1 (`policy_app_files`):** `loader/core/policy.h` compiles `policy_app_files[] = { "appFw.so", ".code", ".data" }`, so `libmpr.so` is not permitted in `space: "app"` by `algate` (neither `.rela.dyn` nor `.got.plt` `op: "ptr"`).
- **Blocker 2 (lazy binding):** `DT_BIND_NOW`, `DF_BIND_NOW`, and `DF_1_NOW` are all `0` across all 16 `libmpr.so` binaries. Under lazy binding, `.got.plt` holds `libmpr_base + plt[0]` before first playback and `libmpr_base + fn` afterwards; a single static `op: "ptr"` cannot match both states without knowing bind timing.

| Body | `fn` | `.got.plt` | `PT_GNU_RELRO` end | `plt[0]` init | PLT caller |
|---|---|---|---|---|---|
| ILCE-1 4.00 | `0x10a3e4` | `0x2fd340` | `0x2fd000` | `0x7a930` | `0x110718` |
| ILCE-1M2 4.00 | `0x10e810` | `0x303350` | `0x303000` | `0x7c020` | `0x115294` |
| ILCE-6700 2.00 | `0xeae20` | `0x2aa2e0` | `0x2aa000` | `0x6f3f0` | `0xf1304` |
| ILCE-7CM2 2.01 | `0x10c958` | `0x2fe358` | `0x2fe000` | `0x7b0a0` | `0x1133d4` |
| ILCE-7CR 2.01 | `0x10c958` | `0x2fe358` | `0x2fe000` | `0x7b0a0` | `0x1133d4` |
| ILCE-7M4 6.02 | `0x10ccec` | `0x303350` | `0x303000` | `0x7b060` | `0x1142e0` |
| ILCE-7RM5 4.00 | `0x10cfdc` | `0x301358` | `0x301000` | `0x7b300` | `0x113a50` |
| ILCE-7SM3 5.01 | `0x10d110` | `0x304358` | `0x304000` | `0x7b300` | `0x114704` |
| ILCE-9M3 4.00 | `0x10bd74` | `0x2fe340` | `0x2fe000` | `0x7a940` | `0x112150` |
| ILME-FX2 1.01 | `0x10c94c` | `0x2fe358` | `0x2fe000` | `0x7b0a0` | `0x1133d0` |
| ILME-FX30 6.01 | `0x10aea8` | `0x2fb320` | `0x2fb000` | `0x7b700` | `0x112590` |
| ILME-FX3 7.02 | `0x10aea8` | `0x2fb320` | `0x2fb000` | `0x7b700` | `0x112590` |
| ILME-FX3A 2.02 | `0x10aea8` | `0x2fb320` | `0x2fb000` | `0x7b700` | `0x112590` |
| ILME-FX6 6.02 | `0x1a2b84` | `0x1093c88` | `0x1092000` | `0xec5b0` | `0x1a8644` |
| ZV-E10M2 1.02 | `0xf4ecc` | `0x2d6320` | `0x2d6000` | `0x72a40` | `0xfb388` |
| ZV-E1 2.02 | `0xf9270` | `0x2e1328` | `0x2e1000` | `0x732b0` | `0xff5b8` |

## Regenerate & Emulate

```bash
python src/gen_pb42k_alpk.py /path/to/fw_root catalogue/cameras extensions/maximapple.xml3x2/targets extensions/maximapple.pb42k-guard
```

All `16/16` targets passed offline Unicorn ARM64 emulation across 6 resolutions. None has run on a camera yet.
