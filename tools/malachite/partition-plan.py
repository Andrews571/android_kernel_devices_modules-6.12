#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0
"""Resolve four load contexts from audited modules only. No installation or signing."""
import json
import os
from pathlib import Path
import runpy
import shutil
import subprocess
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


def cross_check(out, graph, orders, files):
    # Let depmod see just what a normal boot can use, including the modules
    # extracted from EROFS. Never mask an absent provider with recovery files.
    base = out / "normal"
    version = api["RELEASE"]
    flat = base / "lib/modules" / version
    flat.mkdir(parents=True)
    order = []
    for label, part in (("vendor_ramdisk", "vendor_ramdisk"),
                        ("system", "system_dlkm"), ("vendor", "readback")):
        for n in orders[label]:
            path = out / part / "lib/modules" / files[n].name
            target = flat / path.name
            if target.exists():
                if digest(target) != digest(path):
                    raise ValueError(f"conflicting normal boot copies: {n}")
                continue
            os.link(path, target)
            order.append(n)
    validate(order, graph)
    (flat / "modules.order").write_text("".join(files[n].name+"\n" for n in order))
    for name in ("modules.builtin", "modules.builtin.modinfo"):
        (flat / name).touch()
    subprocess.run(["depmod", "-b", base, version], check=True)
    found = {}
    for line in (flat / "modules.dep").read_text().splitlines():
        path, deps = line.split(":", 1)
        found[key(path)] = {key(dep) for dep in deps.split()}
    if set(found) != set(order):
        raise ValueError("normal boot inventory mismatch")
    seen = set()
    for n in order:
        if not graph[n] <= found[n] <= seen:
            raise ValueError((n, graph[n] - found[n], found[n] - seen))
        seen.add(n)
    early = set(orders["vendor_ramdisk"] + orders["system"])
    edges = sum(len(graph[n] & early) for n in orders["vendor"])
    print("Verified cross-partition dependencies", len(order), "modules", edges, "direct edges")


def verify_vendor(out, graph, orders):
    version = api["RELEASE"]
    tree = out / "vendor_dlkm"
    folder = tree / "lib/modules"
    base = out / "depmod"
    modules = base / "lib/modules" / version
    modules.mkdir(parents=True)
    for ko in folder.glob("*.ko"):
        os.link(ko, modules / ko.name)
    shutil.copyfile(folder / "modules.load", modules / "modules.order")
    (modules / "modules.builtin").touch()
    (modules / "modules.builtin.modinfo").touch()
    subprocess.run(["depmod","-b",base,version],check=True)
    deps = {}
    for line in (modules / "modules.dep").read_text().splitlines():
        name, providers = line.split(":",1)
        deps[key(name)] = {key(x) for x in providers.split()}
    resident = set(orders["vendor_ramdisk"] + orders["system"])
    if set(deps) != set(orders["vendor"]):
        raise ValueError("vendor dependency inventory")
    for name in orders["vendor"]:
        if not graph[name] <= deps[name] | resident:
            raise ValueError((name, graph[name] - deps[name] - resident))
    for name in ("modules.dep","modules.alias","modules.softdep"):
        shutil.copyfile(modules / name, folder / name)
    image = out / "vendor_dlkm.img"
    unpacked = out / "readback"
    subprocess.run(["mkfs.erofs","-T","0",image,tree],check=True)
    subprocess.run(["fsck.erofs","--extract="+str(unpacked),image],check=True)
    def contents(path):
        return {p.name:digest(p) for p in path.iterdir()}
    if contents(folder) != contents(unpacked / "lib/modules"):
        raise ValueError("vendor_dlkm EROFS readback failed")
    print("Verified vendor_dlkm EROFS", len(deps), "modules", image.stat().st_size, "bytes")


