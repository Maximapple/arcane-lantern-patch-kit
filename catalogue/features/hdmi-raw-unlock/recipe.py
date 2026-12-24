# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 Maximapple

"""Volatile RAM-only async Backup_write clamp for HDMI RAW BKIDs (and ZV-E1 2.02 menu unlock).

Uses the shared records recipe (catalogue/tools/records.py): every place in appFw.so is checked
against the camera's own file and its stock bytes read back from it.

    python catalogue/features/hdmi-raw-unlock/recipe.py build MODEL/FIRMWARE --firmware DIR [--inputs inputs.json]
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))
import catalib  # noqa: E402
from records import modules, reader, target_extra, verify  # noqa: E402,F401

RECIPE = {"feature": "hdmi-raw-unlock", "version": 1, "build": "4de94c0b9cb495b29c3159db95035f0b"}
FILES = ["appFw.so"]

if __name__ == "__main__":
    sys.exit(catalib.recipe_main(sys.modules[__name__]))
