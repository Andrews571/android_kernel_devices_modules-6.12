# SPDX-License-Identifier: GPL-2.0-only
"""Link candidates against actual first-stage providers. Never load them."""
from pathlib import Path
import json
import runpy
import shutil
import subprocess
import sys
import tempfile

here = Path(__file__).resolve().parent
mm = runpy.run_path(str(here/"mm-first-stage.py"))
require, inspect, key = (mm[k] for k in ("require", "inspect", "key"))
providers = {"mrdump", "aee_aed", "leds_mtk", "ffa_v11", "bootprof"}
groups = {
    "rt4831a_drv": {"leds_mtk"},
    "aee_rs": {"aee_aed"},
    "mtk_wp": set(),
    "aee_hangdet": {"mrdump"},
    "isee_ffa": {"bootprof", "ffa_v11"},
}


def prepare(xm, root):
    common = {}
    for profile in ("standard", "ISE"):
        meta, files = mm["unpack"](xm/("test-"+profile))
        require(meta["profile"]==profile, profile)
        for role in mm["layout"]["roles"]:
            require(providers <= set(meta["load"][role]), (profile,role))
        selected = {n:b for n,b in files.items() if n.endswith(".ko") and key(n) in providers}
        require(len(selected)==len(providers) and (not common or common==selected),profile)
        common = selected
    rows = []
    for name,data in sorted(common.items()):
        path = root/name
        path.write_bytes(data)
        evidence = json.loads((xm/"evidence"/(key(name)+".json")).read_text())
        rows.extend(mm["export"](path,evidence["exports"]))
    (root/"providers.symvers").write_text("".join(rows))


def build(kernel, root):
    repo = Path.cwd()
    m = repo/"drivers/misc/mediatek"
    t = repo/"drivers/tee/teei/520"
    d = root/"build"
    d.mkdir()
    for src,dst in [(m/"gate_ic/rt4831a_drv.c","rt4831a_drv.c"),
                    (m/"aee/aed/aee_rs.c","aee_rs.c"),
                    (repo/"drivers/mmc/host/mtk-mmc-wp.c","mtk-wp.c")]:
        shutil.copyfile(src,d/dst)
    shutil.copytree(m/"aee/hangdet",d/"hangdet")
    shutil.copytree(t,d/"isee")
    tee = [p.relative_to(t).with_suffix("").as_posix() for p in sorted((t/"tz_driver").glob("*.c"))]
    tee += """tee/tee_core tee/capi_proxy tee/tee_client_api tee/tee_shm tee/tee_shm_pool
              tee/soter/call tee/soter/ffa_core tee/soter/soter_ffa_abi ut_keymaster/ut_keymaster
              tz_vfs/fp_vendor tz_vfs/vfsFun tz_dcih/tz_dcih_test tz_dcih/tz_dcih teei_fp/fp_func""".split()
    inc = "common/include tz_driver/include tz_dcih public tz_vfs ut_keymaster teei_fp tee".split()
    (d/"Kbuild").write_text(f"""
LINUXINCLUDE := -I{repo}/include -I{repo}/include/uapi $(LINUXINCLUDE)
ccflags-y += -I{m}/include -I{m}/include/mt-plat -I{m}/gate_ic -I{m}/aee/aed -I{m}/aee/mrdump
ccflags-y += -I{kernel}/kernel -I{m}/trusted_mem -I{m}/trusted_mem/ffa_v11 -I{m}/mtprof
ccflags-y += {' '.join('-I'+str(t/x) for x in inc)}
ccflags-y += -DCONFIG_LEDS_MTK_MODULE=1 -DCONFIG_LEDS_MT_BRIGHTNESS_HW_CHANGED=1
ccflags-y += -DCONFIG_MTK_AEE_FEATURE_MODULE=1 -DCONFIG_MTK_AEE_AED_MODULE=1 -DCONFIG_MTK_AEE_IPANIC_MODULE=1
ccflags-y += -DCONFIG_MTK_HANG_DETECT_DB=1 -DCONFIG_MTK_AEE_HANGDET_MODULE=1 -DMTK_HANGDET_TEST_ENABLED=0 -Wno-frame-address
ccflags-y += -DTEEI_FFA_SUPPORT -DMTK_ADAPTED -DCONFIG_MICROTRUST_TEE_SUPPORT_MODULE=1
obj-m := rt4831a_drv.o aee_rs.o mtk-wp.o aee_hangdet.o isee-ffa.o
aee_hangdet-y := hangdet/hangdet.o hangdet/sched_debug.o hangdet/timer_list_debug.o
isee-ffa-y := {' '.join('isee/'+n+'.o' for n in tee)}
""")
    subprocess.run(["make","-C",kernel,"ARCH=arm64","LLVM=1","-j3","-k","M="+str(d),
                    "KBUILD_EXTRA_SYMBOLS="+str(root/"providers.symvers"),"modules"],check=True)
    return d


def verify(kernel,root,d):
    lookup = {}
    for path in (kernel/"Module.symvers",root/"providers.symvers",d/"Module.symvers"):
        for row in path.read_text().splitlines():
            crc,sym,owner,*_ = row.split()
            require(sym not in lookup,sym)
            lookup[sym] = int(crc,16),Path(owner).name.replace("-","_")
    out = {}
    for path in sorted(d.glob("*.ko")):
        name = key(path.name)
        info,versions = inspect(path,mm["release"])
        require(info["name"]==name and versions and name not in out,name)
        deps = set()
        for sym,crc in versions.items():
            value,owner = lookup[sym]
            require(value==crc,(name,sym))
            if owner not in ("vmlinux", name):
                deps.add(owner)
        declared = {x.replace("-","_") for x in info.get("depends","").split(",") if x}
        require(deps==declared==groups[name],(name,deps,declared))
        out[name] = dict(imports=len(versions),dependencies=sorted(deps))
        print("EARLY_LINK",name,len(versions),sorted(deps))
    require(out.keys()==groups.keys(),"incomplete candidate set")
    return dict(flashable=False,modules=out)


if __name__=="__main__":
    kernel,xm,report = map(Path,sys.argv[1:])
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        prepare(xm,root)
        data = verify(kernel,root,build(kernel,root))
        report.write_text(json.dumps(data,indent=2)+"\n")
