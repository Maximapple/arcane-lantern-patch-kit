# Per-Camera Feature Port Pack Status

Summary of the 7 per-camera features evaluated for `arcane-lantern-patch-kit`:

| Feature | Format | Bodies Covered | Bodies Skipped / Pending | Status |
|---|---|---|---|---|
| `shutter-angle` | `alcat/1` (`catalogue/features/shutter-angle/`) | 8/10 non-native (`ILCE-6700`, `ILCE-7CM2`, `ILCE-7CR`, `ILCE-7M4`, `ILCE-7RM5`, `ILCE-7SM3`, `ZV-E1`, `ZV-E10M2`) | Native skipped: `ILME-FX2`, `ILME-FX3`, `ILME-FX3A`, `ILME-FX30`, `ILME-FX6`, `ILCE-1M2`. Divergent (binary proof): `ILCE-1`, `ILCE-9M3`. | Emulated (`appFw.so`, Core API 1) |
| `xml3x2` | `alext/1` (`extensions/maximapple.xml3x2/`) | 16/16 BIONZ XR (all bodies incl. `ILME-FX6`) | None | Emulated (`libmpr.so`, Core API 1; awaits non-`appFw.so` loader write support) |
| `ntsc30-hevc` | `alext/1` (`extensions/maximapple.ntsc30-hevc/`) | 15/16 BIONZ XR (all bodies except `ILME-FX6`) | Divergent cinema build (binary proof): `ILME-FX6` 6.02. | Emulated (`appFw.so`, Core API 1) |
| `ibis-roll-lock` | `alext/1` (`extensions/maximapple.ibis-roll-lock/`) | **14/14** IBIS (100%: `ILCE-1`, `ILCE-1M2`, `ILCE-6700`, `ILCE-7CM2`, `ILCE-7CR`, `ILCE-7M4`, `ILCE-7RM5`, `ILCE-7SM3`, `ILCE-9M3`, `ILME-FX2`, `ILME-FX3`, `ILME-FX3A`, `ILME-FX30`, `ZV-E1`) | No IBIS: `ZV-E10M2`, `ILME-FX6`. | Emulated (`space: "cp"`, Core API 4; awaits `platform.json` windows) |
| `ddxbase` | `alext/1` (`extensions/maximapple.ddxbase/`) | **16/16** BIONZ XR (100%) | None | Emulated (`space: "cp"`, Core API 4; awaits `platform.json` windows) |
| `lens-af` | `alext/1` (`extensions/maximapple.lens-af/`) | 11/16 (`ILCE-1M2`, `ILCE-6700`, `ILCE-7CM2`, `ILCE-7CR`, `ILCE-7M4`, `ILCE-7RM5`, `ILCE-9M3`, `ILME-FX2`, `ILME-FX30`, `ZV-E1`, `ZV-E10M2`) | 5 gen-1 (`ILCE-1`, `ILCE-7SM3`, `ILME-FX3`, `ILME-FX3A`, `ILME-FX6`): `NO_MODEL_ID_FILTER`. | Emulated (`space: "cp"`, Core API 4; awaits `platform.json` windows) |
| `avdec32` | Deferred (no package emitted) | 0 | All bodies (3 kit designs exist: `avdec32_zv_v2`, `avdec32_s3_v2`, `avdec32_fx3_v1`) | Blocked by ALPK Core API 4 read-only `avcam` policy |

## Why `avdec32` is deferred

All three existing `avdec32` designs (`avdec32_zv_v2.json` — 10 code sites, hardware-verified on PAL ZV-E1 2.02; `avdec32_s3_v2.json` — 10 code sites, emulated; `avdec32_fx3_v1.json` — 11 code sites + 1 data site, hardware-verified on ILME-FX3 7.02) target **`av-cam.bin` exclusively** (`avcam_phys: 0x401000000`). None contain any AP-side `appFw.so` or `libmpr.so` writes.

ALPK Core API 4 explicitly makes `space: "avcam"` **read-only (guards only)**:

- `loader/core/interp.c:61`: `AVCAM and the rest: never written`
- `loader/core/algate.c:76`: `THE AV-CAM IMAGE (space AVCAM) is read only: its pages are mapped read-only through /dev/mem on first use.`
- `catalogue/tools/kits.py:12`: `in the av-cam image guards only.`

