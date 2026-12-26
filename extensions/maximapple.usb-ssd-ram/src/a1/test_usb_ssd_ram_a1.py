#!/usr/bin/env python3
"""Host-runnable Stage-45+ unit & 7-scenario mock-/proc/<pid>/mem recovery tests
for ILCE-1 4.00 usb_ssd_ram (maximapple.usb-ssd-ram v1.1.0).

Status: OFFLINE-EMULATED ONLY — not yet tested on physical hardware.
Host Unit-Tested Only (no camera attached; zero flash/block writes).
"""
from __future__ import annotations

import hashlib
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
DAEMON_C = HERE / "usb_ssd_ram_daemon.c"
LOADER_C = HERE / "usb_ssd_ram_loader.c"
TARGET_H = HERE / "usb_ssd_target.h"


def _daemon_src() -> str:
    return DAEMON_C.read_text(encoding="utf8")


def _extract_between(src: str, start_marker: str, end_marker: str) -> str:
    s = src.index(start_marker)
    e = src.index(end_marker, s)
    return src[s:e]


def _extract_c_stage45_block() -> str:
    return _extract_between(
        _daemon_src(),
        "/* ======================== Stage 45 State & Recovery Classification ======================== */",
        "/* ======================== End Stage 45 Classification ======================== */",
    )


def _extract_c_patch_types_and_table() -> str:
    src = _daemon_src()
    m1 = re.search(
        r"(struct scsi_patch_entry \{.*?\};\s*.*?struct scsi_patch_backup \{.*?\};)",
        src,
        re.S,
    )
    m2 = re.search(r"(static const struct scsi_patch_entry g_patches\[5\] = \{.*?\};)", src, re.S)
    assert m1 and m2, "could not extract scsi_patch structs/table"
    return m1.group(1) + "\n\n" + m2.group(1)


def _extract_c_mem_helpers() -> str:
    src = _daemon_src()
    m = re.search(
        r"(static int mem_rd\(int fd.*?)static int find_im_pid",
        src,
        re.S,
    )
    assert m, "could not extract mem helpers"
    return m.group(1)


def _extract_c_patch_and_restore() -> str:
    src = _daemon_src()
    m = re.search(
        r"(static int restore_slot_from_scsi_in_ram\(int im_pid.*?)(\n/\* ======================== Read-Only Sysfs)",
        src,
        re.S,
    )
    assert m, "could not extract restore/patch functions"
    return m.group(1)


def _compile_and_run_c(harness: str, tag: str) -> subprocess.CompletedProcess[str]:
    with tempfile.TemporaryDirectory() as td:
        tdir = Path(td)
        c_path = tdir / f"{tag}.c"
        bin_path = tdir / tag
        c_path.write_text(harness, encoding="utf8")
        cc = shutil.which("cc")
        cmd = [cc] if cc else [sys.executable, "-m", "ziglang", "cc"]
        subprocess.run(
            cmd + ["-std=gnu11", "-Wall", "-Wextra", "-Werror", "-I", str(HERE), str(c_path), "-o", str(bin_path)],
            check=True,
        )
        return subprocess.run([str(bin_path)], check=True, capture_output=True, text=True)


