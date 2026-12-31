#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Validate a second, internally consistent Xiaomi charging and audio graph."""
import json
import os
from pathlib import Path
import runpy
import shutil
import subprocess
import sys

here = Path(__file__).resolve().parent
root = Path(os.environ["MALACHITE_EXPORTS"])
xm = root / "xiaomi"
kernel = Path(sys.argv[1])
audit = runpy.run_path(str(here / "drm/audit.py"))
stage = runpy.run_path(str(here / "stage-ramdisk.py"))
plan = runpy.run_path(str(here / "partition-plan.py"))
generic = stage["inventory"](root)
changed = stage["inventory"](xm)
if len(changed) != 26 or not {"sla", "miev", "sc", "xm_chg_dfs", "binder_prio", "lpm_gov_MHSP", "ft3683g", "mi_thermal_interface", "elliptic_ultrasound",
        "snd_soc_mt6878_afe", "mtk_charger_framework", "mt6375_battery",
        "mt6375_charger", "pd_single_cp_manager"} <= changed.keys():
    raise ValueError(sorted(changed))
print("Xiaomi additional drivers", sorted(changed.keys() - generic.keys()))
for name, ko in generic.items():
    if name not in changed:
        for src in (ko, ko.with_suffix(".ko.sha256"), root/"evidence"/(name+".json")):
            os.link(src, xm/src.parent.name/src.name)
shutil.copytree(root/"standard", xm/"standard", copy_function=os.link)
mods = stage["evidence"](xm)
ack = (kernel/"Module.symvers").read_text()
for profile in ("standard", "ISE"):
    current = dict(mods)
    if profile == "standard":
        for n in ("ise_lpm", "mtk_ise_mailbox"):
            del current[n]
        current.update(stage["evidence"](xm/"standard"))
    graph = audit["verify"](current, ack)
    for client, symbol in (("sla", "remap_vmalloc_range"), ("sla", "nf_unregister_net_hooks"),
                           ("sc8541_charger", "xm_cp_report_fault"),
                           ("bq25960_charger", "xm_cp_report_fault"),
                           ("xm_chg_dfs", "xm_cp_register_fault"),
                           ("xm_chg_dfs", "xm_cp_unregister_fault")):
        if symbol not in current[client]["imports"]:
            raise ValueError((client, symbol))
    for client, required in {
            "xm_chg_dfs": {"charger_class", "miev"},
            "ft3683g": {"xiaomi_touch_common", "tp_get_lcd_name", "mediatek_drm"},
            "mi_thermal_interface": {"mediatek_drm","mtk_charger_framework"},
            "elliptic_ultrasound": {"scp","mtk_tinysys_ipi"},
            "snd_soc_mt6878_afe": {"elliptic_ultrasound","snd_soc_mtk_scp_ultra"},
            "mt6375_battery": {"mtk_charger_framework","mtk_low_battery_throttling"},
            "pd_single_cp_manager": {"charger_class","mtk_charger_framework","adapter_class"},
    }.items():
        if not required <= graph[client]:
            raise ValueError((client, graph[client]))
    print("Verified Xiaomi graph", profile, len(graph))
requests = {label: plan["read"](Path(arg)) for label,arg in zip(plan["labels"],sys.argv[2:],strict=True)}
# Keep the generic FMIUI baseline unchanged and add the MT6878 Xiaomi
# clients only to the alternative, non-flashable image tests.
for label in plan["labels"][:2]:
    early = requests[label]
    for after, name in (("zram","sc"), ("sc","miev"),
                        ("pd_single_cp_manager","xm_chg_dfs")):
        if name in early:
            raise ValueError(("duplicate request", name))
        early.insert(early.index(after)+1, name)
# OxygenOS also requests this normal-boot module at the end of recovery.
# Keep the experiment confined to the Xiaomi variant. Do not import the
# normal boot list wholesale or assume its providers are resident.
if "perf_helper" not in requests["vendor_ramdisk"] or graph["perf_helper"]:
    raise ValueError("review recovery perf_helper providers")
if "perf_helper" not in requests["recovery"]:
    requests["recovery"].append("perf_helper")
vendor = requests["vendor"]
vendor.insert(vendor.index("mtk_lpm_dbg_mt6878")+1, "lpm_gov_MHSP")
vendor.extend(["binder_prio", "sla"])
for profile in ("standard","ISE"):
    stage["build"](xm, profile, {k: requests[k] for k in plan["labels"][:2]}, kernel)
    plan["build"](xm, profile, requests, xiaomi=True)
    folder = xm/("test-"+profile)
    data = json.loads((folder/"partition-plan/manifest.json").read_text())
    for context in ("vendor_ramdisk", "recovery"):
        if not {"ft3683g","sc","miev","xm_chg_dfs"} <= set(data["load"][context]):
            raise ValueError(("missing FocalTech", profile, context))
    if not {"binder_prio","lpm_gov_MHSP","sla"} <= set(data["load"]["vendor"]):
        raise ValueError("vendor placement")
    pending = set(data["unresolved"]["vendor"])
    if pending != {"migt", "fpsgo"} or data["flashable"] is not False:
        raise ValueError(pending)
    plan_dir = folder / "partition-plan"
    image = plan_dir / "vendor_dlkm.lz4.img"
    readback = plan_dir / "lz4-readback"
    subprocess.run(["mkfs.erofs", "-T", "0", "-zlz4hc,12", image, plan_dir/"vendor_dlkm"], check=True)
    subprocess.run(["fsck.erofs", "--extract="+str(readback), image], check=True)
    def contents(directory):
        return {p.name:stage["digest"](p) for p in (directory/"lib/modules").iterdir() if p.is_file()}
    if contents(readback) != contents(plan_dir/"vendor_dlkm"):
        raise ValueError("compressed vendor readback")
    print("Compressed vendor layout", profile, image.stat().st_size)
    # Measure larger physical clusters independently. Log the 4K size
    # for comparison with boards using the original EROFS feature set.
    big = plan_dir / "vendor_dlkm.16k.img"
    scratch = plan_dir / "readback16"
    subprocess.run(["mkfs.erofs", "-T", "0", "-zlz4hc,12", "-C", "16384",
                    big, plan_dir/"vendor_dlkm"], check=True)
    subprocess.run(["fsck.erofs", "--extract="+str(scratch), big], check=True)
    if contents(scratch) != contents(plan_dir/"vendor_dlkm"):
        raise ValueError("large cluster vendor readback")
    print("16K vendor layout", profile, big.stat().st_size)
    if big.stat().st_size < image.stat().st_size:
        big.replace(image)
    print("Selected vendor layout", profile, image.stat().st_size)
    print("Xiaomi staging only", profile, "unresolved vendor", sorted(pending))
