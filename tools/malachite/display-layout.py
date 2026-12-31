# SPDX-License-Identifier: GPL-2.0-only
"""Rebuild independent display and MMInfra layout trials."""
import json
import os
from pathlib import Path
import runpy
import shutil
import struct
import subprocess
import sys
from tempfile import TemporaryDirectory

here = Path(__file__).resolve().parent
sys.path.insert(0, str(here/"recovery"))
from image_set import aligned, check_boot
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


def stage_profile(xm, profile, ack, linked, dest, report, joint_plan=None, control=None, extended=False, storage=False, legacy_dpc=False):
    base = xm/("test-"+profile)
    plan = joint_plan or base/"partition-plan"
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
    additions = list(linked.glob("*.ko"))
    pair = ["mtk_mminfra_util", "mtk_mminfra_debug"]
    if control is not None:
        mm = inventory(linked/"mm")
        require(set(mm)==set(pair), "incomplete MMInfra input")
        additions.extend(mm.values())
    candidates = ["rt4831a_drv","aee_rs","mtk_wp","aee_hangdet","isee_ffa"]
    if extended:
        extra = inventory(linked/"early")
        verified = json.loads((linked/"early/verified.json").read_text())
        require(verified["flashable"] is False and
                set(extra)==set(candidates)==set(verified["modules"]), "early inventory")
        additions.extend(extra.values())
    if storage:
        require(extended and joint_plan and control, "missing EARLY-JOINT control")
        candidates = ["cpq", "mi_memory"]
        ports = inventory(linked/"storage")
        abi = json.loads((linked/"storage/verified.json").read_text())
        require(abi["flashable"] is False and abi["release"] == release and
                set(ports) == set(candidates) == set(abi["modules"]), "storage inventory")
        for n, path in ports.items():
            info, versions = inspect(path, release)
            require(info["name"] == n and not info.get("depends") and
                    sorted(versions) == abi["modules"][n], n)
        additions.extend(ports.values())
    removed = {"mtk_vdisp_v2", "mtk_dpc_v2"}
    if legacy_dpc:
        require(storage and removed <= {key(path.name) for path in additions}, "DPC control")
        additions = [path for path in additions if key(path.name) not in removed]
        v1 = linked/"dpc-v1"
        trial = json.loads((v1/"verified.json").read_text())
        require(trial["flashable"] is False and trial["release"] == release and
                set(inventory(v1)) == {"mtk_dpc"}, "DPC v1 inventory")
        additions.append(v1/"mtk_dpc.ko")
    for path in additions:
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
        if storage:
            prior = control["load"][label]
            if legacy_dpc:
                prior = ["mtk_dpc" if n == "mtk_dpc_v2" else n
                         for n in prior if n != "mtk_vdisp_v2"]
                require(removed.isdisjoint(graph) and
                        set(trial["dependencies"]) <= graph["mtk_dpc"], "DPC v1 providers")
            requests = prior + candidates
            require(prior.index("phy_mtk_ufs") < prior.index("ufs_mediatek_mod"),
                    "UFS provider sequence")
            require(all(not graph[n] for n in candidates), "storage providers")
        elif extended:
            prior = control["load"][label]
            require(prior[:len(before)]==before and prior[-2:]==pair, "MM control")
            requests = prior + candidates[1:]
            requests.insert(prior.index("leds_mtk_disp"), candidates[0])
        else:
            requests = before + ["mtk_dpc_v2"] + (pair[-1:] if control is not None else [])
        order, missing = stage["plan"](requests,graph)
        stage["validate"](order,graph)
        require(not missing, missing)
        if extended:
            require(order == requests and [n for n in order if n not in candidates]==prior,
                    (label,"changed control ordering"))
            for n in ([] if storage else candidates):
                require(set(verified["modules"][n]["dependencies"]) <= graph[n],n)
        else:
            require(order[:len(before)]==before,"changed baseline prefix")
            if control is not None:
                require(order==control["load"][label]+pair, ("MMInfra order",label))
        if control is not None:
            for n in pair + (candidates if extended else []):
                deps = inspect(early[n],release)[0].get("depends","")
                needed = {k.replace("-","_") for k in deps.split(",") if k}
                require(needed <= graph[n] <= set(order[:order.index(n)]), (label,n))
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
    vendor = extract(plan/("v8-4096.test" if joint_plan else "vendor_dlkm.lz4.img"),tree)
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
    record = dict(profile=profile, flashable=False, baseline="JOINT" if joint_plan else "Xiaomi without V8 or JOINT",
                  load=orders, fragment=digest(dest/"modules.cpio.lz4"), vendor_dlkm=digest(img),
                  normal_unique=len(normal), vendor_bytes=img.stat().st_size,
                  fragment_bytes=(dest/"modules.cpio.lz4").stat().st_size,
                  pending_vendor=meta["unresolved"]["vendor"])
    if joint_plan:
        require(not record["pending_vendor"] and {"fpsgo","migt","mi_schedule","metis"} <= set(order),
                "incomplete JOINT trial")
        fixture = with_fragment((base/"vendor_boot.unsigned.test").read_bytes(),
                                (base/"modules.cpio.lz4").read_bytes(),
                                (dest/"modules.cpio.lz4").read_bytes())
        vb = dest/"vendor_boot.test"
        vb.write_bytes(fixture)
        require(vb.read_bytes() == fixture, "vendor_boot readback")
        record.update(vendor_boot=digest(vb), vendor_boot_bytes=len(fixture))
    if control is not None:
        delta = candidates if extended else pair
        for role in ("system","vendor"):
            require(orders[role] == control["load"][role] and not set(delta).intersection(orders[role]),role)
        require(len(normal)==control["normal_unique"]+len(delta)-int(legacy_dpc) and
                record["fragment"] != control["fragment"] and
                record["vendor_boot"] != control["vendor_boot"], "first-stage delta")
        record["control"] = "MM-JOINT" if extended else "DISPLAY-JOINT"
        record["added"] = delta
        if extended:
            record["modules"] = verified["modules"]
            record["filenames"] = {n:all_files[n].name for n in normal}
            record["filenames"].update({n:early[n].name for n in orders["recovery"]})
    if storage:
        record.update(control="EARLY-JOINT", storage_imports=abi["modules"])
        require(all(record["filenames"][n] == f for n,f in control["filenames"].items()
                    if not legacy_dpc or n not in removed),
                "changed module filenames")
        require(record["vendor_bytes"] == control["vendor_bytes"], "vendor size changed")
        # Recheck the actual FF-A provider and all five consumers after EROFS readback.
        exports = runpy.run_path(str(here/"display-exports.py"))["exports"]
        evidence = json.loads((xm/"evidence/ffa_v11.json").read_text())["exports"]
        require(list(exports(all_files["ffa_v11"], evidence)), "FF-A provider")
        clients = {}
        for n in ("mitee", "mcDrvModule_ffa", "isee_ffa", "gz_main_mod", "tmem_ffa"):
            versions = inspect(all_files[n], release)[1]
            used = versions.keys() & evidence.keys()
            require("ffa_driver_register" in used and "ffa_v11" in resolved[n] and
                    all(versions[k] == evidence[k] for k in used), ("FF-A", n))
            clients[n] = sorted(used)
        for role in roles:
            seq = orders[role]
            require("ffa_v10" not in seq and all(seq.index("ffa_v11") < seq.index(n)
                    for n in ("mitee", "mcDrvModule_ffa", "isee_ffa")), role)
        record["ffa_clients"] = clients
        panels = runpy.run_path(str(here/"check_panels.py"))["PANELS"]
        routes = ["panel_o16u_"+v+"_dsc_vdo" for v in panels]
        optional = {"8250_mtk":"uarthub_drv", "leds_mtk_disp":"mediatek_drm_gateic"}
        record["board_deps"] = {}
        for n, old in optional.items():
            require(old not in graph[n] and old not in resolved[n], (n, old))
            record["board_deps"][n] = sorted(graph[n])
        for role in roles:
            seq = orders[role]
            require([n for n in seq if n.startswith("panel_o16u_")] == routes and
                    set(optional) <= set(seq) and seq.index("rt4831a_drv") < seq.index("leds_mtk_disp"),
                    ("board routes", role))
        if legacy_dpc:
            record.update(dpc=trial, removed=sorted(removed), added=candidates+["mtk_dpc"])
    if legacy_dpc and os.getenv("MALACHITE_REPLAY_DIR"):
        # Export only build outputs already checked above. No ROM data or keys.
        out = Path(os.environ["MALACHITE_REPLAY_DIR"])/("test-"+profile)
        part = out/"partition-plan"
        part.mkdir(parents=True)
        shutil.copyfile(dest/"modules.cpio.lz4", out/"modules.cpio.lz4")
        shutil.copyfile(img, part/"vendor_dlkm.lz4.img")
        manifest = dict(record, sha256=hashes, variant="DPC1-JOINT")
        (part/"manifest.json").write_text(json.dumps(manifest,indent=2)+"\n")
    report.mkdir(parents=True,exist_ok=True)
    (report/(profile+".json")).write_text(json.dumps(record,indent=2)+"\n")
    print("DISPLAY_LAYOUT",profile,len(normal),len(orders["recovery"]),img.stat().st_size)


