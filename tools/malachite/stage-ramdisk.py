#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0
"""Build test-only module fragments from the audited 6.12 ELF files."""
import hashlib
import json
import os
from pathlib import Path
import runpy
import shutil
import subprocess
import sys

preflight = runpy.run_path(str(Path(__file__).with_name("check-packaging.py")))
RELEASE = "6.12.52-4k-g105b5745f1d7"


def key(path):
    return Path(path).stem.replace("-", "_")


# On MT6878 the UFS host consumes a DT PHY, not an exported ELF symbol.
# Keep board ordering constraints separate from the modpost/depmod graph.
BOARD_BEFORE = {
    "ufs_mediatek_mod": ("phy_mtk_ufs",),
    # Explicit pre: softdeps that have matching providers on this board.
    "gz_tz_system": ("gz_irq_mod", "gz_virtio_mod"),
    "mtk_sec_heap": ("apusys",),
}


def plan(requests, graph):
    # Preserve the first request for each module and insert its providers first.
    ordered, visiting, done = [], set(), set()

    def add(name):
        if name in done:
            return
        if name in visiting or name not in graph:
            raise ValueError(f"cycle or unavailable dependency: {name}")
        visiting.add(name)
        for provider in BOARD_BEFORE.get(name, ()):
            add(provider)
        for provider in sorted(graph[name]):
            add(provider)
        visiting.remove(name)
        done.add(name)
        ordered.append(name)

    for name in requests:
        if name in graph:
            add(name)
    return ordered, sorted(set(requests) - done)


def validate(order, graph):
    seen = set()
    for name in order:
        if name in seen or name not in graph or not graph[name] <= seen:
            raise ValueError(f"bad load sequence at {name}")
        for provider in BOARD_BEFORE.get(name, ()):
            if provider not in seen:
                raise ValueError(f"{provider} must precede {name}")
        seen.add(name)


def test_plan():
    for client, providers in BOARD_BEFORE.items():
        isolated = {n: set() for n in (client, *providers)}
        actual, pending = plan([client, *providers], isolated)
        if actual != [*providers, client] or pending:
            raise AssertionError((client, actual, pending))
        validate(actual, isolated)
    host, phy = "ufs_mediatek_mod", "phy_mtk_ufs"
    storage = {host: set(), phy: {"clock"}, "clock": set()}
    for requests in ([host, phy], [phy, host], [host]):
        order, missing = plan(requests, storage)
        if order != ["clock", phy, host] or missing:
            raise AssertionError((order, missing))
        validate(order, storage)
    for bad in ({host: set()}, {host: set(), phy: {host}}):
        try:
            plan([host], bad)
        except ValueError:
            continue
        raise AssertionError(bad)
    try:
        validate(["clock", host, phy], storage)
    except ValueError:
        pass
    else:
        raise AssertionError("host accepted before PHY")
    graph = {"host": {"bus"}, "bus": set()}
    order, missing = plan(["host", "host", "other"], graph)
    if order != ["bus", "host"] or missing != ["other"]:
        raise ValueError("unstable request handling")
    for bad in (["host"], ["host", "bus"], ["bus", "bus"], ["unknown"]):
        try:
            validate(bad, graph)
        except ValueError:
            continue
        raise AssertionError(bad)
    for bad in ({"bus": {"host"}}, {"bus": {"bus"}}):
        try:
            plan(["bus"], bad)
        except ValueError:
            continue
        raise AssertionError(bad)


def evidence(root):
    return {f.stem: json.loads(f.read_text()) for f in (root / "evidence").glob("*.json")}


def inventory(root):
    files = {}
    for path in (root / "binaries").glob("*.ko"):
        if key(path) in files:
            raise ValueError(f"duplicate binary {path}")
        if digest(path) != path.with_suffix(".ko.sha256").read_text().strip():
            raise ValueError(f"ELF changed after audit: {path}")
        files[key(path)] = path
    if files.keys() != evidence(root).keys():
        raise ValueError("ELF inventory differs from audited set")
    return files


def digest(path):
    with path.open("rb") as src:
        return hashlib.file_digest(src, "sha256").hexdigest()


def fragment(work, modules):
    tree = work / "fragment"
    folder = tree / "lib/modules"
    folder.mkdir(parents=True)
    for path in modules.iterdir():
        if path.name.endswith(".ko") or path.name in {
                "modules.dep", "modules.alias", "modules.softdep",
                "modules.load", "modules.load.recovery"}:
            os.link(path, folder / path.name)
    entries = sorted(p.relative_to(tree).as_posix() for p in tree.rglob("*"))
    for name in entries:
        os.utime(tree / name, (0, 0))
    raw = work / "modules.cpio"
    with raw.open("wb") as out:
        subprocess.run(["cpio", "--quiet", "-o", "-H", "newc", "--reproducible",
                        "--owner=0:0"], cwd=tree, input=("\n".join(entries)+"\n").encode(),
                       stdout=out, check=True)
    archive = work / "modules.cpio.lz4"
    subprocess.run(["lz4", "-l", "-q", raw, archive], check=True)
    unpack = work / "roundtrip"
    unpack.mkdir()
    decoded = work / "decoded"
    subprocess.run(["lz4", "-dq", archive, decoded], check=True)
    if digest(decoded) != digest(raw):
        raise ValueError("LZ4 mismatch")
    with decoded.open("rb") as src:
        subprocess.run(["cpio", "-idm", "--quiet", "--no-absolute-filenames"],
                       cwd=unpack, stdin=src, check=True)
    original = {p.relative_to(tree): digest(p) for p in tree.rglob("*") if p.is_file()}
    restored = {p.relative_to(unpack): digest(p) for p in unpack.rglob("*") if p.is_file()}
    if original != restored:
        raise ValueError("fragment content mismatch")
    print(work.name, "ramdisk test", len(original), "files,", archive.stat().st_size,
          "bytes, SHA256", digest(archive), "module fragment only")


