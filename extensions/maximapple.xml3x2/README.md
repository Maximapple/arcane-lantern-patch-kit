# Scoped 3:2 XML Sidecar (`maximapple.xml3x2`)

Patches `libmpr.so` with a scoped NRT XML sidecar code cave (dead `.rela.dyn` tail) and hook to emit accurate 3:2 metadata and Long-GOP XAVC S AVC level for open-gate recordings.

## Why `alext/1` (not `alcat/1`)

All 8 patches per body target `libmpr.so`. `catalogue/tools/records.py` restricts `alcat/1` features to `appFw.so`, while `alext/1` accepts any mapped library in `space: "app"` (matching `maximapple.wifi-5ghz-unlock`).

> **Note:** The current start-up loader (`loader/core/algate.c`) resolves and writes `appFw.so` and its slots only. This extension passes `alext check` and `alext build --route ram` and is ready for loader support of non-`appFw.so` mapped libraries (or USB kit application).

## Covered bodies (7, offline-emulated only)

- `ILCE-6700` 2.00 (`xml3x2_a6700`, 8 `libmpr.so` patches)
- `ILCE-7CM2` 2.01 (`xml3x2_c2`, 8 `libmpr.so` patches)
- `ILCE-7M4` 6.02 (`xml3x2_a7iv`, 8 `libmpr.so` patches)
- `ILCE-7RM5` 4.00 (`xml3x2_a7r5`, 8 `libmpr.so` patches)
- `ILCE-7SM3` 5.01 (`xml3x2_s3`, 8 `libmpr.so` patches)
- `ILME-FX3` 7.02 (`xml3x2_fx3`, 8 `libmpr.so` patches)
- `ZV-E1` 2.02 (`xml3x2_zv`, 8 `libmpr.so` patches)

All 56 patch sites and `libmpr.so` SHA-256 digests were verified byte-for-byte against the unpacked firmwares. None of the targets share a `libmpr.so` SHA-256 with the other 9 BIONZ XR bodies.

## Status

**Emulated only** — not yet run on a physical camera via ALPK.