def with_fragment(image, previous, current):
    """Change only the DLKM payload and size fields in the one-fragment CI fixture."""
    magic, version, page, _, _, size = struct.unpack_from("<8s5I",image)
    header, dt, _, total, count, stride, cfg = struct.unpack_from("<IIQ4I",image,2096)
    require((magic,version,page,size,header,total,count,stride) ==
            (b"VNDRBOOT",4,4096,len(previous),2128,108,1,108), "expected single CI DLKM")
    start = page+aligned(size)
    table = start+aligned(dt)
    require(dt and previous and current and image[page:page+size] == previous and
            len(image) == table+page+aligned(cfg), "source fixture")
    require(struct.unpack_from("<III32s",image,table) ==
            (size,0,3,b"modules".ljust(32,b"\0")), "DLKM table")
    new = bytearray(image[:page]+current+bytes(-len(current)%page)+image[start:])
    new_table = page+aligned(len(current))+aligned(dt)
    struct.pack_into("<I",new,24,len(current))
    struct.pack_into("<I",new,new_table,len(current))
    require(len(new) <= 67039232 and new[page:page+len(current)] == current and
            new[new_table+4:] == image[table+4:] and
            new[page+aligned(len(current)):new_table] == image[start:table], "rebuilt v4 fixture")
    return bytes(new)


