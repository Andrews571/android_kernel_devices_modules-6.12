#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0
"""Read reference radio metadata offline. Never load a prebuilt module."""
import hashlib
from pathlib import Path
import runpy
import subprocess
import sys

HERE = Path(__file__).resolve().parent
api = runpy.run_path(str(HERE / "check-packaging.py"))
# FMIUI android_device_xiaomi_malachite-kernel at f999ba382c37626a336fe054672f3f048924ba38
BLOBS = """7326b6f1a339f29feac5cac242f87ba2d05f755b vendor_ramdisk/mtk-afe-external.ko
a8c4bdc309618cf3606041e844d533c717e7485c system_dlkm/bluetooth.ko
b6ff0285f609c8d50d43ae1cf1c9f6b47cf8d322 vendor_dlkm/bluetooth.ko
4617d6055d10b16f49e6fc7c758efdd1ba29ad1c vendor_dlkm/bt_drv_6878.ko
abd0c09e4b6fa1f0023f4b072a1a7152c297fe8d vendor_dlkm/ccci_auxadc.ko
6c9439d78b60831e678b182b1d33ad429aee58a6 vendor_dlkm/ccci_ccif.ko
10b5e05c1100184433179f27034dab385b762652 vendor_dlkm/ccci_dpmaif.ko
4d977492b07c49cd9aea3e90c8a12660084156e1 vendor_dlkm/ccci_fsm_scp.ko
12491b1a746f7f3e5fcc49755ba3326141a4e02a vendor_dlkm/ccci_md_all.ko
e05ce9493fffd61bc7b2145c1812b1cf13eb9ac0 vendor_dlkm/ccci_util_lib.ko
a91038883362021034469a7b02e07afbc9605490 vendor_dlkm/ccmni.ko
7868f918e985969f5c632f1a21d1ec1b39e68a21 vendor_dlkm/cfg80211.ko
4b8a451db77275c514b079a3211ea29c7904eeb0 vendor_dlkm/connadp.ko
998182af0cb53705aee921ab1cf09f286faeedaa vendor_dlkm/connfem.ko
08b0acc5f3cd2cc123e965cd87ad18b55fb2d2bb vendor_dlkm/conninfra.ko
7103f6b161a69524dc6f12ed71624d050ad8525d vendor_dlkm/connscp.ko
f67b28a3d777c9f63104bb7c27edaecf5adfc57e vendor_dlkm/fmradio_drv_connac2x.ko
cca0081c13b700c22aa29d0746b84186d9fea436 vendor_dlkm/gps_drv_dl_v051.ko
29f2ce018cf22c2d8ecfe280b6b139236066954c vendor_dlkm/mac80211.ko
daccdd91f8944deec2886301d61313e0a0f944bd vendor_dlkm/rps_perf.ko
30f917d2aafa6610a5282112c35975541f8ca67b vendor_dlkm/scp.ko
246b6aaae2e079020ac5c0c79586f4b1bf72e024 vendor_dlkm/wifi_cooling.ko
87196e6f07745d64c53464b719063207db7d9fc2 vendor_dlkm/wmt_chrdev_wifi_connac2.ko
69b4c26be8f2924c7b7553ecf0370a613ec25767 vendor_ramdisk/smpu-hook-v1.ko
af77354adff8224a89eb415af57a007ff74ebb8d vendor_ramdisk/smpu.ko"""
SYSTEM = "6.1.166-android14-11-g7d800f47b707"
VENDOR = "6.1.115-android14-11-g15551c4b2ca8"


def names(path):
    return [Path(s).stem.replace("-", "_") for s in path.read_text().splitlines()]


def exports(path):
    output = subprocess.check_output(["nm", "--defined-only", path], text=True)
    return {row.split()[-1].removeprefix("__ksymtab_") for row in output.splitlines()
            if " __ksymtab_" in row}


def chain(graph, available, targets):
    order, busy = [], set()

    def visit(n):
        if n in available or n in order:
            return
        if n in busy or n not in graph:
            raise ValueError(f"cycle or missing reference provider {n}")
        busy.add(n)
        for dep in sorted(graph[n]):
            visit(dep)
        busy.remove(n)
        order.append(n)

    for target in targets:
        visit(target)
    return order


# Direct edges from the audited 6.12 modinfo, not the 6.1 reference graph.
MODEM = {
    "scp": "clk_common mtk_tinysys_ipi mtk_afe_external mtk_mbox aee_aed pinctrl_mtk_common_v2_debug".split(),
    "connscp": "connadp scp mtk_tinysys_ipi".split(),
    "ccci_fsm_scp": "ccci_util_lib ccci_md_all scp mtk_tinysys_ipi".split(),
    "wifi_cooling": "connadp thermal_interface".split(),
    "connadp": "mtk_low_battery_throttling".split(),
    "rps_perf": "".split(),
    "ccmni": "rps_perf".split(),
    "ccci_util_lib": "mrdump aee_aed".split(),
    "ccci_auxadc": "ccci_util_lib".split(),
    "ccci_md_all": "ccci_util_lib mtk_slbc spmi_mtk_pmif ccmni ccci_auxadc mrdump irq_dbg emi_mpu smpu emi aee_aed mtk_pbm mtk_mdpm".split(),
    "ccci_ccif": "ccci_util_lib ccci_md_all irq_dbg".split(),
    "ccci_dpmaif": "ccci_util_lib ccmni ccci_md_all mtk_slbc irq_dbg mrdump ccci_ccif mtk_dvfsrc".split(),
}


