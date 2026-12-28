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

## Regenerate

```bash
python src/gen_hbr2_alpk.py /path/to/fw_root catalogue/cameras extensions/maximapple.hbr2
```
