# SPDX-License-Identifier: GPL-2.0-only
"""Rehearse the four additional display modules on the Xiaomi baseline only."""
import json
from pathlib import Path
import runpy
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory

here = Path(__file__).resolve().parent
sys.path.insert(0, str(here/"recovery"))
from replay_vendor import key, lz4, modules, newc, replay, require

stage = runpy.run_path(str(here/"stage-ramdisk.py"))
digest = stage["digest"]
release = stage["RELEASE"]
inspect = stage["preflight"]["inspect"]
roles = ("vendor_ramdisk", "recovery")


def depmod(root, paths, order):
    folder = root/"lib/modules"/release
    folder.mkdir(parents=True)
    for path in paths.values():
        (folder/path.name).hardlink_to(path)
    (folder/"modules.order").write_text("".join(paths[k].name+"\n" for k in order))
    for name in ("modules.builtin", "modules.builtin.modinfo"):
        (folder/name).touch()
    subprocess.run(["depmod", "-b", root, release], check=True)
    graph = {}
    for row in (folder/"modules.dep").read_text().splitlines():
        name, deps = row.split(":", 1)
        graph[key(name)] = set(map(key, deps.split()))
    require(graph.keys() == paths.keys(), "depmod inventory")
    return folder, graph


def extract(img, tree):
    subprocess.run(["fsck.erofs","--extract="+str(tree), img], check=True)
    folder = tree/"lib/modules"
    require(not any(p.is_symlink() for p in tree.rglob("*")), "unexpected symlink")
    return folder


def inventory(folder):
    paths = list(folder.glob("*.ko"))
    index = {key(p.name):p for p in paths}
    require(len(paths) == len(index), "duplicate module")
    return index


def stage_profile(xm, profile, ack, linked, dest, report):
    base = xm/("test-"+profile)
    plan = base/"partition-plan"
    meta = json.loads((plan/"manifest.json").read_text())
    orig = modules(newc(lz4((base/"modules.cpio.lz4").read_bytes())))
    replay(orig, meta)
    raw = dest/"early"
    raw.mkdir(parents=True)
    for name, data in orig.items():
        if name.endswith(".ko"):
            (raw/name).write_bytes(data)
    for n in ("zram.ko","zsmalloc.ko"):
        # The system image owns both canonical files, including any signatures.
        first = inspect(raw/n, release)
        system = inspect(ack/n, release)
        require(first[1] == system[1] and all(first[0][k] == system[0][k]
                for k in ("name","vermagic","depends")), "memory ABI "+n)
        shutil.copyfile(ack/n, raw/n)
    for path in linked.glob("*.ko"):
        require(not (raw/path.name).exists(), path)
        target = raw/path.name
        shutil.copyfile(path,target)
        if not path.read_bytes().endswith(b"~Module signature appended~\n"):
            subprocess.run(["llvm-strip","--strip-debug","--keep-section=.BTF",
                            "--keep-section=.BTF.ext", target],check=True)
        require(inspect(target,release) == inspect(path,release), path)
    early = inventory(raw)
    folder, graph = depmod(dest/"ram",early,sorted(early))
    orders = {}
    for label in roles:
        before = meta["load"][label]
        order, missing = stage["plan"](before+["mtk_dpc_v2"],graph)
        stage["validate"](order,graph)
        require(not missing and order[:len(before)] == before, "changed baseline prefix")
        orders[label] = order
        name = "modules.load" if label == roles[0] else "modules.load.recovery"
        (folder/name).write_text("".join(early[n].name+"\n" for n in order))
    stage["fragment"](dest,folder)
    restored = modules(newc(lz4((dest/"modules.cpio.lz4").read_bytes())))
    hashes = {"vendor_ramdisk/lib/modules/"+p.name:digest(p) for p in early.values()}
    replay(restored, dict(flashable=False, load=orders, sha256=hashes))
    for n in ("zram.ko","zsmalloc.ko"):
        require(restored[n] == (ack/n).read_bytes(), "system/fragment difference")

    tree = dest/"vendor"
    vendor = extract(plan/"vendor_dlkm.lz4.img",tree)
    paths = inventory(vendor)
    expected = {Path(k).name:v for k,v in meta["sha256"].items() if k.startswith("vendor_dlkm/")}
    require({p.name:digest(p) for p in paths.values()} == expected, "vendor baseline")
    overlap = paths.keys() & set(orders[roles[0]])
    require(overlap == {"mtk_mmdvfs_debug_v3"}, "unexpected promotion")
    for n in overlap:
        require(digest(paths[n]) == digest(early[n]), "conflicting promotion")
        paths.pop(n).unlink()
    order = [n for n in meta["load"]["vendor"] if n not in overlap]
    require(set(order) == paths.keys(), "vendor ownership")
    orders["vendor"] = order
    generated, _ = depmod(dest/"vendor-deps", paths, order)
    for name in ("modules.dep","modules.alias","modules.softdep"):
        shutil.copyfile(generated/name,vendor/name)
    shutil.copyfile(generated/"modules.order",vendor/"modules.load")
    img = dest/"vendor.test"
    subprocess.run(["mkfs.erofs","-T","0","-zlz4hc,12","-C","4096",img,tree],check=True)
    require(img.stat().st_size <= 17719296, "vendor budget")
    read = extract(img,dest/"readback")
    require({p.name:digest(p) for p in read.iterdir()} ==
            {p.name:digest(p) for p in vendor.iterdir()}, "vendor EROFS")
    systems = inventory(ack)
    orders["system"] = list(map(key,(ack/"modules.load").read_text().splitlines()))
    require(len(orders["system"]) == len(systems) == 61 and
            set(orders["system"]) == systems.keys(), "ACK system order")
    resident = {n:early[n] for n in orders[roles[0]]}
    require(resident.keys() & systems.keys() == {"zram","zsmalloc"}, "system overlap")
    normal = list(dict.fromkeys(orders[roles[0]] + orders["system"] + order))
    all_files = resident | systems | inventory(read)
    _, resolved = depmod(dest/"all", all_files, normal)
    stage["validate"](normal,resolved)
    for n,p in all_files.items():
        deps = inspect(p,release)[0].get("depends","")
        needed = {x.replace("-","_") for x in deps.split(",") if x}
        require(needed <= resolved[n], ("missing normal providers",n,needed-resolved[n]))
    record = dict(profile=profile, flashable=False, baseline="Xiaomi without V8 or JOINT",
                  load=orders, fragment=digest(dest/"modules.cpio.lz4"), vendor_dlkm=digest(img),
                  normal_unique=len(normal), vendor_bytes=img.stat().st_size,
                  fragment_bytes=(dest/"modules.cpio.lz4").stat().st_size,
                  pending_vendor=meta["unresolved"]["vendor"])
    report.mkdir(parents=True,exist_ok=True)
    (report/(profile+".json")).write_text(json.dumps(record,indent=2)+"\n")
    print("DISPLAY_LAYOUT",profile,len(normal),len(orders["recovery"]),img.stat().st_size)


def main(xm, linked, system, report):
    with TemporaryDirectory(dir=linked) as tmp:
        root = Path(tmp)
        ack = extract(system,root/"system")
        for profile in ("standard","ISE"):
            stage_profile(xm,profile,ack,linked,root/profile,report)


if __name__ == "__main__":
    main(*map(Path,sys.argv[1:]))