def check_order(early, late):
    if set(early) & MODEM.keys():
        raise ValueError("unexpected early cellular or connectivity module")
    for name, providers in MODEM.items():
        if late.count(name) != 1:
            raise ValueError(f"missing or repeated vendor module {name}")
        missing = set(providers) - set(early) - set(late[:late.index(name)])
        if missing:
            raise ValueError(f"{name} needs earlier providers {sorted(missing)}")


def test_order(early, late):
    check_order(early, late)
    rejected = 0
    for name, providers in MODEM.items():
        cases = [[n for n in late if n != name], late + [name]]
        for provider in providers:
            if provider in late:
                wrong = late.copy()
                wrong.remove(provider)
                wrong.append(provider)
                cases.append(wrong)
        for case in cases:
            try:
                check_order(early, case)
            except ValueError:
                rejected += 1
            else:
                raise AssertionError(name)
    print("Verified", len(MODEM), "vendor modules and rejected", rejected, "invalid orders")


def main(root, ack):
    for file, digest in api["ACK"].items():
        if hashlib.sha256((ack / file).read_bytes()).hexdigest() != digest:
            raise ValueError(file)
    graph, bt, imports = {}, {}, {}
    for line in BLOBS.splitlines():
        oid, rel = line.split()
        path = root / rel
        if subprocess.check_output(["git", "hash-object", "--no-filters", path], text=True).strip() != oid:
            raise ValueError(f"reference changed: {path}")
        system = path.parent.name == "system_dlkm"
        info, versions = api["inspect"](path, SYSTEM if system else VENDOR)
        name = info["name"]
        if name != path.stem.replace("-", "_"):
            raise ValueError(path)
        deps = {d.replace("-", "_") for d in info["depends"].split(",") if d}
        if name == "bluetooth":
            if deps != {"rfkill"}:
                raise ValueError(deps)
            bt[path.parent.name] = exports(path)
        if not system:
            graph[name] = deps
            imports[name] = versions

    symbols = {v[1]: (int(v[0], 16), v[2])
               for v in map(str.split, (ack / "Module.symvers").read_text().splitlines())}
    hci = imports["bt_drv_6878"].keys() & bt["vendor_dlkm"]
    if len(hci) != 5 or not hci <= bt["system_dlkm"]:
        raise ValueError(hci)
    for name in sorted(hci):
        crc, owner = symbols[name]
        if owner != "net/bluetooth/bluetooth":
            raise ValueError((name, owner))
        print(name, "6.1 client and 6.12 export CRCs", hex(imports["bt_drv_6878"][name]), hex(crc))
    system = names(HERE / "modules.load.system.6.12")
    if not system.index("rfkill") < system.index("bluetooth") or "libarc4" not in system:
        raise ValueError("review system providers")
    source = root / "modules.load.vendor"
    if subprocess.check_output(["git", "hash-object", "--no-filters", source], text=True).strip() != "5028121dd8c7d04c489cb9f12fcd9599745437f6":
        raise ValueError("vendor list changed")
    vendor = names(source)
    for n, deps in sorted(graph.items()):
        if n in vendor:
            for dep in sorted(deps):
                if dep in vendor and vendor.index(dep) > vendor.index(n):
                    print("Later reference provider", dep, "for", n)
    for profile in ("standard", "ISE"):
        directory = HERE / "candidates" / profile
        early = names(directory / "modules.load.vendor_ramdisk")
        late = names(directory / "modules.load.vendor")
        test_order(early, late)
        for label in ("vendor_ramdisk", "recovery"):
            order = names(directory / ("modules.load." + label))
            for client in ("smpu", "smpu_hook_v1"):
                if client in order and not graph[client] <= set(order[:order.index(client)]):
                    raise ValueError((profile, label, client))
        if "bluetooth" in late + early:
            raise ValueError("review duplicate Bluetooth owner")
        available = set(early + late + system)
        for target in ("bt_drv_6878", "gps_drv_dl_v051", "fmradio_drv_connac2x",
                       "ccci_dpmaif", "ccci_fsm_scp", "connscp", "mac80211", "wifi_cooling"):
            # A name match is not proof of ABI compatibility or successful probe.
            missing = chain(graph, available, [target])
            print(profile, target, "unmatched dependency order", *(missing or ["none"]))


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]))