def joint(work, plan, fixtures, linked, profile):
    boot = fixtures/"boot-v4.unsigned.test"
    check_boot(boot.read_bytes(), "boot")
    system = fixtures/"system_dlkm.lz4.test"
    report = fixtures.parent/"combined-reports"/"DISPLAY-JOINT"
    with TemporaryDirectory(dir=linked) as tmp:
        root = Path(tmp)
        ack = extract(system,root/"system")
        stage_profile(work.parent,profile,ack,linked,root/profile,report,plan)
        path = report/(profile+".json")
        record = json.loads(path.read_text())
        record.update(boot=digest(boot),system_dlkm=digest(system))
        path.write_text(json.dumps(record,indent=2)+"\n")
        mm_report = report.parent/"MM-JOINT"
        stage_profile(work.parent,profile,ack,linked,root/("mm-"+profile),mm_report,plan,record)
        mm_path = mm_report/path.name
        result = json.loads(mm_path.read_text())
        result.update(boot=digest(boot),system_dlkm=digest(system))
        mm_path.write_text(json.dumps(result,indent=2)+"\n")
        full = report.parent/"EARLY-JOINT"
        stage_profile(work.parent,profile,ack,linked,root/("early-"+profile),full,plan,result,True)
        final = json.loads((full/path.name).read_text())
        final.update(boot=digest(boot),system_dlkm=digest(system))
        require(all(final[k]==result[k] for k in ("boot","system_dlkm")), "ACK changed")
        (full/path.name).write_text(json.dumps(final,indent=2)+"\n")
        print("EARLY_JOINT",profile,final["normal_unique"],final["vendor_boot_bytes"])
        storage = report.parent/"STORAGE-JOINT"
        stage_profile(work.parent, profile, ack, linked, root/("storage-"+profile),
                      storage, plan, final, extended=True, storage=True)
        output = storage/path.name
        combined = json.loads(output.read_text())
        combined.update(boot=digest(boot), system_dlkm=digest(system))
        require(all(combined[k] == final[k] for k in ("boot", "system_dlkm")), "ACK changed")
        output.write_text(json.dumps(combined, indent=2)+"\n")
        print("STORAGE_JOINT", profile, combined["normal_unique"], combined["vendor_boot_bytes"])
        alt = report.parent/"DPC1-JOINT"
        stage_profile(work.parent, profile, ack, linked, root/("dpc1-"+profile),
                      alt, plan, final, extended=True, storage=True, legacy_dpc=True)
        variant = json.loads((alt/path.name).read_text())
        variant.update(boot=digest(boot), system_dlkm=digest(system))
        require(all(variant[k] == combined[k] for k in
                    ("boot","system_dlkm","storage_imports","ffa_clients")), "variant inputs")
        (alt/path.name).write_text(json.dumps(variant,indent=2)+"\n")
        print("DPC1_JOINT",profile,variant["normal_unique"],variant["vendor_boot_bytes"])


def main(xm, linked, system, report):
    with TemporaryDirectory(dir=linked) as tmp:
        root = Path(tmp)
        ack = extract(system,root/"system")
        for profile in ("standard","ISE"):
            stage_profile(xm,profile,ack,linked,root/profile,report)


if __name__ == "__main__":
    main(*map(Path,sys.argv[1:]))