def test_a1_source_safety_and_stage45_invariants() -> None:
    dsrc = _daemon_src()
    tsrc = TARGET_H.read_text(encoding="utf8")
    # Preserve ILCE-1 4.00 dual-slot verified offsets
    assert '#define TARGET_LABEL                   "A1 4.00"' in tsrc
    assert '#define TARGET_DAEMON_NAME             "a1_usb_ssd_ram"' in tsrc
    assert "#define TARGET_MEDIA_ID                0x1010u" in tsrc
    assert "#define TARGET_SLOT1_ID                0x1000u" in tsrc
    assert '#define TARGET_SLOT_FALLBACK           "/nondev/rm2"' in tsrc
    assert "#define TARGET_REQUIRE_DISTINCT_SLOT1  1" in tsrc
    assert "#define MCFG_SINGLETON_PTR_OFF         0x0001c498ULL" in tsrc
    assert "#define MCMN_DEVINFO_PTR_OFF           0x00072540ULL" in tsrc
    assert "#define MCMN_DEVINFO_CNT_OFF           0x0007252cULL" in tsrc
    assert "#define MCMN_FN_SCSI_OPEN_OFF          0x0003e558ULL" in tsrc
    assert "#define MCMN_FN_RM_OPEN_OFF            0x0003ba78ULL" in tsrc
    assert "#define MCMN_PATCH_ADRP_OFF            0x0003e5c4ULL" in tsrc
    assert "#define MCMN_PATCH_ADD_OFF             0x0003e5d0ULL" in tsrc
    assert "#define MCMN_PATCH_XFER_OFF            0x0003e758ULL" in tsrc
    assert "#define MCMN_PATCH_SPD_OFF             0x0003e768ULL" in tsrc
    assert "#define MCMN_PATCH_TYPE_OFF            0x0003e790ULL" in tsrc
    # Forbidden paths / broad kill must remain absent from executable code (strip comments)
    dcode = re.sub(r"/\*.*?\*/", "", dsrc, flags=re.S)
    dcode = re.sub(r"//.*", "", dcode)
    assert 'open("/dev/mem"' not in dcode
    assert 'open("/proc/udm' not in dcode
    assert "SIGKILL" not in dcode
    assert "system(" not in dcode
    assert "popen(" not in dcode
    # Stage-45+ required markers
    for tok in (
        "STARTING_STATE:",
        "SSD_IDENTITY:",
        "CHECKPOINT:",
        "fsync(fileno(stderr))",
        "END_REASON:",
        "RECOVERY_RAM:",
        "RECOVERY_USB:",
        "RECOVERY_STATUS:",
        "EXIT_CODE:",
        "REFUSED_NON_STOCK_START",
        "SSD_IDENTITY_CHANGED",
        "OUTCOME: USB_SSD_RAM_ARMED",
    ):
        assert tok in dsrc, f"missing Stage-45+ token in daemon: {tok}"


def test_a1_loader_outcome_separation() -> None:
    lsrc = LOADER_C.read_text(encoding="utf8")
    assert "OUTCOME: USB_SSD_DAEMON_STARTED" in lsrc
    assert "OUTCOME: USB_SSD_RAM_ARMED" not in lsrc
    assert "EINTR_NEG" in lsrc
    assert "sys_read" in lsrc and "sys_write" in lsrc


def test_a1_stage45_classification_and_identity_real_c() -> None:
    stage45_block = _extract_c_stage45_block()
    harness = f"""
#include <assert.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>

{stage45_block}

int main(void) {{
    assert(strcmp(start_state_name(START_VERIFIED_STOCK), "VERIFIED_STOCK") == 0);
    assert(strcmp(start_state_name(START_PRE_MODIFIED_FULL), "PRE_MODIFIED_FULL") == 0);
    assert(strcmp(start_state_name(START_PRE_MODIFIED_PARTIAL), "PRE_MODIFIED_PARTIAL") == 0);
    assert(strcmp(start_state_name(START_UNEXPECTED), "UNEXPECTED") == 0);
    assert(classify_starting_state(1, 0, 5, 0, 5) == START_VERIFIED_STOCK);
    assert(classify_starting_state(0, 1, 0, 5, 5) == START_PRE_MODIFIED_FULL);
    assert(classify_starting_state(1, 0, 3, 2, 5) == START_PRE_MODIFIED_PARTIAL);
    assert(classify_starting_state(0, 1, 2, 3, 5) == START_PRE_MODIFIED_PARTIAL);
    assert(classify_starting_state(0, 0, 5, 0, 5) == START_UNEXPECTED);
    assert(classify_starting_state(1, 0, 4, 0, 5) == START_UNEXPECTED);

    assert(strcmp(classify_ram_recovery(0, RESTORE_NOTHING_TO_RESTORE), "Nothing to restore") == 0);
    assert(strcmp(classify_ram_recovery(1, RESTORE_VERIFIED), "Verified") == 0);
    assert(strcmp(classify_ram_recovery(1, RESTORE_UNKNOWN_EXTERNAL), "Unknown") == 0);
    assert(strcmp(classify_ram_recovery(1, -1), "Failed") == 0);

    assert(strcmp(classify_usb_recovery(0, 0), "Nothing to restore") == 0);
    assert(strcmp(classify_usb_recovery(1, 0), "Verified") == 0);
    assert(strcmp(classify_usb_recovery(1, -1), "Failed") == 0);

    assert(strcmp(combine_recovery_status("Verified", "Failed"), "Failed") == 0);
    assert(strcmp(combine_recovery_status("Unknown", "Verified"), "Unknown") == 0);
    assert(strcmp(combine_recovery_status("Verified", "Nothing to restore"), "Verified") == 0);
    assert(strcmp(combine_recovery_status("Nothing to restore", "Nothing to restore"), "Nothing to restore") == 0);

    assert(compute_final_exit_code(0, "Verified") == 0);
    assert(compute_final_exit_code(0, "Nothing to restore") == 0);
    assert(compute_final_exit_code(0, "Failed") == 5);
    assert(compute_final_exit_code(0, "Unknown") == 6);
    assert(compute_final_exit_code(4, "Failed") == 4);

    struct ssd_identity a = {{ 500107862016ULL, 2048ULL, 0x12345678u, "Samsung", "PSSD T7", "../../devices/usb1/sda", "gpt_p1" }};
    struct ssd_identity b = a;
    char reason[32];
    assert(ssd_identity_matches(&a, &b, reason, sizeof(reason)) == 1);
    b.vol_serial ^= 1u;
    assert(ssd_identity_matches(&a, &b, reason, sizeof(reason)) == 0);
    assert(strcmp(reason, "vol_serial") == 0);
    b = a; b.size_bytes += 512ULL;
    assert(ssd_identity_matches(&a, &b, reason, sizeof(reason)) == 0);
    assert(strcmp(reason, "size_bytes") == 0);
    b = a; strcpy(b.sysfs_devpath, "../../devices/usb2/sda");
    assert(ssd_identity_matches(&a, &b, reason, sizeof(reason)) == 0);
    assert(strcmp(reason, "sysfs_devpath") == 0);

    printf("STAGE45_CLASSIFY_OK\\n");
    return 0;
}}
"""
    r = _compile_and_run_c(harness, "a1_stage45_classify")
    assert "STAGE45_CLASSIFY_OK" in r.stdout


