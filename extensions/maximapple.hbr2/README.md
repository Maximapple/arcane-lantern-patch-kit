# High Bitrate v2 (`maximapple.hbr2`)

**Status: UNTESTED ON HARDWARE (byte-verified against stock `av-cam.bin` across 15/16 bodies).**

Data-only extension (`space: "avcam"`, Core API 4) raising 33 high-tier 4K Long-GOP profiles (including 50p/60p) to:
- `hevc_380`: 6 profiles (`0xb7`, Level 6.1)
- `hevc_240`: 11 profiles (`0xb7`, Level 6.1)
- `avc_450`: 6 profiles (`0x3d`, Level 6.1)
- `avc_300`: 10 profiles (`0x3d`, Level 6.1)

> **Card requirement & stacking note:** Use a V60/V90 SD card for sustained 240-450 Mbps writes. Because `alext/1` `write` records hold fixed `old` bytes, these targets match **stock 16:9** `av-cam.bin` level bytes. `ILME-FX6 6.02` is excluded because its cinema encoder uses a different descriptor table layout.

| Body | Descriptor stride | Profiles (H380/H240/A450/A300) | `av-cam.bin` SHA-256 |
|---|---|---|---|
| ILCE-1 4.00 | `0x90` | 33 (6/11/6/10) | `65410548fce4...` |
| ILCE-1M2 4.00 | `0x90` | 33 (6/11/6/10) | `09d37ff3bfae...` |
| ILCE-6700 2.00 | `0x90` | 33 (6/11/6/10) | `d31bdf03e736...` |
| ILCE-7CM2 2.01 | `0x90` | 33 (6/11/6/10) | `90343f5f2edc...` |
| ILCE-7CR 2.01 | `0x90` | 33 (6/11/6/10) | `f14f6f89f6ee...` |
| ILCE-7M4 6.02 | `0x90` | 33 (6/11/6/10) | `d70ea2d700bc...` |
| ILCE-7RM5 4.00 | `0x90` | 33 (6/11/6/10) | `640740f3bbd7...` |
| ILCE-7SM3 5.01 | `0x90` | 33 (6/11/6/10) | `27b7ab03f0b7...` |
| ILCE-9M3 4.00 | `0x90` | 33 (6/11/6/10) | `a0b15e2573ef...` |
| ILME-FX2 1.01 | `0x90` | 33 (6/11/6/10) | `93fc40d6e8f1...` |
| ILME-FX30 6.01 | `0x90` | 33 (6/11/6/10) | `35a17d2db013...` |
| ILME-FX3 7.02 | `0x90` | 33 (6/11/6/10) | `0cb7e03a59b4...` |
| ILME-FX3A 2.02 | `0x90` | 33 (6/11/6/10) | `0cb7e03a59b4...` |
| ZV-E10M2 1.02 | `0x88` | 33 (6/11/6/10) | `e5c82df3a5f4...` |
| ZV-E1 2.02 | `0x88` | 33 (6/11/6/10) | `36b49addab28...` |

## Why `ILME-FX6 6.02` Is Excluded

Inspection of `ILME-FX6 6.02` `av-cam.bin` (`0xc570f8` bytes) shows it does not match the 33-profile consumer layout targeted by `maximapple.hbr2`:

- **Zero high-tier HEVC 4K Long-GOP profiles:** `c90 = 0x5010102` contains only 15 `3840x2160` profiles at 38 Mbps (`codec = 0x13`, `k = 810000..810309`, `lvl = 0x99`), which are proxy/streaming tiers (no `hevc_380` or `hevc_240`).
- **Cinema AVC Long-GOP descriptor/count mismatch:** `ILME-FX6 6.02` uses `codec = 0x05` (with `d4 = 0x78` on half of the descriptors, not `codec = 0x04` / `d4 = 0`) and has 19 main `3840x2160` AVC Long-GOP profiles (plus `k = 102`, `199999`, `205242..205243`): 4 × 199 Mbps (`k = 109500..109503`, vs 6 on consumer bodies), 3 × 150 Mbps (`k = 110200..110202`), 6 × 139 Mbps (`k = 109700..109703, 110000..110001`), and 5 × 97 Mbps (`k = 110400..110403, 110600`). Its 25 `4096x2160` profiles are 20 XAVC-I Intra entries (`a_mbps = 0` at `+0xb0`) and 5 proxy 50 Mbps entries (`codec = 0x11`).
- **No stock Level 6.1 (`0x3d`) AVC profiles:** `ILME-FX6 6.02` 4K AVC level bytes (`+0xa7`) are only `0x33` (46 entries) and `0x34` (37 entries).
- **Loader note:** `loader/core/policy.h` currently marks `avcam` read-only on Core API 4; all 15 consumer targets remain `status: "test"` (byte-verified offline only, not yet run on a camera).

## Regenerate

```bash
python src/gen_hbr2_alpk.py /path/to/fw_root catalogue/cameras extensions/maximapple.hbr2
```
