# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 Maximapple

"""Unit tests for the camid feature files and shared records recipe (standard library only)."""

import importlib.util
import sys
import unittest
from pathlib import Path

sys.dont_write_bytecode = True

CATALOGUE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(CATALOGUE / "tools"))

import catalib  # noqa: E402
import catalogue as K  # noqa: E402

EXPECTED_BODIES = {
    ("ILCE-1M2", "4.00"),
    ("ILCE-7CM2", "2.01"),
    ("ILCE-7CR", "2.01"),
    ("ILCE-7M4", "6.02"),
    ("ILCE-7RM5", "4.00"),
    ("ILCE-7SM3", "5.01"),
    ("ZV-E1", "2.02"),
}


def _load_recipe():
    path = CATALOGUE / "features" / "camid" / "recipe.py"
    spec = importlib.util.spec_from_file_location("recipe_camid", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class TestCamidFeature(unittest.TestCase):
    def setUp(self):
        self.mod = _load_recipe()

    def test_expected_bodies_and_pure_app_core_api_1(self):
        found = set()
        for vd in catalib.version_dirs():
            p = vd / "camid.json"
            if not p.is_file():
                continue
            model, fw = vd.parent.name, vd.name
            found.add((model, fw))
            doc = catalib.load_json(p)
            self.assertEqual(doc["feature"], "camid")
            self.assertEqual(doc["target"]["core_api_min"], 1)
            self.assertEqual(doc["target"]["allocs"], [])
            mods = doc["target"]["modules"]
            self.assertEqual(len(mods), 2)
            self.assertTrue(mods[0]["name"].startswith("camid_bkclamp_"))
            self.assertTrue(mods[1]["name"].startswith("camid_"))
            for m in mods:
                self.assertEqual(m["kind"], "app-code")
                seen_guards = set()
                for op in m["ops"]:
                    self.assertEqual(op["space"], "app")
                    self.assertEqual(op["file"], "appFw.so")
                    if op["op"] == "guard":
                        key = (op["addr"], op["bytes"])
                        self.assertNotIn(key, seen_guards, f"duplicate guard {op['addr']} in {model} {fw} {m['name']}")
                        seen_guards.add(key)
        self.assertEqual(found, EXPECTED_BODIES)

    def test_roundtrip_with_recorded_reader_and_no_shared_bytes(self):
        for model, fw in sorted(EXPECTED_BODIES):
            vd = CATALOGUE / "cameras" / model / fw
            doc = catalib.load_json(vd / "camid.json")
            fw_toml = catalib.load_toml(vd / "firmware.toml")
            want = catalib.make_file(self.mod, model, fw, fw_toml, doc["inputs"], read=K.recorded_reader(doc))
            self.assertEqual(want, doc)
            all_docs = {p.stem: catalib.load_json(p) for p in vd.glob("*.json") if p.name != catalib.PLATFORM}
            self.assertEqual(K.shared_bytes(all_docs), [])

    def test_refuses_bad_core_api_or_non_app_file(self):
        doc = catalib.load_json(CATALOGUE / "cameras" / "ZV-E1" / "2.02" / "camid.json")
        bad_file = dict(doc["inputs"])
        bad_mods = [dict(doc["inputs"]["modules"][0])]
        bad_ops = list(bad_mods[0]["ops"])
        bad_ops[0] = dict(bad_ops[0], file="libmpr.so")
        bad_mods[0]["ops"] = bad_ops
        bad_file["modules"] = bad_mods
        with self.assertRaises(catalib.Refused):
            self.mod.modules(bad_file, lambda name, va, n: b"\x00" * n)


if __name__ == "__main__":
    unittest.main()
