# SPDX-License-Identifier: GPL-2.0-only
"""Bind the JOINT image readbacks to a full ACK system instead of five stand-ins."""
import hashlib
import json
from pathlib import Path
import runpy
import struct
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent
image = runpy.run_path(str(HERE / "recovery/image_set.py"))
require, key = image["require"], image["key"]
inspect = runpy.run_path(str(HERE / "check-packaging.py"))["inspect"]
release = "6.12.52-4k-g105b5745f1d7"


def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def inventory(root):
    folder = root / "lib/modules"
    paths = list(folder.glob("*.ko"))
    index = {key(p.name): p for p in paths}
    names = (folder/"modules.load").read_text().splitlines()
    order = [key(n) for n in names]
    require(len(index) == len(paths) == len(names) and set(order) == index.keys()
            and all(index[key(n)].name == n for n in names), "module inventory")
    return index, order


def walk(order, graph, resident=()):
    seen = set(resident)
    for n in order:
        require(n not in seen and graph[n] <= seen, (n, graph[n]-seen))
        seen.add(n)
    return seen


def consolidate(ack, work, out, manifest, mods, tag):
    profile = manifest["profile"]
    early = work/"roundtrip/lib/modules"
    ram = {p.name:p.read_bytes() for p in early.iterdir() if p.is_file()}
    image["replay"](ram, manifest)
    orders = dict(manifest["load"])
    graph = {n:set(record["deps"]) for n, record in mods.items()}
    normal = walk(orders["vendor_ramdisk"], graph)
    rescue = walk(orders["recovery"], graph)
    require("mediatek_cpufreq_hw" in normal-rescue, "recovery scope")
    fragment = (work/"modules.cpio.lz4").read_bytes()
    vb = (work/"vendor_boot.unsigned.test").read_bytes()
    require(vb[:8] == b"VNDRBOOT" and struct.unpack_from("<I", vb, 24)[0] == len(fragment)
            and vb[4096:4096+len(fragment)] == fragment, "vendor boot binding")
    boot = ack/"boot-v4.unsigned.test"
    image["check_boot"](boot.read_bytes(), "boot")
    system = ack/"system_dlkm.lz4.test"
    require(system.stat().st_size + 196608 <= 7241728, "system test budget")
    with tempfile.TemporaryDirectory() as temp:
        tree = Path(temp)/"system"
        subprocess.run(["fsck.erofs","--extract="+str(tree),system], check=True)
        paths, full = inventory(tree)
        names = (HERE/"modules.load.system.6.12").read_text().splitlines()
        require([paths[n].name for n in full] == names, "ACK load order")
        requested = set(orders["system"] + manifest["unresolved"]["system"])
        require(len(requested) == 60 and "diag" in requested and
                requested-{"diag"} | {"tipc_diag", "pwrseq_core"} == set(full), "ACK coverage")
        require(normal & set(full) == {"zram", "zsmalloc"}, "unexpected early/system copies")
        variants = []
        for n, path in paths.items():
            info, versions = inspect(path, release)
            graph[n] = {v.replace("-", "_") for v in info.get("depends","").split(",") if v}
            if n in mods:
                require(versions == mods[n]["imports"] and graph[n] == set(mods[n]["deps"]),
                        ("ACK provider ABI", n))
                if digest(path) != manifest["sha256"]["system_dlkm/lib/modules/"+path.name]:
                    variants.append(n)
        walk(full, graph)
        orders["system"] = full
    vendors = {}
    for cluster in (4096, 16384):
        tree = out/("check-"+str(cluster))
        paths, vendor = inventory(tree)
        require(vendor == orders["vendor"], "vendor order")
        walk(vendor, graph, normal | set(full))
        for n, path in paths.items():
            checksum = digest(path)
            require(checksum == manifest["sha256"]["vendor_dlkm/lib/modules/"+path.name],
                    ("vendor readback", n))
            if n in rescue:
                require(checksum == hashlib.sha256(ram[path.name]).hexdigest(), ("recovery copy", n))
        vendors[cluster] = digest(out/("v8-"+str(cluster)+".test"))
    report = dict(profile=profile, variant=tag, flashable=False, load=orders,
                  unresolved={k:v for k,v in manifest["unresolved"].items() if k!="system"},
                  excluded=manifest["excluded"], ack_binary_differences=sorted(variants),
                  boot=digest(boot), system_dlkm=digest(system), vendor_dlkm=vendors,
                  vendor_boot=hashlib.sha256(vb).hexdigest(),
                  recovery_vendor_copies=sorted(rescue & set(vendor)))
    target = ack.parent/"combined-reports"/tag/profile
    target.mkdir(parents=True)
    (target/"manifest.json").write_text(json.dumps(report, indent=2, sort_keys=True)+"\n")
    for label, order in orders.items():
        section = {"vendor_ramdisk":"vendor_ramdisk", "recovery":"vendor_ramdisk",
                   "vendor":"vendor_dlkm"}.get(label)
        if section:
            index = {key(Path(p).name):Path(p).name for p in manifest["sha256"]
                     if p.startswith(section+"/")}
            names = [index[n] for n in order]
        else:
            names = (HERE/"modules.load.system.6.12").read_text().splitlines()
        (target/("modules.load."+label)).write_text("\n".join(names)+"\n")
    print("Combined", tag, profile, {k:len(v) for k,v in orders.items()},
          "ACK byte differences with matching ABI", sorted(variants))
