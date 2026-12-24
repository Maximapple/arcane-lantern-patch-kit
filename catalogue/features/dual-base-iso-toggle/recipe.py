# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 Maximapple
"""One-button Dual Base ISO toggle in Movie mode with a volatile RAM-only Backup_write clamp.

Uses the shared records recipe (catalogue/tools/records.py): every place in
appFw.so is verified against the camera's own file and its stock bytes are read
back from it.

    python catalogue/features/dual-base-iso-toggle/recipe.py build MODEL/FIRMWARE --firmware DIR [--inputs inputs.json]
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))
import catalib  # noqa: E402
from records import modules, reader, target_extra, verify  # noqa: E402,F401

RECIPE = {
    "feature": "dual-base-iso-toggle",
    "version": 1,
    "build": "b7e3c9140a52f6d84e19c3027ab5814f",
}
FILES = ["appFw.so"]

if __name__ == "__main__":
    raise SystemExit(catalib.recipe_main(sys.modules[__name__]))