def test_a1_recovery_scenarios_real_c_mock_mem() -> None:
    """7-scenario host-compiled C test running real patch/restore against mock /proc/<pid>/mem."""
    types_and_tbl = _extract_c_patch_types_and_table()
    stage45_block = _extract_c_stage45_block()
    mem_helpers = _extract_c_mem_helpers()
    patch_restore = _extract_c_patch_and_restore()

    harness = f"""
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <stdarg.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>

#include "usb_ssd_target.h"

#define MOCK_TARGET_PATH TARGET_SLOT_FALLBACK

static ssize_t raw_pread(int fd, void *buf, size_t n, off_t off) {{ return pread(fd, buf, n, off); }}
static ssize_t raw_pwrite(int fd, const void *buf, size_t n, off_t off) {{ return pwrite(fd, buf, n, off); }}
static int raw_close(int fd) {{ return close(fd); }}

static void log_msg(const char *fmt, ...) {{
    (void)fmt;
}}

{types_and_tbl}
{stage45_block}

static const int MOCK_PID = 4242;
static const uint64_t MOCK_BASE = 0x10000ULL;
static int g_mock_fd = -1;
static uint64_t g_mock_size = 0;
static int g_fail_open_errno = 0;
static int g_fail_pwrite_on_call = 0;
static int g_fail_pwrite_errno = EIO;
static int g_pwrite_calls = 0;
static uint64_t g_write_events = 0;

static void mock_reset_faults(void) {{
    g_fail_open_errno = 0;
    g_fail_pwrite_on_call = 0;
    g_fail_pwrite_errno = EIO;
    g_pwrite_calls = 0;
    g_write_events = 0;
}}

static int mock_open(const char *path, int flags) {{
    (void)flags;
    if (!path || strstr(path, "/proc/4242/mem") == NULL) {{
        errno = ENOENT;
        return -1;
    }}
    if (g_fail_open_errno != 0) {{
        errno = g_fail_open_errno;
        return -1;
    }}
    return g_mock_fd;
}}

static int mock_close(int fd) {{
    if (fd == g_mock_fd) return 0;
    return raw_close(fd);
}}

static ssize_t mock_pread(int fd, void *buf, size_t n, off_t off) {{
    if (fd != g_mock_fd) return raw_pread(fd, buf, n, off);
    if ((uint64_t)off < MOCK_BASE) {{ errno = EIO; return -1; }}
    uint64_t rel = (uint64_t)off - MOCK_BASE;
    if (rel > g_mock_size || n > g_mock_size - rel) {{ errno = EIO; return -1; }}
    return raw_pread(fd, buf, n, (off_t)rel);
}}

static ssize_t mock_pwrite(int fd, const void *buf, size_t n, off_t off) {{
    if (fd != g_mock_fd) return raw_pwrite(fd, buf, n, off);
    g_pwrite_calls++;
    if (g_fail_pwrite_on_call > 0 && g_pwrite_calls == g_fail_pwrite_on_call) {{
        errno = g_fail_pwrite_errno;
        return -1;
    }}
    if ((uint64_t)off < MOCK_BASE) {{ errno = EIO; return -1; }}
    uint64_t rel = (uint64_t)off - MOCK_BASE;
    if (rel > g_mock_size || n > g_mock_size - rel) {{ errno = EIO; return -1; }}
    g_write_events++;
    return raw_pwrite(fd, buf, n, (off_t)rel);
}}

#define open mock_open
#define close mock_close
#define pread mock_pread
#define pwrite mock_pwrite

{mem_helpers}
{patch_restore}

#undef open
#undef close
#undef pread
#undef pwrite

struct mock_layout {{
    uint64_t mcmn_base;
    uint64_t devinfo_arr_va;
    uint64_t devinfo_open_va;
    uint64_t target_str_va;
    uint64_t fn_rm_open_va;
    uint64_t fn_scsi_open_va;
    uint64_t total_size;
}};

static uint64_t compute_mcmn_span(void) {{
    uint64_t m = 0;
    uint64_t cands[] = {{
        MCMN_DEVINFO_PTR_OFF + 8ULL,
        MCMN_DEVINFO_CNT_OFF + 4ULL,
        MCMN_FN_SCSI_OPEN_OFF + 4ULL,
        MCMN_FN_RM_OPEN_OFF + 4ULL,
        MCMN_PATCH_ADRP_OFF + 4ULL,
        MCMN_PATCH_ADD_OFF + 4ULL,
        MCMN_PATCH_XFER_OFF + 4ULL,
        MCMN_PATCH_SPD_OFF + 4ULL,
        MCMN_PATCH_TYPE_OFF + 4ULL,
    }};
    for (size_t i = 0; i < sizeof(cands) / sizeof(cands[0]); i++) {{
        if (cands[i] > m) m = cands[i];
    }}
    return (m + 0x10000ULL) & ~0xFFFULL;
}}

static void ind_write(uint64_t va, const void *buf, size_t n) {{
    if (raw_pwrite(g_mock_fd, buf, n, (off_t)(va - MOCK_BASE)) != (ssize_t)n) exit(2);
}}
static void ind_read(uint64_t va, void *buf, size_t n) {{
    if (raw_pread(g_mock_fd, buf, n, (off_t)(va - MOCK_BASE)) != (ssize_t)n) exit(2);
}}
static uint32_t ind_rd32(uint64_t va) {{ uint32_t v = 0; ind_read(va, &v, 4); return v; }}
static uint64_t ind_rd64(uint64_t va) {{ uint64_t v = 0; ind_read(va, &v, 8); return v; }}
static void ind_wr32(uint64_t va, uint32_t v) {{ ind_write(va, &v, 4); }}
static void ind_wr64(uint64_t va, uint64_t v) {{ ind_write(va, &v, 8); }}

static void reset_stock_image(const struct mock_layout *lay) {{
    uint8_t zero[4096];
    memset(zero, 0, sizeof(zero));
    for (uint64_t off = 0; off < lay->total_size; off += sizeof(zero)) {{
        size_t chunk = (lay->total_size - off < sizeof(zero)) ? (size_t)(lay->total_size - off) : sizeof(zero);
        (void)raw_pwrite(g_mock_fd, zero, chunk, (off_t)off);
    }}
    ind_wr64(lay->mcmn_base + MCMN_DEVINFO_PTR_OFF, lay->devinfo_arr_va);
    ind_wr32(lay->mcmn_base + MCMN_DEVINFO_CNT_OFF, 1u);
    ind_wr64(lay->devinfo_arr_va + 0x00ULL, lay->target_str_va);
    ind_wr64(lay->devinfo_open_va, lay->fn_rm_open_va);
    ind_write(lay->target_str_va, MOCK_TARGET_PATH, strlen(MOCK_TARGET_PATH) + 1u);
    for (int i = 0; i < 5; i++) ind_wr32(lay->mcmn_base + g_patches[i].off, g_patches[i].orig);
    mock_reset_faults();
}}

static int count_sites_matching(const struct mock_layout *lay, int want_repl) {{
    int n = 0;
    if (ind_rd64(lay->devinfo_open_va) == (want_repl ? lay->fn_scsi_open_va : lay->fn_rm_open_va)) n++;
    for (int i = 0; i < 5; i++) {{
        if (ind_rd32(lay->mcmn_base + g_patches[i].off) == (want_repl ? g_patches[i].repl : g_patches[i].orig)) n++;
    }}
    return n;
}}

static int ram_touched_of(const struct scsi_patch_backup *bk) {{
    if (bk->active || bk->devinfo_flipped) return 1;
    for (int i = 0; i < 5; i++) if (bk->word_patched[i]) return 1;
    return 0;
}}

static int g_fail = 0;
static void report_row(const char *scen, int ok) {{
    printf("| %s | %s |\\n", scen, ok ? "PASS" : "FAIL");
    if (!ok) g_fail++;
}}

int main(void) {{
    char tmpl[] = "/tmp/a1_usb_ssd_mock_XXXXXX";
    g_mock_fd = mkstemp(tmpl);
    if (g_mock_fd < 0) return 2;
    (void)unlink(tmpl);

    uint64_t span = compute_mcmn_span();
    struct mock_layout lay = {{
        .mcmn_base = MOCK_BASE,
        .devinfo_arr_va = MOCK_BASE + span + 0x1000ULL,
        .devinfo_open_va = MOCK_BASE + span + 0x1018ULL,
        .target_str_va = MOCK_BASE + span + 0x2000ULL,
        .fn_rm_open_va = MOCK_BASE + MCMN_FN_RM_OPEN_OFF,
        .fn_scsi_open_va = MOCK_BASE + MCMN_FN_SCSI_OPEN_OFF,
        .total_size = span + 0x3000ULL,
    }};
    g_mock_size = lay.total_size;
    if (ftruncate(g_mock_fd, (off_t)g_mock_size) != 0) return 2;

    /* Silence unused-helper warnings under -Werror. */
    reset_stock_image(&lay);
    uint16_t dummy16 = 0;
    if (mem_rd16(g_mock_fd, lay.mcmn_base + MCMN_DEVINFO_CNT_OFF, &dummy16) != 0 || dummy16 != 1u) return 2;
    if (ssd_identity_matches(NULL, NULL, NULL, 0) != 0) return 2;

    /* 1. stock_full_patch_verified_restore */
    {{
        reset_stock_image(&lay);
        struct scsi_patch_backup bk;
        enum start_state_kind st = START_UNEXPECTED;
        int pr = patch_slot_to_scsi_in_ram(g_mock_fd, lay.mcmn_base, MOCK_TARGET_PATH, &bk, &st);
        int mod_sites = count_sites_matching(&lay, 1);
        int rrc = restore_slot_from_scsi_in_ram(MOCK_PID, &bk);
        const char *rst = combine_recovery_status(classify_ram_recovery(1, rrc), classify_usb_recovery(0, 0));
        report_row("stock_full_patch_verified_restore",
                   st == START_VERIFIED_STOCK && pr == 0 && mod_sites == 6 &&
                   rrc == RESTORE_VERIFIED && count_sites_matching(&lay, 0) == 6 &&
                   strcmp(rst, "Verified") == 0 && compute_final_exit_code(0, rst) == 0);
    }}

    /* 2. pre_modified_full_refused */
    {{
        reset_stock_image(&lay);
        ind_wr64(lay.devinfo_open_va, lay.fn_scsi_open_va);
        for (int i = 0; i < 5; i++) ind_wr32(lay.mcmn_base + g_patches[i].off, g_patches[i].repl);
        mock_reset_faults();
        struct scsi_patch_backup bk;
        enum start_state_kind st = START_UNEXPECTED;
        int pr = patch_slot_to_scsi_in_ram(g_mock_fd, lay.mcmn_base, MOCK_TARGET_PATH, &bk, &st);
        int touched = ram_touched_of(&bk);
        int rrc = touched ? restore_slot_from_scsi_in_ram(MOCK_PID, &bk) : RESTORE_NOTHING_TO_RESTORE;
        const char *rst = classify_ram_recovery(touched, rrc);
        report_row("pre_modified_full_refused",
                   st == START_PRE_MODIFIED_FULL && pr == -14 && g_write_events == 0 &&
                   count_sites_matching(&lay, 1) == 6 &&
                   strcmp(rst, "Nothing to restore") == 0 && compute_final_exit_code(4, rst) == 4);
    }}

    /* 3. pre_modified_partial_refused */
    {{
        reset_stock_image(&lay);
        ind_wr32(lay.mcmn_base + g_patches[0].off, g_patches[0].repl);
        ind_wr32(lay.mcmn_base + g_patches[3].off, g_patches[3].repl);
        mock_reset_faults();
        struct scsi_patch_backup bk;
        enum start_state_kind st = START_UNEXPECTED;
        int pr = patch_slot_to_scsi_in_ram(g_mock_fd, lay.mcmn_base, MOCK_TARGET_PATH, &bk, &st);
        int touched = ram_touched_of(&bk);
        int rrc = touched ? restore_slot_from_scsi_in_ram(MOCK_PID, &bk) : RESTORE_NOTHING_TO_RESTORE;
        const char *rst = classify_ram_recovery(touched, rrc);
        report_row("pre_modified_partial_refused",
                   st == START_PRE_MODIFIED_PARTIAL && pr == -13 && g_write_events == 0 &&
                   ind_rd32(lay.mcmn_base + g_patches[0].off) == g_patches[0].repl &&
                   ind_rd32(lay.mcmn_base + g_patches[3].off) == g_patches[3].repl &&
                   ind_rd64(lay.devinfo_open_va) == lay.fn_rm_open_va &&
                   strcmp(rst, "Nothing to restore") == 0 && compute_final_exit_code(4, rst) == 4);
    }}

    /* 4. mid_patch_write_fail_rollback */
    {{
        reset_stock_image(&lay);
        g_fail_pwrite_on_call = 3;
        g_fail_pwrite_errno = EIO;
        struct scsi_patch_backup bk;
        enum start_state_kind st = START_UNEXPECTED;
        int pr = patch_slot_to_scsi_in_ram(g_mock_fd, lay.mcmn_base, MOCK_TARGET_PATH, &bk, &st);
        g_fail_pwrite_on_call = 0;
        int rrc = restore_slot_from_scsi_in_ram(MOCK_PID, &bk);
        const char *rst = classify_ram_recovery(1, rrc);
        report_row("mid_patch_write_fail_rollback",
                   pr == -9 && bk.devinfo_flipped == 0 && rrc == RESTORE_VERIFIED &&
                   count_sites_matching(&lay, 0) == 6 &&
                   strcmp(rst, "Verified") == 0 && compute_final_exit_code(4, rst) == 4);
    }}

    /* 5. restore_open_fail_reports_failed */
    {{
        reset_stock_image(&lay);
        struct scsi_patch_backup bk;
        enum start_state_kind st = START_UNEXPECTED;
        int pr = patch_slot_to_scsi_in_ram(g_mock_fd, lay.mcmn_base, MOCK_TARGET_PATH, &bk, &st);
        g_fail_open_errno = EACCES;
        int rrc = restore_slot_from_scsi_in_ram(MOCK_PID, &bk);
        g_fail_open_errno = 0;
        const char *rst = classify_ram_recovery(1, rrc);
        report_row("restore_open_fail_reports_failed",
                   pr == 0 && rrc == -1 && strcmp(rst, "Failed") == 0 &&
                   compute_final_exit_code(0, rst) == 5 && count_sites_matching(&lay, 1) == 6);
    }}

    /* 6. external_overwrite_reports_unknown */
    {{
        reset_stock_image(&lay);
        struct scsi_patch_backup bk;
        enum start_state_kind st = START_UNEXPECTED;
        int pr = patch_slot_to_scsi_in_ram(g_mock_fd, lay.mcmn_base, MOCK_TARGET_PATH, &bk, &st);
        ind_wr32(lay.mcmn_base + g_patches[2].off, 0xDEADBEEFu);
        int rrc = restore_slot_from_scsi_in_ram(MOCK_PID, &bk);
        const char *rst = classify_ram_recovery(1, rrc);
        report_row("external_overwrite_reports_unknown",
                   pr == 0 && rrc == RESTORE_UNKNOWN_EXTERNAL && strcmp(rst, "Unknown") == 0 &&
                   compute_final_exit_code(0, rst) == 6 &&
                   ind_rd32(lay.mcmn_base + g_patches[2].off) == 0xDEADBEEFu &&
                   ind_rd64(lay.devinfo_open_va) == lay.fn_rm_open_va);
    }}

    /* 7. truncated_or_missing_operator_log */
    {{
        int ok = (
            strcmp(assess_operator_log_report(NULL), "Unknown") == 0 &&
            strcmp(assess_operator_log_report(""), "Unknown") == 0 &&
            strcmp(assess_operator_log_report("CHECKPOINT: PRE_USB_HOST (switching)\\n"), "Unknown") == 0 &&
            strcmp(assess_operator_log_report("CHECKPOINT: PRE_USB_HOST (s)\\nCHECKPOINT: PRE_RAM_PATCH (p)\\n"), "Unknown") == 0 &&
            strcmp(assess_operator_log_report("CHECKPOINT: PRE_USB_HOST (s)\\nCHECKPOINT: POST_RAM_PATCH (ok)\\n"), "Unknown") == 0 &&
            strcmp(assess_operator_log_report("CHECKPOINT: PRE_USB_HOST (s)\\nRECOVERY_STATUS: Verified\\nCHECKPOINT: POST_RECOVERY (Verified)\\n"), "Unknown") == 0 &&
            strcmp(assess_operator_log_report("CHECKPOINT: PRE_USB_HOST (s)\\nRECOVERY_STATUS: Verified\\nEXIT_CODE: 0\\nCHECKPOINT: POST_RECOVERY (Verified)\\n"), "Verified") == 0 &&
            strcmp(assess_operator_log_report("CHECKPOINT: PRE_USB_HOST (s)\\nRECOVERY_STATUS: Failed\\nEXIT_CODE: 5\\nCHECKPOINT: POST_RECOVERY (Failed)\\n"), "Failed") == 0 &&
            strcmp(assess_operator_log_report("RECOVERY_STATUS: Nothing to restore\\nEXIT_CODE: 3\\nCHECKPOINT: POST_RECOVERY (Nothing to restore)\\n"), "Nothing to restore") == 0
        );
        report_row("truncated_or_missing_operator_log", ok);
    }}

    raw_close(g_mock_fd);
    if (g_fail) return 1;
    printf("RECOV_SIM_OK\\n");
    return 0;
}}
"""
    r = _compile_and_run_c(harness, "a1_recov_sim_test")
    print(r.stdout, end="")
    assert "RECOV_SIM_OK" in r.stdout
    for name in (
        "stock_full_patch_verified_restore",
        "pre_modified_full_refused",
        "pre_modified_partial_refused",
        "mid_patch_write_fail_rollback",
        "restore_open_fail_reports_failed",
        "external_overwrite_reports_unknown",
        "truncated_or_missing_operator_log",
    ):
        assert f"| {name} | PASS |" in r.stdout


