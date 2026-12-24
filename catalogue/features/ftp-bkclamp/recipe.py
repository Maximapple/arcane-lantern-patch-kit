# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 Maximapple

"""Volatile RAM-only Backup_write clamp forcing FTP_FUNCTION and AUTO_FTP_TRANSFER OFF in Backup.

Uses the shared records recipe (catalogue/tools/records.py): every place in appFw.so is checked
against the camera's own file and its stock bytes read back from it.

    python catalogue/features/ftp-bkclamp/recipe.py build MODEL/FIRMWARE --firmware DIR [--inputs inputs.json]
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))
import catalib  # noqa: E402
from records import modules, reader, target_extra, verify  # noqa: E402,F401

RECIPE = {"feature": "ftp-bkclamp", "version": 1, "build": "762d6f07f94021946e4f1e62d4276280"}
FILES = ["appFw.so"]

if __name__ == "__main__":
    sys.exit(catalib.recipe_main(sys.modules[__name__]))
