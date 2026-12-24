# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 Maximapple

"""Smoke tests for the aspect-markers feature files and records.py integration."""

import sys
import unittest
from pathlib import Path

sys.dont_write_bytecode = True

CATALOGUE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(CATALOGUE / "tools"))

import catalib  # noqa: E402
import records  # noqa: E402

EXPECTED_TARGETS = [
    ("ILCE-1", "4.00"),
    ("ILCE-1M2", "4.00"),
    ("ILCE-6700", "2.00"),
    ("ILCE-7CM2", "2.01"),
    ("ILCE-7CR", "2.01"),
    ("ILCE-7M4", "6.02"),
    ("ILCE-7RM5", "4.00"),
    ("ILCE-7SM3", "5.01"),
    ("ILCE-9M3", "4.00"),
    ("ZV-E1", "2.02"),
    ("ZV-E10M2", "1.02"),
]


class TestAspectMarkers(unittest.TestCase):
    def test_recipe_reuses_records_and_targets_valid(self):
        mod = catalib.load_recipe("aspect-markers")
        self.assertIs(mod.verify, records.verify)
        self.assertIs(mod.modules, records.modules)
        self.assertEqual(mod.FILES, ["appFw.so"])

        for model, fw in EXPECTED_TARGETS:
            path = CATALOGUE / "cameras" / model / fw / "aspect-markers.json"
            self.assertTrue(path.is_file(), str(path))
            doc = catalib.load_json(path)
            records.check_inputs(doc["inputs"])
            target = doc["target"]
            self.assertEqual(target["core_api_min"], 1)
            self.assertEqual(target["allocs"], [])
            self.assertEqual(len(target["modules"]), 2)
            for m in target["modules"]:
                self.assertEqual(m["kind"], "app-code")
                zeros = [o for o in m["ops"] if o["op"] == "guard" and o["addr"] == "0x0"]
                self.assertLessEqual(len(zeros), 1)


if __name__ == "__main__":
    unittest.main()
