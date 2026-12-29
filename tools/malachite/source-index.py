#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0
"""Locate literal build references, without executing any donor build file."""
import json
from pathlib import Path
import re
import subprocess
import sys

HERE = Path(__file__).resolve().parent
PINS = {
    "device": "034b70b1cbe1bb56f134bcb9d462daaec89aec7b",
    "vendor": "ce0e09550e0952ede49a10b602aa0198f52d625f",
}
TOKEN = re.compile(r'(?<![\w.+-])([\w+-]+)\.(ko|o)(?![\w.-])')


def inspect(root, names, pin=None):
    if pin:
        actual = subprocess.check_output(["git", "-C", root, "rev-parse", "HEAD"], text=True).strip()
        if actual != pin:
            raise ValueError("unexpected donor revision")
    found = {}
    for path in sorted(root.rglob("*")):
        if path.name not in ("Makefile", "Kbuild", "BUILD.bazel") and path.suffix not in (".mk", ".bzl"):
            continue
        if path.is_symlink() or not path.is_file():
            continue
        for line_no, raw in enumerate(path.read_text(errors="replace").splitlines(), 1):
            line = raw.split("#", 1)[0]
            for hit in TOKEN.finditer(line):
                key = hit[1].replace("-", "_")
                if key not in names:
                    continue
                if hit[2] == "o" and not re.match(r"^\s*obj-\S+\s*[:+?]?=", line):
                    continue
                rank = 0 if hit[2] == "o" or re.search(r"\bout\s*=", line) else 1
                item = (rank, str(path.relative_to(root)), line_no)
                if key not in found or item < found[key]:
                    found[key] = item
    return found


if __name__ == "__main__":
    rows = json.loads((HERE / "vendor-reference.json").read_text())
    names = [r[0][:-3].replace("-", "_") for r in rows]
    if len(set(names)) != 208:
        raise ValueError("unexpected inventory")
    trees = [inspect(HERE.parents[1], set(names))]
    for i, pin in enumerate(PINS.values(), 1):
        trees.append(inspect(Path(sys.argv[i]), set(names), pin))
    for key in names:
        print("Source index", json.dumps([key, *[tree.get(key) for tree in trees]], separators=(",", ":")))
