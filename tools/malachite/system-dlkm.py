#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0
"""Stage an unsigned system_dlkm test image from the pinned in-tree ACK build."""
import hashlib
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile


def output(*args):
    return subprocess.check_output(args, text=True).strip()


def key(path):
    return Path(path).stem.replace("-", "_")


def resolve(requests, graph):
    ordered, visiting, done = [], set(), set()

    def add(name):
        if name in done:
            return
        if name not in graph or name in visiting:
            raise ValueError(f"missing or cyclic ACK dependency: {name}")
        visiting.add(name)
        for dep in sorted(graph[name]):
            add(dep)
        visiting.remove(name)
        done.add(name)
        ordered.append(name)

    for name in requests:
        add(name)
    return ordered


def main(kernel, reference, tmp):
    release = (kernel / "include/config/kernel.release").read_text().strip()
    if release != "6.12.52-4k-g105b5745f1d7":
        raise ValueError(release)
    paths = {}
    for line in (kernel / "modules.order").read_text().splitlines():
        path = kernel / Path(line).with_suffix(".ko")
        if not path.is_file() or key(path) in paths:
            raise ValueError(path)
        paths[key(path)] = path
    requests = [key(n) for n in reference.read_text().splitlines()]
    if len(set(requests)) != 60 or len(requests) != 60 or requests.count("diag") != 1:
        raise ValueError("review system list")
    if paths["tipc_diag"] != kernel / "net/tipc/tipc_diag.ko" or "tipc_diag-y" not in (kernel / "net/tipc/Makefile").read_text():
        raise ValueError("review TIPC diagnostic module")
    requests[requests.index("diag")] = "tipc_diag"
    print("Unmatched system requests", sorted(set(requests)-paths.keys()), flush=True)
    graph = {}
    for n,path in paths.items():
        deps = output("modinfo", "-F", "depends", path)
        graph[n] = {v.replace("-", "_") for v in deps.split(",") if v}
    order = resolve(requests, graph)
    symbols = {}
    for row in (kernel / "Module.symvers").read_text().splitlines():
        crc, sym, owner, *_ = row.split()
        symbols[sym] = int(crc,16), key(owner)
    modules = tmp / "depmod/lib/modules" / release
    modules.mkdir(parents=True)
    total = 0
    for n in order:
        path = paths[n]
        if output("modinfo","-F","vermagic",path).split()[0] != release:
            raise ValueError(path)
        if "AArch64" not in output("llvm-readelf","-h",path):
            raise ValueError(path)
        versions = output("modprobe","--show-modversions",path)
        providers = set()
        for row in versions.splitlines():
            crc,sym = row.split()
            expected,owner = symbols[sym]
            if expected != int(crc,16):
                raise ValueError((n,sym))
            if owner != "vmlinux":
                providers.add(owner)
            total += 1
        if not versions or providers != graph[n]:
            raise ValueError((n,providers,graph[n]))
        dest = modules / path.name
        shutil.copyfile(path,dest)
        with dest.open("rb") as src:
            src.seek(-28,2)
            signed = src.read().endswith(b"~Module signature appended~\n")
        if not signed:
            subprocess.run(["llvm-strip","--strip-debug","--keep-section=.BTF",
                            "--keep-section=.BTF.ext",dest],check=True)
        if output("modprobe","--show-modversions",dest) != versions:
            raise ValueError(dest)
    for name in ("modules.builtin","modules.builtin.modinfo"):
        shutil.copyfile(kernel / name,modules / name)
    names = "".join(paths[n].name+"\n" for n in order)
    (modules / "modules.order").write_text(names)
    (modules / "modules.load").write_text(names)
    subprocess.run(["depmod","-b",tmp / "depmod",release],check=True)
    resolved = {}
    for row in (modules / "modules.dep").read_text().splitlines():
        name,deps = row.split(":",1)
        resolved[key(name)] = {key(d) for d in deps.split()}
    if resolved.keys() != set(order) or any(not graph[n] <= resolved[n] for n in order):
        raise ValueError("depmod disagrees with ACK")
    folder = tmp / "system_dlkm/lib/modules"
    folder.mkdir(parents=True)
    for src in modules.iterdir():
        if src.suffix == ".ko" or src.name in ("modules.dep","modules.alias","modules.softdep","modules.load"):
            shutil.copyfile(src,folder / src.name)
    image = tmp / "system_dlkm.img"
    subprocess.run(["mkfs.erofs","-T","0",image,tmp / "system_dlkm"],check=True)
    dest = tmp / "unpacked"
    subprocess.run(["fsck.erofs","--extract="+str(dest),image],check=True)

    def hashes(root):
        return {p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in root.iterdir()}

    if hashes(folder) != hashes(dest / "lib/modules"):
        raise ValueError("EROFS readback")
    print("Verified system_dlkm",len(requests),"requests",len(order),"modules",total,
          "versioned imports",image.stat().st_size,"bytes")
    print("Additional providers", sorted(set(order)-set(requests)))
    print("System order", *names.splitlines())
    import os
    if os.getenv("XM_TEST_OUTPUT"):
        compressed = Path(os.environ["XM_TEST_OUTPUT"]) / "system_dlkm.lz4.test"
        restored = tmp / "lz4-check"
        # Keep the LZ4 decoder and 4 KiB blocks. Spend more time on host
        # compression to leave room for partition metadata and AVB.
        subprocess.run(["mkfs.erofs", "-T", "0", "-zlz4hc,12", compressed,
                        tmp / "system_dlkm"], check=True)
        subprocess.run(["fsck.erofs", "--extract="+str(restored), compressed], check=True)
        if hashes(folder) != hashes(restored / "lib/modules"):
            raise ValueError("LZ4 EROFS readback failed")
        print("Verified compressed system layout", compressed.stat().st_size, "bytes")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp:
        main(Path(sys.argv[1]),Path(sys.argv[2]),Path(tmp))
