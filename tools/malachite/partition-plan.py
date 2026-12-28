#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0
"""Resolve four load contexts from audited modules only. No installation or signing."""
import json
import os
from pathlib import Path
import runpy
import shutil
import sys

api = runpy.run_path(str(Path(__file__).with_name("stage-ramdisk.py")))
key, plan, validate, digest = (api[x] for x in ("key", "plan", "validate", "digest"))
labels = ("vendor_ramdisk", "recovery", "system", "vendor")


def read(path):
    lines = path.read_text().splitlines()
    if not lines or any(not x.endswith(".ko") or Path(x).name != x for x in lines):
        raise ValueError(path)
    return [key(x) for x in lines]


def resolve(graph, requests):
    orders, missing = {}, {}
    for label in labels:
        orders[label], missing[label] = plan(requests[label], graph)
        validate(orders[label], graph)
    early = set(orders["vendor_ramdisk"])
    rescue = set(orders["recovery"])
    system = set(orders["system"])
    # Only normal boot can supply already loaded dependencies to vendor_dlkm.
    resident = early | system
    orders["vendor"] = [n for n in orders["vendor"] if n not in resident]
    boot = list(dict.fromkeys(orders["vendor_ramdisk"] + orders["system"] + orders["vendor"]))
    validate(boot, graph)
    partitions = {"vendor_ramdisk": early | rescue, "system_dlkm": system,
                  "vendor_dlkm": set(orders["vendor"])}
    return orders, partitions, missing, sorted(graph.keys() - set.union(*partitions.values()))


def test():
    graph = {"bus":set(), "disk":{"bus"}, "repair":{"bus"}, "late":{"repair"},
             "sys":set(), "other":set()}
    requests = dict(zip(labels, [["disk"], ["repair"], ["sys"], ["late","absent"]]))
    orders, parts, missing, held = resolve(graph, requests)
    assert orders["vendor"] == ["repair","late"]
    assert parts["vendor_ramdisk"] == {"disk","bus","repair"}
    assert missing["vendor"] == ["absent"] and held == ["other"]
    for bad in ({"unknown"}, {"late"}):
        try:
            resolve({**graph,"repair":bad}, requests)
        except ValueError:
            continue
        raise AssertionError(bad)


def build(root, profile, requests):
    files = api["inventory"](root)
    mods = api["evidence"](root)
    if profile == "standard":
        for n in ("ise_lpm", "mtk_ise_mailbox"):
            del files[n], mods[n]
        files.update(api["inventory"](root / "standard"))
        mods.update(api["evidence"](root / "standard"))
    graph = {n:set(v["deps"]) for n,v in mods.items()}
    orders, parts, missing, held = resolve(graph, requests)
    work = root / ("test-" + profile)
    out = work / "partition-plan"
    out.mkdir()
    for label in labels[:2]:
        if read(work / ("modules.load." + label)) != orders[label]:
            raise ValueError("ramdisk order changed")
        for n in ("mitee", "mcDrvModule_ffa"):
            if orders[label].index("ffa_v11") >= orders[label].index(n):
                raise ValueError("FF-A provider order")
    if parts["system_dlkm"] != {"zram", "zsmalloc"}:
        raise ValueError("review system module ownership")
    copies = {}
    for partition, names in parts.items():
        folder = out / partition / "lib/modules"
        folder.mkdir(parents=True)
        for name in sorted(names):
            src = files[name]
            dst = folder / src.name
            shutil.copyfile(src, dst)
            checksum = digest(dst)
            if checksum != src.with_suffix(".ko.sha256").read_text().strip():
                raise ValueError(dst)
            copies[str(dst.relative_to(out))] = checksum
    for label, order in orders.items():
        part = "vendor_ramdisk" if label in labels[:2] else label + "_dlkm"
        folder = out / part / "lib/modules"
        path = folder / ("modules.load.recovery" if label == "recovery" else "modules.load")
        path.write_text("".join(files[n].name + "\n" for n in order))
        if read(path) != order or any(not (folder / files[n].name).is_file() for n in order):
            raise ValueError(path)
    manifest = dict(profile=profile, load=orders, unresolved=missing, unassigned=held,
                    sha256=copies, flashable=False)
    (out / "manifest.json").write_text(json.dumps(manifest, sort_keys=True, indent=2)+"\n")
    print("Verified partition plan", profile, len(graph), "modules", len(copies), "copies")
    for label in labels:
        print("Placement", profile, label, len(orders[label]), "unresolved", len(missing[label]))
    print("Unassigned", profile, len(held), *held)


if __name__ == "__main__":
    test()
    root = Path(os.environ["MALACHITE_EXPORTS"])
    if not (root / "profiles-verified").is_file():
        raise ValueError("unverified builds")
    requests = {label: read(Path(arg)) for label,arg in zip(labels,sys.argv[1:],strict=True)}
    for profile in ("standard","ISE"):
        build(root, profile, requests)
