# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 Arcane Lantern <https://github.com/ArcaneLantern>

"""Power-Off Shutter Curtain recipe: static appFw.so support & menu-mask bytes.

On ILCE-6700 2.00, Sony disables param IDs 0x4bb (Power-Off Shutter Curtain) and 0x6b2 (Silent-Mode Link)
in the .rodata PID-support initializer table (0x03f17334, 0x03f1773c) and in seven PT_LOAD[1] menu-mask
bytes (0x04beeb90, 0x04c2d8f2, 0x04c2ff9a, 0x04c3003a, 0x04c362ba, 0x04c3d95a, 0x04c3d9fa).

This recipe delegates to the shared records recipe (catalogue/tools/records.py) so every guard and
write is re-read and verified against the camera's own appFw.so.

    python catalogue/features/poweroff-curtain/recipe.py build ILCE-6700/2.00 --firmware DIR [--inputs inputs.json]
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))
import catalib  # noqa: E402
from records import modules, reader, target_extra, verify  # noqa: E402,F401

RECIPE = {"feature": "poweroff-curtain", "version": 1, "build": "7c9a4e10d2b846019f3e5a2b8d14c6e0"}
FILES = ["appFw.so"]

if __name__ == "__main__":
    sys.exit(catalib.recipe_main(sys.modules[__name__]))