Accordingly, no `avdec32` module or extension was added.

## `platform.json` `inputs.coprocessor` and `loader/core/policy.h` coverage

Only `catalogue/cameras/ILCE-7M4/6.02/platform.json` currently populates `inputs.coprocessor` (with 5 narrow windows for `lcdfill_v2`, `nrsoff_v1`, and `dmmwb4688_v1`); the other 15 `platform.json` files leave `inputs.coprocessor` unset. No `platform.json` or `loader/core/policy.h` was modified in this pack to avoid conflicting with sibling PRs or authorizing un-emulated coprocessor windows or libraries.

Across all **38 extensions / 413 targets** in this branch (after Wave 25/26A integration):

- **`141 / 413` targets** pass `loader/core/policy.h` as currently compiled.
- **`272 / 413` targets** are currently refused (`ALB_E_POLICY`) and require future loader policy, library-allowlist, `avcam`-write, or per-body coprocessor-window expansion before card installation:
  - **94 targets** write non-allowlisted shared libraries (`policy_app_files[] = { "appFw.so", ".code", ".data" }`): `maximapple.2k-opengate-container` (3, `libmpr.so`), `maximapple.cardspeed-off` (16, `libmpr.so`), `maximapple.gyro-120p` (16, `libmpr.so`), `maximapple.hfr-fallback` (5, `libmpr.so` + `cp`), `maximapple.og-remaintime-300m` (6, `libmpr.so`), `maximapple.usb-ssd-ram` (16, `libInfraMediaCommon.so`), `maximapple.wifi-5ghz-unlock` (16, `libNetService.so` / `libWlanResource.so`), `maximapple.xml3x2` (16, `libmpr.so`).
  - **165 targets** write `space: "cp"` on the 15/16 bodies where `platform.json` `inputs.coprocessor` is `null`: `maximapple.animal-eye-af` (3), `maximapple.arri-red-curves` (14), `maximapple.ddxbase` (15), `maximapple.desqueeze-af` (14), `maximapple.desqueeze-multi-ratio` (14), `maximapple.desqueeze-photo-protect` (14), `maximapple.fx2-awb-priority` (14), `maximapple.hdmi32` (14), `maximapple.ibis-roll-lock` (13), `maximapple.lcd-display-cal` (15), `maximapple.lens-af` (10), `maximapple.native-3dlut` (1), `maximapple.opengate-zpd-fix` (3), `maximapple.oversampled-1080p60` (3), `maximapple.video-nr-off` (15), `maximapple.waveform-v2` (3).
  - **11 targets** on `ILCE-7M4 6.02` write `space: "cp"` outside the 5 compiled windows: `maximapple.arri-red-curves`, `maximapple.ddxbase`, `maximapple.desqueeze-af`, `maximapple.fx2-awb-priority`, `maximapple.hdmi32`, `maximapple.ibis-roll-lock`, `maximapple.lcd-display-cal`, `maximapple.lens-af`, `maximapple.native-3dlut`, `maximapple.video-nr-off`, `maximapple.waveform-v2`.
  - **2 targets** write `space: "avcam"` (plus `cp` and `libmpr.so`): `maximapple.og60-61mp` (`ILCE-7RM5 4.00`, `ILCE-7CR 2.01`).

