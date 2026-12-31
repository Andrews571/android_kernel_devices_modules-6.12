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
providers = {"mrdump", "aee_aed", "leds_mtk", "ffa_v11", "bootprof", "mediatek_drm", "mtk_panel_ext"}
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
ccflags-y += -DCONFIG_LEDS_MTK_MODULE=1
ccflags-y += -DCONFIG_MTK_AEE_FEATURE_MODULE=1 -DCONFIG_MTK_AEE_AED_MODULE=1 -DCONFIG_MTK_AEE_IPANIC_MODULE=1
ccflags-y += -DCONFIG_MTK_HANG_DETECT_DB=1 -DCONFIG_MTK_AEE_HANGDET_MODULE=1 -DMTK_HANGDET_TEST_ENABLED=0 -Wno-frame-address
ccflags-y += -DCONFIG_ARM_FFA_TRANSPORT_MODULE=1 -DCONFIG_MTPROF_MODULE=1 -DCONFIG_MICROTRUST_TZ_DRIVER_MTK_BOOTPROF=1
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
        if name == "isee_ffa":
            require({"ffa_driver_register","ffa_driver_unregister","bootprof_log_boot"} <= versions.keys(),
                    "missing transport or boot profiling")
        declared = {x.replace("-","_") for x in info.get("depends","").split(",") if x}
        require(deps==declared==groups[name],(name,deps,declared))
        out[name] = dict(imports=len(versions),dependencies=sorted(deps))
        print("EARLY_LINK",name,len(versions),sorted(deps))
    require(out.keys()==groups.keys(),"incomplete candidate set")
    return dict(flashable=False,modules=out)


def build_led(kernel, root):
    # Build without either optional GateIC module. Keep both weak callbacks
    # optional for O16U boards using the direct DRM path.
    repo = Path.cwd()
    m = repo/"drivers/misc/mediatek"
    d = root/"led"
    d.mkdir()
    path = d/"leds-mtk-disp.ko"
    shutil.copyfile(repo/"drivers/leds/leds-mtk-disp.c",d/"leds-mtk-disp.c")
    (d/"Kbuild").write_text(f"""
LINUXINCLUDE := -I{repo}/include -I{repo}/include/uapi $(LINUXINCLUDE)
ccflags-y += -I{repo}/drivers/leds -I{m}/include -I{m}/include/mt-plat
ccflags-y += -I{repo}/drivers/gpu/drm/mediatek/mediatek_v2 -I{kernel}/kernel
ccflags-y += -DCONFIG_LEDS_MTK_MODULE=1 -DCONFIG_LEDS_MTK_DISP_MODULE=1
ccflags-y += -DCONFIG_DEVICE_MODULES_DRM_MEDIATEK_MODULE=1 -DCONFIG_DRM_MEDIATEK_V2=1
ccflags-y += -DCONFIG_MTK_CMDQ_MBOX_EXT_MODULE=1
obj-m := leds-mtk-disp.o
""")
    subprocess.run(["make","-C",kernel,"ARCH=arm64","LLVM=1","M="+str(d),
                    "KBUILD_EXTRA_SYMBOLS="+str(root/"providers.symvers"),"modules"],check=True)
    weak = {line.split()[-1] for line in subprocess.check_output(
        ["llvm-nm","-u",path],text=True).splitlines() if line.split()[:1]==["w"]}
    require({"mtk_drm_gateic_set_backlight","_gate_ic_backlight_set"} <= weak,weak)
    return path


