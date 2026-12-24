# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 Arcane Lantern <https://github.com/ArcaneLantern>

"""Camera ID, Reel & Position recipe: unlocks Camera ID, Reel Number, Camera Position, and Cam ID + Reel# file naming.

Uses the shared records recipe (catalogue/tools/records.py): every guard and write in appFw.so is checked against the camera's own
file, its stock bytes read back from it. Zero loader slot allocations (code = 0, data = 0), Core API 1.

    python catalogue/features/camid/recipe.py build MODEL/FIRMWARE --firmware DIR [--inputs inputs.json]
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))
import catalib  # noqa: E402
from records import modules, reader, target_extra, verify  # noqa: E402,F401

RECIPE = {"feature": "camid", "version": 1, "build": "7c9a4d21e8f05b3c6a1d9e4f2b8c0a73"}
FILES = ["appFw.so"]

if __name__ == "__main__":
    sys.exit(catalib.recipe_main(sys.modules[__name__]))
