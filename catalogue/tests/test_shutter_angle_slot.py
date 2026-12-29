# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 Maximapple

"""Stdlib-only tests for the pure pointer-hook Shutter Angle slot feature."""

import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FEAT = ROOT / "features" / "shutter-angle-slot"
sys.path.insert(0, str(ROOT / "tools"))
import catalib  # noqa: E402
import records  # noqa: E402


class ShutterAngleSlotTests(unittest.TestCase):
    def test_feature_manifest(self):
        ft = catalib.load_toml(FEAT / "feature.toml")
        self.assertEqual(ft["id"], "shutter-angle-slot")
        self.assertEqual(ft["class"], "code")
        self.assertEqual(ft["when"], ["session"])
        self.assertEqual(ft["routes"], ["card", "ram"])
        self.assertEqual(ft["credit"], catalib.CREDIT)

    def test_camera_jsons_pure_ptr_and_slot_budget(self):
        bodies = sorted((FEAT / "src" / "bodies").glob("*.toml"))
        self.assertGreaterEqual(len(bodies), 1)
        for bp in bodies:
            b = catalib.load_toml(bp)
            cam_json = ROOT / "cameras" / b["model"] / b["firmware"] / "shutter-angle-slot.json"
            self.assertTrue(cam_json.exists(), f"missing {cam_json}")
            doc = json.loads(cam_json.read_text(encoding="utf8"))
            self.assertEqual(doc["feature"], "shutter-angle-slot")
            self.assertEqual(doc["credit"], catalib.CREDIT)
            self.assertEqual(doc["recipe"]["file"], "features/shutter-angle-slot/recipe.py")
            inp = doc["inputs"]
            allocs = records.check_inputs(inp)
            self.assertIn("sa-code", allocs)
            self.assertIn("sa-data", allocs)
            self.assertEqual(allocs["sa-code"][0], "code")
            self.assertEqual(allocs["sa-data"][0], "data")
            self.assertLessEqual(allocs["sa-code"][1], 8192)
            self.assertLessEqual(allocs["sa-data"][1], 1024)
            self.assertEqual(len(inp["modules"]), 1)
            mod = inp["modules"][0]
            self.assertEqual(mod["kind"], "app-code")
            ops = mod["ops"]
            # Zero inline .text / .rela.dyn writes into appFw.so; every appFw.so mutation must be an 8-byte ptr op!
            file_writes = [o for o in ops if o["op"] == "write" and o.get("file") == "appFw.so"]
            self.assertEqual(file_writes, [], f"{bp.name}: forbidden write ops in appFw.so")
            file_ptrs = [o for o in ops if o["op"] == "ptr" and o.get("file") == "appFw.so"]
            self.assertEqual(len(file_ptrs), 6, f"{bp.name}: expected 6 .data.rel.ro ptr hooks")
            # Hooks must be strictly at the end of ops, and hook 0 must target sa-code +0x20 per FORMAT.md §3.5
            self.assertEqual(ops[-len(file_ptrs):], file_ptrs)
            self.assertEqual(file_ptrs[0]["new"], {"alloc": "sa-code", "off": "0x20"})
            # Exact §3.5 header link words in sa-code
            hdr_ptrs = {(o["addr"], o["new"].get("file") or o["new"].get("alloc"), o["new"]["off"])
                        for o in ops if o["op"] == "ptr" and o.get("alloc") == "sa-code" and o["addr"] in ("0x8", "0x10", "0x18")}
            self.assertEqual(len(hdr_ptrs), 3)
            self.assertIn(("0x8", "appFw.so", "0x0"), hdr_ptrs)
            self.assertIn(("0x10", "sa-data", "0x0"), hdr_ptrs)
            # sa-code write ranges and ptr link words must never overlap (keeps module idempotent: ALREADY)
            w_bytes = set()
            for o in ops:
                if o["op"] == "write" and o.get("alloc") == "sa-code":
                    lo = int(o["addr"], 16)
                    w_bytes.update(range(lo, lo + len(bytes.fromhex(o["new"]))))
            p_bytes = set()
            for o in ops:
                if o["op"] == "ptr" and o.get("alloc") == "sa-code":
                    lo = int(o["addr"], 16)
                    p_bytes.update(range(lo, lo + 8))
            self.assertEqual(w_bytes & p_bytes, set(), f"{bp.name}: sa-code write/ptr overlap")


if __name__ == "__main__":
    unittest.main()