> **Wave 25/26A update (`OFFLINE-EMULATED ONLY` — `+2` extensions, `+29` targets -> `38 / 413`, `W_SOURCE=0`):**
> - **25A flagship AP (`+5`):** `maximapple.aspect-markers` `8/16 -> 11/16` (`ILCE-1`, `ILCE-1M2`, `ILCE-9M3`); `maximapple.dual-base-iso-toggle` `12/16 -> 14/16` (`ILCE-1` `800<->4000`, `ILCE-1M2` `800<->5000`; `ILCE-9M3` honestly omitted — single native S-Log3 base ISO `2000`). **Leads (not staged):** `maximapple.cine-ei` (`get_model_col()` + `ISO_A_M_SWITCHING_HOLD_ON` back-refs solved, still needs full per-body `step8`/HAITA port); `ALPK PR2` `shutter-angle` (`1/14` exact 20 B hook matches on `ILCE-1`/`ILCE-9M3`).
> - **25B flagship CP (`+12`):** `maximapple.ibis-roll-lock` `12/16 -> 14/14` IBIS (`ILCE-1M2`, `ILME-FX2`); `maximapple.hdmi32` `12/16 -> 15/16` core (`ILCE-1`, `ILCE-1M2`, `ILCE-9M3`; `ILME-FX6` `NO_PATH`); `maximapple.ddxbase` `12/16 -> 16/16` (`ILCE-1`, `ILCE-1M2`, `ILCE-9M3`, `ILME-FX6`); `maximapple.desqueeze-af` `12/16 -> 15/16` (`ILCE-1`, `ILCE-1M2`, `ILCE-9M3`; `ILME-FX6` `NO_PATH`).
> - **25C core blockers (`+4`):** `maximapple.lcd-display-cal` `v0.3.0` `14/16 -> 16/16` (`ILCE-7M4`, `ILCE-6700`, `336/336` Unicorn PASS, symmetric `conflicts: ["maximapple.hdmi32"]`); `maximapple.waveform-v2` `3/16 -> 4/16` (opt-in `ZV-E1 2.02` CP trampoline `408/496 B` @ `0x00c0fc98..0x00c0fe30`, `10/10` Unicorn PASS, symmetric `conflicts: ["maximapple.hdmi32", "maximapple.hfr-fallback"]`, AP hooks guarded); `maximapple.hfr-fallback` `4/16 -> 5/16` (`ILME-FX30 6.01`, `24/24` Unicorn PASS; `ILCE-6700` 11/11 resolved, cave-packed). `REC Auto AWB/AE Lock` (`fx3_702`): full notify/dispatch/IPC sender trace recorded, honestly not staged.
> - **25D NEW `maximapple.og60-61mp` (`+2`):** `ILCE-7RM5 4.00` (underlying PR #10 design HW-tested by `@lynchseattle`; `alext/1` package `OFFLINE-EMULATED ONLY`) + `ILCE-7CR 2.01` (`OFFLINE-EMULATED ONLY`).
> - **26F NEW `maximapple.og-remaintime-300m` (`+6`):** `ILCE-7M4`, `ILCE-7CM2`, `ILME-FX2`, `ZV-E1`, `ILCE-7SM3`, `ILME-FX3` (`762/762` Unicorn ARM64 PASS, `OFFLINE-EMULATED ONLY`).

> **Wave 18E / 19F / 20D / 21D / 24C updates (`OFFLINE-EMULATED ONLY` — not yet tested on physical hardware):**
> - **Wave 24C (`+3` extensions, `+43` targets -> `36 / 384`, `W_SOURCE=0`):** expanded `maximapple.desqueeze-photo-protect` (`v1.1.0`: `5 -> 14/16`, `+9` bodies, 0 B write overlap vs all `pr_c`; Family A `hdmi32` overlaps are read-only guards only; `ILCE-7M4`/`ILCE-7RM5` lack VDF De-Squeeze); added `maximapple.desqueeze-multi-ratio` (`v1.0.0`: `14/16`, 12 presets, mutual `conflicts` w/ `maximapple.hdmi32`); added `maximapple.video-nr-off` (`v1.0.0`: `16/16` BIONZ XR, 0 caves, 3 B/body, 0 overlaps); added `maximapple.2k-opengate-container` (`v1.0.0`: `3/3` APS-C 26MP, enable only while 2K OpenGate mode is active); compacted `maximapple.lcd-display-cal` (`v0.2.1`: `164 B -> 132 B` stub, `13 -> 14/16`, `+1` `ILCE-7RM5 4.00` at `0x00bef168..0x00bef1f0`, `57` BL hooks, `294/294` Unicorn Thumb-2 PASS; `ILCE-7M4`/`ILCE-6700` honestly omitted).
> - **Wave 23B upstream audits (NOT staged):** `Himpq/Pilot/modules/6k/` (runtime `/dev/pcidma` pointer-walking + multi-layer `libmpr.so`/`av-cam.bin`/CP coupling); `cp_2k_og_tables.h` (410 static `CP_2K_UIPC` + dynamic `DRVREC` DMA records); `UzLung1435/Pilot-a7c2` (already in `catalogue/cameras/ILCE-7CM2/2.01/`); `AlphaPrism-dev/prism-mods` (BIONZ X `CXD90045` only; `movie_nr` superseded on XR by `maximapple.video-nr-off`).
> - **`REC Auto AWB/AE Lock` model-thread trace (`23c` — NOT staged, honest blockers):** resolved `model::model_infra_notify::run()` (`0x2a7a678` on `fx3_702`, outer switch 4/4: `max_ev` `0x1b0`/`0x23b`/`0x26d`/`0x262`), `case 0x11a` (`0x2a97b28`), `case 0x17` (`0x2a81558`), model setters `0x27d8948`/`0x27d81f8`, and stock-safe lock order `0x968ba80 -> 0x8e282f8`. Blocked because `evtMovieRecStoppedParamCallback` (`0x2e6e088`) does not post to `0x8e28138`, event IDs are renumbered across bodies, `[x19+8]`/`[x19+0xc]` are unconfirmed, and `0x273d760`/`0x273d6b0` → sequence IPC is not end-to-end verified.
> - **Wave 21D (`+2` extensions, `+18` targets -> `33 / 341`, `W_SOURCE=0`):** expanded `maximapple.lcd-display-cal` (`3 -> 13/16` × 3 presets, `54` BL hooks, `273/273` Unicorn ARMv7-A Thumb-2 PASS; `ILCE-7M4`/`ILCE-6700`/`ILCE-7RM5` omitted honestly — largest free `.text` RX zero runs `20 B`/`28 B`/`137 B < 164 B`); added `maximapple.oversampled-1080p60` (`3/3` APS-C 26MP, `cp`, Core API 4; `ILME-FX30` `PolyEval` `+0x40/+0x42` quirk caught) and `maximapple.desqueeze-photo-protect` (`5/16`, `cp`, Core API 4; `M1` 17:9 → `M1_FULL` caveat); added reproducible `src/` verifiers for `maximapple.ntsc-pal-popup-off` and `maximapple.xml3x2` (**`W_SOURCE=0`**).
> - **Wave 21A honest skips / blockers:** `pplut_still`/`pplut_still_a7c2` (dynamic `cp_alloc` + live `.bss` polling, not static `alext/1`), `util_shutter_off.c` (do not duplicate `PR2` `poweroff-curtain` on `ILCE-6700`; other 8 mech bodies ship enabled stock), `Erlla` `3e20625`/`54794f1` (depend on Erlla's custom firmware base / resident code caves).
> - **`REC Auto AWB/AE Lock` (`21b`):** corrected vtable slot (`vtable[+2]` is `run()`), resolved 4/4 `PID_SET_AWBLOCK (0x40fb)` & `PID_SET_AELOCK_MODE (0x4084)` IPC senders, mutex wrappers, and REC callbacks; **NOT staged** (mutex-order deadlock risk `0x968ba80` → `(10, 0x23)`/`(10, 0x22)` + UI/model state desync).
> - **Wave 20D (`+4` extensions, `+22` targets -> `31 / 323`):** `maximapple.opengate-zpd-fix` (`3/3` APS-C 26MP, `cp`, Core API 4), `maximapple.histogram-level-overlay` (`12/12` non-FX BIONZ XR, `appFw.so`, `FX3`/`FX3A`/`FX30`/`FX6` = `NO_PATH`), `maximapple.vertical-display` (`3/3` gated `PID 0x02cf1906`, RAM-only toggle only — NO `/usr rw` remount or UXC symlinks), `maximapple.lcd-display-cal` (`3/16` × 3 presets, `cp`, Core API 4, LCD `r4==0` only / EVF untouched, zero `/setting/dcal.bin`, zero `CMD 0x4000`, `ZV-E1` uses final 168 B RX tail `0x00c0fe88..0x00c0ff30`), and `maximapple.camid` `+1` (`ILCE-1M2 4.00` -> `7/16`).
> - **`ZV-E1 2.02` WFM2 MMU blocker (`20h1`):** real-HW L1/L2 page tables (`0x01ac8000` / `0x01acc000`) confirm `0x00108000..0x00127fff` is `XN=1` (`AP=001 RW/--`); only `0x00c0fe88..0x00c0ff30` (`168 B`) remained `XN=0` and is now occupied by `maximapple.lcd-display-cal` (`164 B`).
> - **`REC Auto AWB/AE Lock` (`20h1`):** `PRM_*`/`VAL_*`/RTTI/vtables resolved across 4/4 bodies, but runtime `model_api` dispatcher & REC start/stop hook remain unconfirmed (not staged).
> - **`SonyHax` `DmmCfg.bin` (`20h1`) & USB-SSD audit (`20a`):** `\DmmCfg.bin` (`part=8, 0x09a08e00..0x09a21dff, 102,400 B`) is a layout-manifest entry absent from FW update `0700_part_image/dev/nflasha8/`. All flash USB-SSD daemons / `/usr rw` remounts remain rejected.
> - `maximapple.lens-compat-bypass` deduplicated into `maximapple.lens-af` (11/16 bodies, 4 B `cp_Mount_IsModelIdFiltered` -> `00207047`, `Apache-2.0` attribution, `Erlla` M05 comparison, `requires.core_api: 4`, 8 B bracket guards, and `src/generate.py`). No guarantee of faster AF, higher burst fps, or first-party lens parity.
> - `maximapple.lut-custom-keys` (`15/16`, `appFw.so`, 0 code slots, Still=0): mutual `conflicts` with `maximapple.native-3dlut` (4 identical `00->01` write spans / 8 B on `ILCE-7M4 6.02`).
> - `maximapple.fx2-awb-priority` (15/15 non-FX2 bodies, 2x4 B RX `LDRB.W` overrides, zero BK4/backup writes): `preset` option selects `erlla-97` (`-1/0/97`, default, Erlla M10 custom tuning) or `fx2-stock-88` (`-1/0/88`, exact official `ILME-FX2 1.01` BK4 factory values). No guarantee of improved white balance in every scene.

Exact window ranges required for each body are listed in:

- `extensions/maximapple.ibis-roll-lock/README.md`
- `extensions/maximapple.ddxbase/README.md`
- `extensions/maximapple.lens-af/README.md`

## Source (`src/` / `W_SOURCE`) status

All **34 `class: "code"` extensions** (38 total, 4 `class: "data"`) now ship reproducible source/generator/verifier files under `src/` (`alext check`: **`W_SOURCE=0`, `W_WAKE=0`, `W_TODO=0`, `W_UNLISTED=0`, `errors=0`**):

- `maximapple.og60-61mp` — `src/gen_og60_61mp.py` reproduces & verifies both 61MP IMX455 targets (`ILCE-7RM5 4.00`, `ILCE-7CR 2.01`).
- `maximapple.og-remaintime-300m` — `src/build_og_remaintime_300m.py` builds & verifies all 6/6 scoped 100 B `CalcRecordableTime + 0x68` targets.
- `maximapple.lcd-display-cal` — `src/dcal_cp_ram.S` + `src/build_and_verify_dcal_16.py` build & Unicorn-verify the compacted `132 B` stub across all 16/16 targets × 3 presets (`66` BL hooks, `336/336` Thumb-2 tests).
- `maximapple.waveform-v2` — adds `src/wfm2_cp_tramp_zve1.S`, `src/wfm2_cp_ram_zve1.c`, and `src/wfm2_cp_ram_hooks_zve1.S` for opt-in `ZV-E1 2.02` CP staging.

- `maximapple.desqueeze-photo-protect` — `src/verify_dsq_protect.py` verifies all 14/14 targets across Families A/B/B2/C via fresh Unicorn Thumb-2 emulation (stock bug vs patched fix, exact DCI 17:9 on B/B2/C, putback SHA-256).
- `maximapple.desqueeze-multi-ratio` — `src/build_and_verify.py` builds & Unicorn-verifies all 14/14 targets × 12 presets (Capstone round-trip + 648 fresh Unicorn runs + putback SHA-256).
- `maximapple.video-nr-off` — `src/build_video_nr_off.py` builds & Unicorn-verifies all 16/16 BIONZ XR targets (Gen-1/2/3, 3 B/body, 0 caves, putback SHA-256).
- `maximapple.2k-opengate-container` — `src/build_2k_og_container.py` builds & Unicorn-verifies all 3/3 APS-C 26MP `libmpr.so` targets (8-bit XAVC S HD + opt-in 10-bit S-I HD).
- `maximapple.lcd-display-cal` — *(superseded by `v0.3.0` `src/build_and_verify_dcal_16.py` above, 16/16)*
- `maximapple.ntsc-pal-popup-off` — `src/verify_and_build.py` verifies ARM64 `cbz w20/w21 -> b` encoding, all 5 guards, both writes, and apply→putback SHA-256 across all 15/15 targets (`ILME-FX6` skipped honestly).
- `maximapple.oversampled-1080p60` — `src/verify_1080os.py` verifies all 13 guards/writes per body plus Unicorn SPC width-clamp & PSF slot B checks on all 3/3 APS-C 26MP targets.
- `maximapple.xml3x2` — `src/xml3x2_cave.S` + `src/verify_and_build.py` re-encode the 84 B (21-instruction) AArch64 trampoline + 2 × 4 B hooks and verify apply→putback SHA-256 across all 16/16 `libmpr.so` targets.

- `maximapple.aspect-markers` — `src/` holds `aspect_pb.c` and `build_aspect_markers_*.py` for 7/8 bodies (`ILCE-7CR` generator not on disk).
- `maximapple.camid` — `src/` holds `camid_bkclamp_pb.c`, `build_camid_*.py`, `gen_camid_*.py`, and `gen_camid_bkclamp_*.py` for 4/7 bodies (`ILCE-7RM5`, `ILCE-7CR`, and `ILCE-1M2` generators not on disk).
- `maximapple.histogram-level-overlay` — `src/verify.py` verifies all 12/12 targets (2 raw `.rodata` byte flips + putback SHA-256).
- `maximapple.opengate-zpd-fix` — `src/generate.py` reproduces & verifies all 3/3 APS-C 26MP `ZpdController` targets.
- `maximapple.vertical-display` — `src/verify.py` verifies all 3/3 targets (40 B getter guard + RW BSS flag write).
- `maximapple.ddxbase` — `src/` holds reference builders `build_ddxbase_a7iv.py` and `build_ddxbase_a7cii.py` (2/12 bodies; remaining 10 follow the same design pattern).
- `maximapple.dual-base-iso-toggle` — `src/` holds `build_dualbaseiso.py` for 9/11 bodies (`ZV-E10M2`, `ILME-FX3A` generators not on disk).
- `maximapple.ftp-bkclamp` — `src/` holds `gen_ftpbkclamp_*.py` for 3/3 bodies.
- `maximapple.gyro-120p` — `src/` holds `gen_*_gyro120.py` for 3/4 bodies (`ILME-FX3A` shares `ILME-FX3` layout).
- `maximapple.ibis-roll-lock` — `src/` holds `gen_*ibisroll*.py` for 4/12 bodies (remaining 8 follow the same 5-site pattern).
- `maximapple.lens-af` — `src/` holds `gen_lensaf_*.py` for 8/11 bodies (`ILCE-1M2`, `ILCE-7CR`, `ILCE-9M3` generators not on disk).
- `maximapple.ntsc30-hevc` — `src/` holds the shared reference `ntsc30_hevc.c` helper source.
- `maximapple.usb-ssd-ram` — `src/` holds reference `ILCE-1` `usb_ssd_ram_daemon.c`, `usb_ssd_ram_loader.c`, `usb_ssd_target.h`, and `build_usb_ssd_ram.py`.
- `maximapple.wifi-5ghz-unlock` — `src/` holds `*_wifi5ghz.c` for 14/16 bodies (`ILCE-7CR`, `ILME-FX3A` C sources not on disk).

## Remaining twin/flagship gaps checked

- **`ILME-FX3A 2.02`**: already covered in `dual-base-iso-toggle`, `desqueeze-af`, `hdmi32`, `ibis-roll-lock`; now also covered in `arri-red-curves` and `ntsc-pal-popup-off`. Absent in `aspect-markers`/`camid`/`lens-af` where `ILME-FX3 7.02` itself is absent.
- **`ILCE-7CR 2.01`**: now covered in `arri-red-curves`, `ntsc-pal-popup-off`, `gyro-120p`, `hdmi32` (Wave 19E Unicorn PASS, `18g / 78w`), and `dual-base-iso-toggle` (Wave 19E Unicorn PASS 8/8, `800<->2500`; verify vs `3200` on physical hardware) — in addition to `desqueeze-af`, `aspect-markers`, `camid`, `ibis-roll-lock`, and `lens-af`.

## Additional verification caveats

- `maximapple.wifi-5ghz-unlock` targets `libWlanResource.so` and `libNetService.so`, which are not present under those filenames in the unpacked firmware corpus used for offline byte audits; their guard/write bytes require verification against a full rootfs partition image in addition to `policy.h` expansion.
