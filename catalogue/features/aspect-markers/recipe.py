# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 Maximapple
"""Aspect markers unlock with a paired volatile RAM-only Backup_write safety clamp.

Uses the shared records recipe (catalogue/tools/records.py): every place in
appFw.so is verified against the camera's own file and its stock bytes are read
back from it. Pointer records are verified against appFw.so's relocations.

    python catalogue/features/aspect-markers/recipe.py build MODEL/FIRMWARE --firmware DIR [--inputs inputs.json]
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))
import catalib  # noqa: E402
from records import modules, reader, target_extra, verify  # noqa: E402,F401

RECIPE = {
    "feature": "aspect-markers",
    "version": 1,
    "build": "c81e728d9d4c2f636f067f89cc14862c",
}
FILES = ["appFw.so"]

if __name__ == "__main__":
    raise SystemExit(catalib.recipe_main(sys.modules[__name__]))
