# SPDX-License-Identifier: GPL-2.0-only
"""Stage two storage candidates after the seven display/MMInfra additions and five early clients."""
from pathlib import Path
import json
import runpy
import shutil
import subprocess
import sys
import tempfile

here = Path(__file__).resolve().parent
early = runpy.run_path(str(here.parent/"early-candidates.py"))
mm = early["mm"]
layout = mm["layout"]
stage = layout["stage"]
require, inspect = mm["require"], mm["inspect"]
pair = ["cpq","mi_memory"]


def extend(work, control, modules, profile):
    source = work/profile/"raw"
    dest = work/("storage-"+profile)
    raw = dest/"modules"
    shutil.copytree(source,raw)
    for name in pair:
        src = modules/(name+".ko")
        dst = raw/src.name
        require(not dst.exists(), name)
        shutil.copyfile(src,dst)
        if not src.read_bytes().endswith(b"~Module signature appended~\n"):
            subprocess.run(["llvm-strip","--strip-debug","--keep-section=.BTF",
                            "--keep-section=.BTF.ext",dst],check=True)
        require(inspect(src,mm["release"])==inspect(dst,mm["release"]),name)
    index = layout["inventory"](raw)
    folder,graph = layout["depmod"](dest/"dep",index,sorted(index))
    require(all(not graph[n] for n in pair),"unexpected external provider")
    orders = {}
    for role in layout["roles"]:
        before = control["load"][role]
        order, missing = stage["plan"](before+pair,graph)
        require(not missing and order==before+pair,(profile,role))
        require(order.index("phy_mtk_ufs") < order.index("ufs_mediatek_mod") <
                order.index("mi_memory"),"storage sequence")
        stage["validate"](order,graph)
        orders[role] = order
        target = folder/("modules.load" if role=="vendor_ramdisk" else "modules.load.recovery")
        target.write_text("".join(index[n].name+"\n" for n in order))
    stage["fragment"](dest,folder)
    frag = dest/"modules.cpio.lz4"
    files = layout["modules"](layout["newc"](layout["lz4"](frag.read_bytes())))
    hashes = {"vendor_ramdisk/lib/modules/"+p.name:stage["digest"](p) for p in index.values()}
    layout["replay"](files,dict(flashable=False,load=orders,sha256=hashes))
    for p in source.glob("*.ko"):
        require(p.read_bytes()==files[p.name],p.name)
    print("STORAGE_LAYOUT",profile,*(len(o) for o in orders.values()),frag.stat().st_size)
    return dict(load=orders,fragment=stage["digest"](frag),bytes=frag.stat().st_size,
                control_fragment=control["fragment"],filenames={n:p.name for n,p in index.items()})


def run(kernel,xm,report,display,image,modules):
    data = json.loads(report.read_text())
    require(data["flashable"] is False and set(data["modules"])==set(pair),"storage ABI")
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        early["prepare"](xm,root)
        d = early["build"](kernel,root)
        clients = early["verify"](kernel,root,d)
        mm["main"](kernel,xm,root/"mm")
        system = layout["extract"](image,root/"system")
        led = early["build_led"](kernel,root)
        base = early["trial"](xm,root,d,clients["modules"],led,report.parent,display,system)
        data["baseline"] = "Xiaomi + display + MMInfra + five early clients, no JOINT vendor"
        data["profiles"] = {p:extend(root,base[p],modules,p) for p in ("standard","ISE")}
        report.write_text(json.dumps(data,indent=2)+"\n")


if __name__=="__main__":
    run(*map(Path,sys.argv[1:]))
