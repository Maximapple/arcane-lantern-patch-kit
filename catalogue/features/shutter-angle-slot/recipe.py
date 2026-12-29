# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 Maximapple

"""Shutter Angle recipe: pure pointer-hook shutter angle in Movie/S&Q manual Tv modes.

All executable code lives in the loader's code slot (`sa-code`) and all mutable state
lives in the loader's data slot (`sa-data`), entered exclusively through 8-byte `ptr`
hooks in `appFw.so` `.data.rel.ro` tables with zero `.rela.dyn` caves and zero
hardcoded `.bss` addresses.

    python catalogue/features/shutter-angle-slot/recipe.py build MODEL/FIRMWARE --firmware DIR [--inputs inputs.json]
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))
import catalib  # noqa: E402
from records import modules, reader, target_extra, verify  # noqa: E402,F401

# Placeholder RECIPE["build"] until the first full catalogue lock is computed.
RECIPE = {"feature": "shutter-angle-slot", "version": 1, "build": "7a4e1c9d3b8f2056e4a1c7d9b3f52081"}
FILES = ["appFw.so"]

if __name__ == "__main__":
    sys.exit(catalib.recipe_main(sys.modules[__name__]))