def trial(xm, root, d, modules, led, reports, display, system):
    layout = mm["layout"]
    stage = layout["stage"]
    result = {}
    for profile in ("standard", "ISE"):
        meta, files = mm["unpack"](xm/("test-"+profile))
        control = json.loads((reports/("MM-"+profile+".json")).read_text())
        require(control["profile"] == meta["profile"] == profile and
                control["flashable"] is False, "wrong control")
        dest = root/profile
        raw = dest/"raw"
        raw.mkdir(parents=True)
        for name, data in files.items():
            if name.endswith(".ko"):
                (raw/name).write_bytes(data)
        for name in ("zram.ko","zsmalloc.ko"):
            require(inspect(raw/name,mm["release"])[1] == inspect(system/name,mm["release"])[1], name)
            shutil.copyfile(system/name,raw/name)
        for path in [*display.glob("*.ko"),*(root/"mm").glob("*.ko"),*d.glob("*.ko"),led]:
            target = raw/path.name
            if path == led:
                old,previous = inspect(target,mm["release"])
                new,current = inspect(led,mm["release"])
                require(old["name"]==new["name"]=="leds_mtk_disp" and
                        set(old["depends"].split(","))==set(new["depends"].split(",")) and
                        previous==current and "mtkfb_set_backlight_level" in current,"LED ABI")
            else:
                require(not target.exists(),path)
            shutil.copyfile(path,target)
            if not path.read_bytes().endswith(b"~Module signature appended~\n"):
                subprocess.run(["llvm-strip","--strip-debug","--keep-section=.BTF",
                                "--keep-section=.BTF.ext",target],check=True)
            require(inspect(target,mm["release"])==inspect(path,mm["release"]),path)
        index = layout["inventory"](raw)
        folder,graph = layout["depmod"](dest/"dep",index,sorted(index))
        for name,deps in control["dependencies"].items():
            require(set(deps) <= graph[name],name)
        for name,record in modules.items():
            require(set(record["dependencies"]) <= graph[name],name)
        orders = {}
        for role in layout["roles"]:
            before = control["load"][role]
            baseline = meta["load"][role]
            require(before[:len(baseline)] == baseline and
                    before[-2:] == ["mtk_mminfra_util","mtk_mminfra_debug"],role)
            # depmod can now bind the previously weak backlight reference.
            # The test must preserve every relative position in the original list.
            requests = before + [n for n in groups if n != "rt4831a_drv"]
            requests.insert(before.index("leds_mtk_disp"), "rt4831a_drv")
            order, missing = stage["plan"](requests,graph)
            require(not missing and order==requests,
                    (role,missing,[(a,b) for a,b in zip(order,requests) if a!=b][:5]))
            require([n for n in order if n not in groups]==before, role)
            stage["validate"](order,graph)
            orders[role] = order
            out = folder/("modules.load" if role=="vendor_ramdisk" else "modules.load.recovery")
            out.write_text("".join(index[n].name+"\n" for n in order))
        stage["fragment"](dest,folder)
        frag = dest/"modules.cpio.lz4"
        restored = layout["modules"](layout["newc"](layout["lz4"](frag.read_bytes())))
        hashes = {"vendor_ramdisk/lib/modules/"+p.name:stage["digest"](p) for p in index.values()}
        layout["replay"](restored,dict(flashable=False,load=orders,sha256=hashes))
        for name in ("zram.ko","zsmalloc.ko"):
            require(restored[name] == (system/name).read_bytes(),name)
        result[profile] = dict(load=orders,fragment=stage["digest"](frag),bytes=frag.stat().st_size,
                               filenames={n:index[n].name for n in sorted(set().union(*orders.values()))})
        print("EARLY_LAYOUT",profile,*(len(x) for x in orders.values()),frag.stat().st_size)
    return result


if __name__=="__main__":
    staging = sys.argv[1:2] == ["--stage"]
    if staging:
        kernel,xm,out = map(Path,sys.argv[2:])
    else:
        kernel,xm,report,display,image = map(Path,sys.argv[1:])
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        prepare(xm,root)
        d = build(kernel,root)
        data = verify(kernel,root,d)
        if staging:
            out.mkdir()
            for path in d.glob("*.ko"):
                shutil.copyfile(path,out/path.name)
            (out/"verified.json").write_text(json.dumps(data,indent=2)+"\n")
            sys.exit(0)
        data["baseline"] = "Xiaomi with display and MMInfra, independent of JOINT vendor"
        mm["main"](kernel,xm,root/"mm")
        system = mm["layout"]["extract"](image,root/"system")
        led = build_led(kernel,root)
        data["led_versioned_imports"] = len(inspect(led,mm["release"])[1])
        data["profiles"] = trial(xm,root,d,data["modules"],led,report.parent,display,system)
        report.write_text(json.dumps(data,indent=2)+"\n")
