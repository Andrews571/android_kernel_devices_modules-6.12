#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Rebuild both disposable vendor layouts with the matching V8 pair and FRS."""
import hashlib, json, os, runpy, shutil, subprocess, sys
from pathlib import Path

here = Path(__file__).resolve().parent
src = Path(os.environ["MALACHITE_EXPORTS"]) / "xiaomi"
root = Path(sys.argv[2])
ack = (Path(sys.argv[1]) / "Module.symvers").read_text()
stage = runpy.run_path(str(here / "stage-ramdisk.py"))
plan = runpy.run_path(str(here / "partition-plan.py"))
audit = runpy.run_path(str(here / "drm/audit.py"))
new = stage["inventory"](root)
game = {"mi_schedule", "metis", "migt"} if "migt" in new else set()
extra = game | {"scheduler", "cpufreq_sugov_ext", "mtk_core_ctl"} if game else set()
assert set(new) == {"mtk_fpsgo", "fpsgo", "frs"} | extra
tag = "JOINT" if game else "V8"
for n, path in stage["inventory"](src).items():
    if n in new:
        continue
    for item in (path, path.with_suffix(".ko.sha256"), src/"evidence"/(n+".json")):
        shutil.copyfile(item, root/item.parent.name/item.name)
shutil.copytree(src/"standard", root/"standard")
for profile in ("standard", "ISE"):
    mods = stage["evidence"](root)
    if profile == "standard":
        for n in ("ise_lpm", "mtk_ise_mailbox"):
            del mods[n]
        mods.update(stage["evidence"](root/"standard"))
    graph = audit["verify"](mods, ack)
    assert graph["fpsgo"] == {"mtk_fpsgo"} and "mtk_fpsgo" in graph["frs"]
    old = src/("test-"+profile)
    work = root/old.name
    work.mkdir()
    for name in ("vendor_ramdisk","system_dlkm"):
        shutil.copytree(old/name,work/name)
    for context in plan["labels"][:2]:
        name = "modules.load."+context
        shutil.copyfile(old/name,work/name)
    prev = json.loads((old/"partition-plan/manifest.json").read_text())
    requests = {name:list(prev["load"][name]) for name in plan["labels"]}
    # Replay unresolved requests too. Starting from load alone silently
    # discarded the outstanding early requests and the remaining ACK list.
    for context in ("vendor_ramdisk", "recovery", "system"):
        requests[context].extend(prev["unresolved"][context])
    assert set(prev["unresolved"]["vendor"]) == {"migt","fpsgo"}
    vendor = requests["vendor"]
    vendor.insert(vendor.index("mtk_fpsgo")+1, "fpsgo")
    if game:
        assert graph["migt"] == extra - {"migt"}
        assert graph["metis"] == {"mi_schedule"}
        vendor.extend(["mi_schedule", "metis"])
    vendor.append("migt")
    plan["build"](root,profile,requests,xiaomi=True)
    out = work/"partition-plan"
    now = json.loads((out/"manifest.json").read_text())
    assert not now["flashable"] and now["unresolved"]["vendor"] == ([] if game else ["migt"])
    for name in ("vendor_ramdisk","recovery","system"):
        assert prev["load"][name] == now["load"][name]
        if prev["unresolved"][name] != now["unresolved"][name]:
            raise ValueError(("unreviewed request change", profile, name))
    ramdisk = old/"roundtrip/lib/modules"
    for context, filename in (("vendor_ramdisk", "modules.load"),
                              ("recovery", "modules.load.recovery")):
        if (ramdisk/filename).read_bytes() != (out/"vendor_ramdisk/lib/modules"/filename).read_bytes():
            raise ValueError(("fragment order mismatch", profile, context))
    actual = {p.name:stage["digest"](p) for p in ramdisk.glob("*.ko")}
    expected_ramdisk = {Path(k).name:v for k,v in now["sha256"].items()
                        if k.startswith("vendor_ramdisk/")}
    if not actual or actual != expected_ramdisk:
        raise ValueError(("fragment inventory mismatch", profile))
    order = now["load"]["vendor"]
    assert set(order) == set(prev["load"]["vendor"]) | {"fpsgo"} | game
    if game:
        assert order.index("mi_schedule") < order.index("metis") < order.index("migt")
        assert all(order.index(n) < order.index("migt") for n in graph["migt"])
    assert order.index("mtk_fpsgo") < min(order.index("frs"),order.index("fpsgo"))
    folder = out/"vendor_dlkm"
    def hashes(base):
        return {str(p.relative_to(base)):stage["digest"](p) for p in base.rglob("*") if p.is_file()}
    modules = folder/"lib/modules"
    rows = (modules/"modules.load").read_text().splitlines()
    assert [Path(n).stem.replace("-", "_") for n in rows] == order
    assert all(n.endswith(".ko") and Path(n).name == n and (modules/n).is_file() for n in rows)
    assert len(rows) == len(set(rows)) == len(list(modules.glob("*.ko")))
    assert not any(p.is_symlink() for p in folder.rglob("*"))
    expected = hashes(folder)
    tree_hash = hashlib.sha256(json.dumps(expected,sort_keys=True).encode()).hexdigest()
    load_hash = hashlib.sha256("\n".join(order).encode()).hexdigest()
    for cluster in (4096,16384):
        image = out/("v8-"+str(cluster)+".test")
        unpacked = out/("check-"+str(cluster))
        subprocess.run(["mkfs.erofs","-T","0","-zlz4hc,12","-C",str(cluster), image,folder],check=True)
        subprocess.run(["fsck.erofs","--extract="+str(unpacked),image],check=True)
        assert hashes(unpacked) == expected
        assert image.stat().st_size % 4096 == 0
        print(tag+"_PROOF",profile,cluster,len(expected),tree_hash,load_hash,stage["digest"](image))
        margin = 18087936-368640-image.stat().st_size
        assert margin >= 0
        print(tag+"_LAYOUT",profile,len(graph),len(order),cluster,image.stat().st_size,margin,
              *(order.index(n)+1 for n in ("mtk_fpsgo","fpsgo","frs")))
    print(tag+"_ORDER",profile," ".join(order))
    if os.getenv("MALACHITE_ACK_FIXTURES"):
        combine = runpy.run_path(str(here/"consolidate.py"))["consolidate"]
        combine(Path(os.environ["MALACHITE_ACK_FIXTURES"]), old, out, now, mods, tag)
        if game and os.getenv("MALACHITE_DISPLAY_KO"):
            trial = runpy.run_path(str(here/"display-layout.py"))["joint"]
            trial(old, out, Path(os.environ["MALACHITE_ACK_FIXTURES"]),
                  Path(os.environ["MALACHITE_DISPLAY_KO"]), profile)
