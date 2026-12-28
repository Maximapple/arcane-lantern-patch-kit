# Disable Card Speed Check (`maximapple.cardspeed-off`)

> **OFFLINE-EMULATED ONLY — not yet tested on physical hardware.**

Bypasses Sony's media transfer-rate inhibit checks inside `libmpr.so`
(`RateCheck::GetMediaTransferRateInh`) so high-bitrate codecs and frame rates
do not refuse slower SD / CFexpress cards.

## How addresses and bytes were found

For each target firmware's `libmpr.so` (first executable segment, file offset equals virtual address):

1. Located the string/symbol `RateCheck::GetMediaTransferRateInh` and its preceding
   2-instruction-tail compare helper (`helper_va = fn_va - 0x20`).
2. Verified the switch table (`cases 1..6`) where:
   - **Site 1** (`str w0, [x19]`, `600200b9`) writes `0x800` / `0x1000` (baseline Class 10 / V30 checks).
   - **Site 2** (`str w0, [x19]`, `600200b9`) writes `0x2000` / `0x4000` / `0x8000` (V60 / V90 / VPG checks).
   - Invalid setting fallback (`mov w0, #0x400; str w0, [x19]`) is left untouched.
3. Guarded the `libmpr.so` ELF header (`0x0..0x10`) and all non-overlapping byte slices
   of the compare helper and `GetMediaTransferRateInh` around Site 1 and Site 2.
4. Verified stock vs `scope=high-speed` vs `scope=all` behavior under Unicorn AArch64 emulation
   across all 16 targets (`ILME-FX2@1.01`, `ILCE-7CM2@2.01`, `ILCE-7M4@6.02`, `ILCE-7SM3@5.01`,
   `ZV-E1@2.02`, `ILCE-7RM5@4.00`, `ILCE-6700@2.00`, `ILME-FX3@7.02`, `ILME-FX30@6.01`,
   `ZV-E10M2@1.02`, `ILCE-1@4.00`, `ILCE-1M2@4.00`, `ILCE-7CR@2.01`, `ILCE-9M3@4.00`,
   `ILME-FX3A@2.02`, `ILME-FX6@6.02`).

## Options

- `scope` (`all` default, or `high-speed`): `all` NOPs both Site 1 and Site 2 (`1f2003d5`);
  `high-speed` NOPs Site 2 only.

## Build reference

See [`src/cardspeed_nop.S`](src/cardspeed_nop.S) for the AArch64 encoding (`str w0, [x19]` -> `nop`).
