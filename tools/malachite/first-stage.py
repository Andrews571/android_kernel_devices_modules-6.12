#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0
"""Compare pinned load lists with both audited profiles. Never emit flash inputs."""
from collections import Counter
from graphlib import TopologicalSorter
from pathlib import Path
import json
import os
import sys


def names(path):
    lines = Path(path).read_text().splitlines()
    if not lines or any(not s.endswith(".ko") or "/" in s for s in lines):
        raise ValueError(f"Invalid load list {path}")
    return [s[:-3].replace("-", "_") for s in lines]


def compare(entries, graph, title):
    counts = Counter(entries)
    requested = set(entries)
    common = requested & graph.keys()
    absent = requested - graph.keys()
    positions = {name: entries.index(name) for name in common}
    closure = {}
    for mod in TopologicalSorter(graph).static_order():
        if mod not in graph:
            raise ValueError(f"{mod} missing from graph")
        closure[mod] = set(graph[mod])
        for dep in graph[mod]:
            closure[mod].update(closure[dep])
    extras = set().union(*(closure[n] for n in common)) - requested
    later = sorted((m, d) for m in common for d in graph[m] & common
                   if positions[d] > positions[m])
    print(title, "matching entries", sum(counts[m] for m in common), "/", len(entries),
          "distinct", len(common), "/", len(counts))
    hits = sum(counts[m] for m in common)
    print(f"{title} name coverage: {hits}/{len(entries)} ({hits/len(entries):.2%}), "
          f"distinct: {len(common)}/{len(counts)} ({len(common)/len(counts):.2%})")
    closed = {n for n in common if closure[n] <= requested}
    print(f"{title} distinct names with all linked providers listed: "
          f"{len(closed)}/{len(counts)} ({len(closed)/len(counts):.2%})")
    print("Repeated names:", sorted(m for m in counts if counts[m] > 1))
    print("Unmatched names:", *sorted(absent))
    print("Additional transitive providers:", *sorted(extras))
    print("Direct providers listed later (review loader behavior):", later)
    for name in ("ufs_mediatek_mod", "rpmb_mtk", "mitee", "mcDrvModule_ffa",
                 "mtk_mmc", "auth_battery", "gt9916r", "zram", "syscon_reboot_mode"):
        if name in graph:
            print(name, "providers outside list:", *sorted(closure[name] - requested))
    return common, absent, extras, later


def read(folder):
    return {p.stem: set(json.loads(p.read_text())["deps"]) for p in folder.glob("*.json")}


if __name__ == "__main__":
    root = Path(os.environ["MALACHITE_EXPORTS"])
    full = read(root / "evidence")
    delta = read(root / "standard" / "evidence")
    if not {"ufs_mediatek_mod", "rpmb_mtk"} <= delta.keys():
        raise ValueError("Missing standard UFS data")
    standard = {**full, **delta}
    for m in ("ise_lpm", "mtk_ise_mailbox"):
        del standard[m]
    for arg in sys.argv[1:]:
        entries = names(arg)
        for label, graph in (("ISE", full), ("standard", standard)):
            compare(entries, graph, Path(arg).name + " " + label)