def build(root, profile, requests, *, xiaomi=False):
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
        for provider, client in (("mt6685_core","clkbuf"), ("mtk_dcm","mt6878_dcm"),
                                 ("clk_chk_mt6878","pd_chk_mt6878")):
            if orders[label].index(provider) >= orders[label].index(client):
                raise ValueError((label, provider, client))
        for n in ("mitee", "mcDrvModule_ffa"):
            if orders[label].index("ffa_v11") >= orders[label].index(n):
                raise ValueError("FF-A provider order")
    if parts["system_dlkm"] != {"zram", "zsmalloc", "rfkill", "libarc4", "bluetooth"}:
        raise ValueError("review system module ownership")
    copies = {}
    for partition, names in parts.items():
        folder = out / partition / "lib/modules"
        folder.mkdir(parents=True)
        for name in sorted(names):
            src = files[name]
            dst = folder / src.name
            if partition == "vendor_dlkm" or name in {"rfkill", "libarc4", "bluetooth"}:
                api["stage_module"](src, dst, mods[name])
            else:
                # Use the exact bytes already verified by the ramdisk job.
                staged = work / ("vendor_ramdisk" if partition == "vendor_ramdisk" else "system_dlkm") / src.name
                shutil.copyfile(staged, dst)
                if digest(staged) != digest(dst):
                    raise ValueError(dst)
            checksum = digest(dst)
            copies[str(dst.relative_to(out))] = checksum
    for label, order in orders.items():
        part = "vendor_ramdisk" if label in labels[:2] else label + "_dlkm"
        folder = out / part / "lib/modules"
        path = folder / ("modules.load.recovery" if label == "recovery" else "modules.load")
        path.write_text("".join(files[n].name + "\n" for n in order))
        if read(path) != order or any(not (folder / files[n].name).is_file() for n in order):
            raise ValueError(path)
    # The two-gauge manager registers "battery" independently. The board
    # check rejects an active binding. Keep the module for build testing only.
    # The Xiaomi power stack no longer imports Motorola factory commands.
    # Require the unused driver to stay outside every Xiaomi load context.
    expected = ["mtk_battery_manager"]
    if xiaomi:
        expected.insert(0, "moto_chg_tcmd")
    if held != expected:
        raise ValueError(("review partition ownership", held))
    # FMIUI requests CPUFreq in normal boot only. Follow recovery independently.
    if "mediatek_cpufreq_hw" not in orders["vendor_ramdisk"]:
        raise ValueError("normal boot lacks CPUFreq")
    if "mediatek_cpufreq_hw" in orders["recovery"]:
        raise ValueError("review new recovery CPUFreq dependency")
    print(profile, "vendor module bytes before/after",
          sum(files[n].stat().st_size for n in orders["vendor"]),
          sum(p.stat().st_size for p in (out / "vendor_dlkm/lib/modules").glob("*.ko")))
    verify_vendor(out, graph, orders)
    cross_check(out, graph, orders, files)
    manifest = dict(profile=profile, load=orders, unresolved=missing, excluded=held,
                    sha256=copies, flashable=False)
    (out / "manifest.json").write_text(json.dumps(manifest, sort_keys=True, indent=2)+"\n")
    print("Verified partition plan", profile, len(graph), "modules", len(copies), "copies")
    for label in labels:
        print("Placement", profile, label, len(orders[label]), "unresolved", len(missing[label]))
    print("Build-only", profile, len(held), *held)
    for label in ("vendor_ramdisk", "recovery", "vendor"):
        print("Candidate order", profile, label, *(files[n].name for n in orders[label]))


if __name__ == "__main__":
    test()
    root = Path(os.environ["MALACHITE_EXPORTS"])
    if not (root / "profiles-verified").is_file():
        raise ValueError("unverified builds")
    requests = {label: read(Path(arg)) for label,arg in zip(labels,sys.argv[1:],strict=True)}
    # The independent ACK job owns the complete system image. This workflow
    # rechecks the memory pair and the system providers used by radio clients.
    system = [key(line) for line in Path(__file__).with_name("modules.load.system.6.12").read_text().splitlines()]
    reference = {"tipc_diag" if name == "diag" else name for name in requests["system"]}
    if len(system) != 61 or set(system) != reference | {"pwrseq_core"}:
        raise ValueError("system_dlkm list drift")
    for dep, consumer in (("zsmalloc","zram"), ("pwrseq_core","hci_uart")):
        if system.index(dep) >= system.index(consumer):
            raise ValueError((dep,consumer))
    for profile in ("standard","ISE"):
        build(root, profile, requests)
