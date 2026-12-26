#!/usr/bin/env python3
"""Offline structural verifier for this extension's target JSON files.

Checks op schemas, hex byte lengths, and absence of intra-module duplicate
write addresses required by the two-pass loader interpreter.
"""
import glob
import json
import os
import sys

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def main() -> int:
    targets = sorted(glob.glob(os.path.join(HERE, "targets", "*.json")))
    if not targets:
        print("No target files found", file=sys.stderr)
        return 1
    total_ops = 0
    for path in targets:
        data = json.load(open(path, encoding="utf-8"))
        for mod in data.get("modules", []):
            seen = set()
            for op in mod.get("ops", []):
                total_ops += 1
                kind = op.get("op")
                if kind == "guard":
                    assert isinstance(op.get("bytes"), str) and len(op["bytes"]) % 2 == 0
                elif kind == "write":
                    old = op.get("old", "")
                    assert isinstance(old, str) and len(old) % 2 == 0
                    key = (op.get("space"), op.get("file", ""), op.get("addr"), json.dumps(op.get("if"), sort_keys=True))
                    assert key not in seen, f"duplicate write {key} in {path}:{mod.get('name')}"
                    seen.add(key)
    print(f"OK: {len(targets)} target(s), {total_ops} op(s) verified")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
