# SPDX-License-Identifier: GPL-2.0-only
"""Verify the exact ARM64 imports. No modules or device data in the report."""
import json
from pathlib import Path
import runpy
import sys

here = Path(__file__).resolve().parent
inspect = runpy.run_path(str(here.parent/"check-packaging.py"))["inspect"]
kernel,build,report = map(Path,sys.argv[1:])
release = (kernel/"include/config/kernel.release").read_text().strip()
symbols = {}
for line in (kernel/"Module.symvers").read_text().splitlines():
    crc,name,owner,*_ = line.split()
    if owner == "vmlinux":
        symbols[name] = int(crc,16)
required = {"cpq":{"elv_register","elv_unregister","blk_mq_run_hw_queues",
                   "blk_mq_sched_try_insert_merge","hrtimer_cancel","kernfs_path_from_node"}}
required["mi_memory"] = {"ufshcd_query_descriptor_retry","pm_runtime_get_if_active",
                         "device_create_with_groups","proc_create_single_data","proc_remove"}
data = {"flashable":False,"release":release,"modules":{}}
for name,needs in required.items():
    info,versions = inspect(build/(name+".ko"),release)
    if info["name"]!=name or info.get("depends") or not needs <= versions.keys():
        raise ValueError((name,info.get("depends"),needs-versions.keys()))
    bad = [s for s,c in versions.items() if symbols.get(s)!=c]
    if bad:
        raise ValueError((name,bad))
    data["modules"][name] = sorted(versions)
    print("STORAGE_LINK",name,len(versions))
report.write_text(json.dumps(data,indent=2)+"\n")