def stage_module(src, dest, evidence):
    name = key(src)
    shutil.copyfile(src, dest)
    if digest(dest) != src.with_suffix(".ko.sha256").read_text().strip():
        raise ValueError(f"staged content mismatch: {name}")
    with src.open("rb") as stream:
        stream.seek(-28, os.SEEK_END)
        signed = stream.read().endswith(b"~Module signature appended~\n")
    # Keep signed inputs byte-identical. Separate only debug information
    # from unsigned staging copies, preserving BTF and loadable sections.
    if not signed:
        subprocess.run(["llvm-strip", "--strip-debug", "--keep-section=.BTF",
                        "--keep-section=.BTF.ext", dest], check=True)
    info, versions = preflight["inspect"](dest, RELEASE)
    if (info, versions) != preflight["inspect"](src, RELEASE):
        raise ValueError(f"metadata changed while removing debug sections: {name}")
    if versions != evidence["imports"] or info["name"] != name:
        raise ValueError(f"staged ABI or name mismatch: {src}")
    if digest(src) != src.with_suffix(".ko.sha256").read_text().strip():
        raise ValueError(f"source changed during staging: {src}")
    if signed and digest(src) != digest(dest):
        raise ValueError(f"signed module changed: {src}")


def build(root, profile, requests, ack):
    work = root / ("test-" + profile)
    mods = evidence(root)
    files = inventory(root)
    if profile == "standard":
        for name in ("ise_lpm", "mtk_ise_mailbox"):
            del mods[name], files[name]
        mods.update(evidence(root / "standard"))
        files.update(inventory(root / "standard"))
    graph = {n: set(v["deps"]) for n, v in mods.items()}
    modules = work / "lib/modules" / RELEASE
    modules.mkdir(parents=True)
    selected = set()
    for label, names in requests.items():
        order, missing = plan(names, graph)
        validate(order, graph)
        if not {"ufs_mediatek_mod", "mtk_mmc", "zram", "zsmalloc"} <= set(order):
            raise ValueError("missing storage or memory pair")
        selected.update(order)
        text = "".join(files[n].name + "\n" for n in order)
        (work / ("modules.load." + label)).write_text(text)
        (modules / ("modules.load" if label == "vendor_ramdisk" else "modules.load.recovery")).write_text(text)
        (work / ("missing." + label)).write_text("\n".join(missing) + "\n")
        print(profile, label, "staged", len(order), "unresolved requests", len(missing), *missing)
    raw_size = 0
    for name in sorted(selected):
        src = files[name]
        dest = modules / src.name
        raw_size += src.stat().st_size
        stage_module(src, dest, mods[name])
    print(profile, "module bytes before/after", raw_size,
          sum(f.stat().st_size for f in modules.glob("*.ko")))
    # Exercise both copies of the memory pair without selecting a system load list.
    (work / "vendor_ramdisk").symlink_to(modules)
    (work / "system_dlkm").mkdir()
    (work / "modules.load.system").write_text("zsmalloc.ko\nzram.ko\n")
    for name in ("zsmalloc.ko", "zram.ko"):
        shutil.copyfile(modules / name, work / "system_dlkm" / name)
    preflight["check_memory"](work, ack)
    for name in ("modules.order", "modules.builtin", "modules.builtin.modinfo"):
        (modules / name).touch()
    subprocess.run(["depmod", "-b", work, RELEASE], check=True)
    links = {}
    for line in (modules / "modules.dep").read_text().splitlines():
        path, deps = line.split(":", 1)
        links[key(path)] = {key(d) for d in deps.split()}
    if links.keys() != selected:
        raise ValueError("depmod changed the inventory")
    for name in selected:
        if not graph[name] <= links[name]:
            raise ValueError(f"depmod missed providers for {name}: {graph[name] - links[name]}")
    fragment(work, modules)


if __name__ == "__main__":
    test_plan()
    root = Path(os.environ["MALACHITE_EXPORTS"]).resolve()
    if not (root / "profiles-verified").is_file():
        raise ValueError("both UFS profiles must pass the ABI audit")
    lists = {label: [key(x) for x in Path(arg).read_text().splitlines()]
             for label, arg in zip(("vendor_ramdisk", "recovery"), sys.argv[1:3], strict=True)}
    for profile in ("standard", "ISE"):
        build(root, profile, lists, Path(sys.argv[3]))
