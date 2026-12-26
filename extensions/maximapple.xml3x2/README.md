# Scoped 3:2 XML Sidecar (`maximapple.xml3x2`)

Patches `libmpr.so` with a scoped NRT XML sidecar code cave (dead `.rela.dyn` tail) and hook to emit accurate 3:2 metadata and Long-GOP XAVC S AVC level for open-gate recordings.

## Why `alext/1` (not `alcat/1`)

All 8 patches per body target `libmpr.so`. `catalogue/tools/records.py` restricts `alcat/1` features to `appFw.so`, while `alext/1` accepts any mapped library in `space: "app"` (matching `maximapple.wifi-5ghz-unlock`).

> **Note:** The current start-up loader (`loader/core/algate.c`) resolves and writes `appFw.so` and its slots only. This extension passes `alext check` and `alext build --route ram` and is ready for loader support of non-`appFw.so` mapped libraries (or USB kit application).

## Covered bodies (16/16 BIONZ XR, offline-emulated only)

- `ILCE-1` 4.00 (`xml3x2_a1`, 8 `libmpr.so` patches)
- `ILCE-1M2` 4.00 (`xml3x2_a1m2`, 8 `libmpr.so` patches)
- `ILCE-6700` 2.00 (`xml3x2_a6700`, 8 `libmpr.so` patches)
- `ILCE-7CM2` 2.01 (`xml3x2_c2`, 8 `libmpr.so` patches)
- `ILCE-7CR` 2.01 (`xml3x2_cr`, 8 `libmpr.so` patches)
- `ILCE-7M4` 6.02 (`xml3x2_a7iv`, 8 `libmpr.so` patches)
- `ILCE-7RM5` 4.00 (`xml3x2_a7r5`, 8 `libmpr.so` patches)
- `ILCE-7SM3` 5.01 (`xml3x2_s3`, 8 `libmpr.so` patches)
- `ILCE-9M3` 4.00 (`xml3x2_a9m3`, 8 `libmpr.so` patches)
- `ILME-FX2` 1.01 (`xml3x2_fx2`, 8 `libmpr.so` patches)
- `ILME-FX3` 7.02 (`xml3x2_fx3`, 8 `libmpr.so` patches)
- `ILME-FX30` 6.01 (`xml3x2_fx30`, 8 `libmpr.so` patches)
- `ILME-FX3A` 2.02 (`xml3x2_fx3a`, 8 `libmpr.so` patches)
- `ILME-FX6` 6.02 (`xml3x2_fx6`, 8 `libmpr.so` patches)
- `ZV-E1` 2.02 (`xml3x2_zv`, 8 `libmpr.so` patches)
- `ZV-E10M2` 1.02 (`xml3x2_zv10m2`, 8 `libmpr.so` patches)

All 128 patch sites and `libmpr.so` SHA-256 digests were verified byte-for-byte against all 16 unpacked firmwares.
The 9 added targets (`ILCE-1`, `ILCE-1M2`, `ILCE-7CR`, `ILCE-9M3`, `ILME-FX2`, `ILME-FX30`, `ILME-FX3A`, `ILME-FX6`, `ZV-E10M2`) were verified with offline Unicorn ARM64 emulation (16:9 passthrough, 3:2 rewrite, non-4K passthrough, `b.eq` -> `b.hs` level branch) and `R_AARCH64_ABS64`-only `.rela.dyn` caves with 0 ADRP references.

## Status

**Emulated only** — not yet run on a physical camera via ALPK.

## Source

[`src/xml3x2_cave.S`](src/xml3x2_cave.S) documents the parameterized 84-byte (21-instruction) AArch64 trampoline, and [`src/verify_and_build.py`](src/verify_and_build.py) encodes every instruction from scratch (`adrp`, `ldr`, `b`, plus the `b.eq -> b.hs` AVC level change and `ldrh -> b cave_va` hook) and verifies byte-for-byte equality, guards, and apply→putback SHA-256 identity across all 16/16 `libmpr.so` targets.

```sh
python3 extensions/maximapple.xml3x2/src/verify_and_build.py --verify
python3 extensions/maximapple.xml3x2/src/verify_and_build.py --fw-root <path-to-unpacked-firmwares> --verify
```

### Sidecar field note

Stock `libmpr.so` contains no `"3:2"` string; the stub overrides width/height and sets the `[x29, #0x78]` flag to `0`. Verify Recover Image Database behavior on physical hardware before relying on long-term sidecar edits.

## Not known / Limits

- Status labels reflect actual testing: targets marked `emulated` are **offline-emulated / statically checked only** and have not been run on physical camera hardware.
- Behavior across firmware versions other than the pinned target versions is unknown.

## Credits

Built for the [Arcane Lantern Patch Kit](https://github.com/ArcaneLantern/arcane-lantern-patch-kit) and the [Arcane Lantern](https://github.com/ArcaneLantern) camera research community.
