# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 Maximapple

"""Cine EI, Cine EI Quick, Base ISO auto-switching, and Backup clamping.

Uses the shared records recipe (catalogue/tools/records.py): every place in appFw.so is checked
against the camera's own file and its stock bytes read back from it.

    python catalogue/features/cine-ei/recipe.py build MODEL/FIRMWARE --firmware DIR [--inputs inputs.json]
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))
import catalib  # noqa: E402
from records import modules, reader, target_extra, verify  # noqa: E402,F401

RECIPE = {"feature": "cine-ei", "version": 1, "build": "c9e44d28140842cb964488032b3959bf"}
FILES = ["appFw.so"]

if __name__ == "__main__":
    sys.exit(catalib.recipe_main(sys.modules[__name__]))
