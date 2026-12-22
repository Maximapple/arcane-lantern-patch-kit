# Open Gate 300 Mbps Remaining-Time Fix (`maximapple.og-remaintime-300m`)

> **Status: OFFLINE-EMULATED ONLY — not yet tested on physical hardware.**

Scopes the main-video `GetVideoBitrate` call inside `MovieRemain::CalcRecordableTime` (`+0x68`) to return `300,000` kbps strictly for the 11 bumped `23.98p`/`25p` 300 Mbps Open Gate / HBR profiles (`[3, 4, 102501, 102600, 102409, 102410, 102607, 101901, 102000, 101609, 101702]`). Leaves the global `GetVideoBitrate` table and all other callers untouched.

- **Coverage:** **11 / 16** bodies (6 from Wave 26F + 5 added in Wave 28B).
- **Pairing cautions:**
  - Never enable with `--rate100` or stock unpatched bitrate profiles.
  - On `ILCE-7M4 6.02`, cave `0x2e9e44..0x2e9ea8` is mutually exclusive with `og35k_mpr_av_a7iv_v1`.
  - On `ILCE-6700 2.00`, enable **only** with `hbr_a6700_v1` (300 Mbps subset); **never** enable with `ogfile57r260_a6700_v1` (260 Mbps).
  - On `ILCE-7RM5 4.00`, enable **only** with `hbr_a7r5_v1` (300 Mbps 23.98p/25p subset).
  - On `ZV-E1`, `ILCE-7SM3`, `ILME-FX3`, `ILME-FX3A`, `ILCE-6700`, `ILCE-7RM5`, and `ZV-E10M2` HBR configs, the separate 200 Mbps tier and extra 29.97p 300 Mbps profiles are intentionally out of scope for this 11-profile stub.