def test_a1_firmware_offsets_match_header() -> None:
    fw_root_env = os.environ.get("A1_FW_ROOT") or os.environ.get("ALPK_FW_ROOT")
    if not fw_root_env:
        return
    a1_dir = Path(fw_root_env) / "a1_400"
    if not a1_dir.is_dir():
        return
    mcmn = sorted(a1_dir.rglob("libInfraMediaCommon.so"))[0].read_bytes()
    assert hashlib.sha256(mcmn).hexdigest() == "ec454c50b13aa78621fd8f0a6a9a8899b5194e446ed1b5fcefb34996b3f73a39"
    mcfg_hits = sorted(a1_dir.rglob("libInfraMediaConfig.so"))
    if mcfg_hits:
        mcfg = mcfg_hits[0].read_bytes()
        assert hashlib.sha256(mcfg).hexdigest() == "118b362a876051cbd8f682ecda96dae0df7336f4a89208b21827c548a8179988"
    tsrc = TARGET_H.read_text(encoding="utf8")
    for name in ("ADRP", "ADD", "XFER", "SPD", "TYPE"):
        mo = re.search(rf"#define MCMN_PATCH_{name}_OFF\s+(0x[0-9a-fA-F]+)ULL", tsrc)
        mg = re.search(rf"#define MCMN_PATCH_{name}_ORIG\s+(0x[0-9a-fA-F]+)u", tsrc)
        assert mo and mg
        off = int(mo.group(1), 16)
        orig = int(mg.group(1), 16)
        actual = int.from_bytes(mcmn[off:off + 4], "little")
        assert actual == orig, f"{name} mismatch at {hex(off)}: got {hex(actual)} want {hex(orig)}"
    assert mcmn[0x4e4df:0x4e4e8] == b"/dev/sda\x00"
