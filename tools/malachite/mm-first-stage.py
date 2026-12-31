# SPDX-License-Identifier: GPL-2.0-only
"""Private build directory only. No module loading, logging of ROM data or deployment."""
import json
from pathlib import Path
import runpy
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory

here = Path(__file__).resolve().parent
layout = runpy.run_path(str(here/"display-layout.py"))
export = runpy.run_path(str(here/"display-exports.py"))["exports"]
stage = layout["stage"]
key, require, inspect = (layout[k] for k in ("key","require","inspect"))
release = stage["RELEASE"]
providers = set(("device_apc_common tinysys_scmi aee_aed vcp_status clk_common "
                 "mtk_smi_dbg mtk_smi mtk_cmdq_drv_ext").split())


def unpack(base):
    meta = json.loads((base/"partition-plan/manifest.json").read_text())
    files = layout["modules"](layout["newc"](layout["lz4"]((base/"modules.cpio.lz4").read_bytes())))
    layout["replay"](files,meta)
    return meta, files


def prepare(xm, work):
    selected = {}
    for profile in ("standard","ISE"):
        meta, files = unpack(xm/("test-"+profile))
        require(meta["profile"] == profile, "storage profile")
        for label in layout["roles"]:
            require(providers <= set(meta["load"][label]), (profile,label,"provider placement"))
        parts = {k:v for k,v in files.items() if k.endswith(".ko") and key(k) in providers}
        require(len(parts)==len(providers) and (not selected or parts==selected), "providers differ")
        selected = parts
    rows = []
    for name,data in sorted(selected.items()):
        path = work/name
        path.write_bytes(data)
        evidence = json.loads((xm/"evidence"/(key(name)+".json")).read_text())
        rows.extend(export(path,evidence["exports"]))
    (work/"providers.symvers").write_text("".join(rows))
    print("MMInfra provider exports", len(rows))


def verify(ack, work):
    lookup = {}
    build = work/"build"
    for path in (ack/"Module.symvers",work/"providers.symvers",build/"Module.symvers"):
        for line in path.read_text().splitlines():
            crc, sym, owner, *_ = line.split()
            require(sym not in lookup, sym)
            lookup[sym] = int(crc,16),Path(owner).name.replace("-","_")
    paths = layout["inventory"](build)
    require(set(paths)=={"mtk_mminfra_debug","mtk_mminfra_util"},"wrong modules")
    dependencies = {}
    for name,path in paths.items():
        info, versions = inspect(path,release)
        require(info["name"]==name and versions, name)
        deps = set()
        for sym,version in versions.items():
            crc, owner = lookup[sym]
            require(version==crc, (name,sym))
            if owner not in {"vmlinux",name}:
                deps.add(owner)
        require(deps=={v.replace("-","_") for v in info.get("depends","").split(",") if v}, name)
        dependencies[name] = deps
        print("MM_LINK",name,len(versions),*sorted(deps))
    require("mtk_mminfra_util" in dependencies["mtk_mminfra_debug"], "missing utility")
    require(lookup["mtk_mminfra_off_gipc"][1]=="mtk_mminfra_debug","missing GIPC")
    return paths, dependencies


def rehearse(xm, profile, base_report, display, system, root, paths, dependencies):
    meta, files = unpack(xm/("test-"+profile))
    prior = json.loads((base_report/(profile+".json")).read_text())
    require(prior["flashable"] is False and prior["profile"]==profile, "source report")
    raw = root/"modules"
    raw.mkdir(parents=True)
    for n,data in files.items():
        if n.endswith(".ko"):
            (raw/n).write_bytes(data)
    for n in ("zram.ko","zsmalloc.ko"):
        require(inspect(raw/n,release)[1]==inspect(system/n,release)[1],n)
        shutil.copyfile(system/n,raw/n)
    for path in list(display.glob("*.ko"))+list(paths.values()):
        dst = raw/path.name
        require(not dst.exists(),path)
        shutil.copyfile(path,dst)
        if not path.read_bytes().endswith(b"~Module signature appended~\n"):
            subprocess.run(["llvm-strip","--strip-debug","--keep-section=.BTF","--keep-section=.BTF.ext",dst],check=True)
        require(inspect(dst,release)==inspect(path,release),path)
    index = layout["inventory"](raw)
    folder,graph = layout["depmod"](root/"dep",index,sorted(index))
    for n,deps in dependencies.items():
        require(deps <= graph[n],n)
    orders = {}
    for label in layout["roles"]:
        before = prior["load"][label]
        order, missing = stage["plan"](before+["mtk_mminfra_debug"],graph)
        stage["validate"](order,graph)
        require(not missing and order==before+["mtk_mminfra_util","mtk_mminfra_debug"], label)
        require(("mediatek_cpufreq_hw" in order)==(label=="vendor_ramdisk"),label)
        require(set(paths).isdisjoint(prior["load"]["vendor"]+prior["load"]["system"]),label)
        orders[label]=order
        output = folder/("modules.load" if label=="vendor_ramdisk" else "modules.load.recovery")
        output.write_text("".join(index[k].name+"\n" for k in order))
    stage["fragment"](root,folder)
    sha = {"vendor_ramdisk/lib/modules/"+p.name:stage["digest"](p) for p in index.values()}
    fragment = root/"modules.cpio.lz4"
    restored = layout["modules"](layout["newc"](layout["lz4"](fragment.read_bytes())))
    layout["replay"](restored,dict(flashable=False,load=orders,sha256=sha))
    return dict(profile=profile,flashable=False,load=orders,baseline=prior["baseline"],
                sha256=stage["digest"](fragment),fragment_bytes=fragment.stat().st_size,
                dependencies={k:sorted(v) for k,v in dependencies.items()})


def main(ack,xm,display,system_img=None,report=None):
    with TemporaryDirectory() as tmp:
        work = Path(tmp)
        prepare(xm,work)
        build = work/"build"
        build.mkdir()
        subprocess.run(["bash",here/"mm-first-stage.sh",ack,build],check=True)
        paths,deps = verify(ack,work)
        if report is None:
            display.mkdir()
            for path in paths.values():
                shutil.copyfile(path,display/path.name)
            return
        system = layout["extract"](system_img,work/"system")
        for profile in ("standard","ISE"):
            data = rehearse(xm,profile,report,display,system,work/profile,paths,deps)
            (report/("MM-"+profile+".json")).write_text(json.dumps(data,indent=2)+"\n")
            print("MM_PLAN",profile,*(len(x) for x in data["load"].values()),data["fragment_bytes"])


if __name__=="__main__":
    if sys.argv[1:2] == ["--stage"]:
        require(len(sys.argv)==5,"expected kernel, Xiaomi tree and destination")
        main(*map(Path,sys.argv[2:]))
    else:
        require(len(sys.argv)==6,"expected five paths")
        main(*map(Path,sys.argv[1:]))
