#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Offline safety audit for the transformed Malachite Xiaomi scheduler sources."""
from pathlib import Path
import re
import sys

root = Path(sys.argv[1]).resolve()
files = {
    "accounting": root / "mi_schedule" / "mi_schedule.c",
    "proc": root / "mi_schedule" / "mal-proc.inc",
    "worker": root / "migt" / "worker.c",
    "user_api": root / "migt" / "user-api.c",
}
missing = [str(p) for p in files.values() if not p.exists()]
if missing:
    raise SystemExit("missing transformed inputs: " + ", ".join(missing))
src = {k: p.read_text() for k, p in files.items()}

def require(name, text, pattern):
    if not re.search(pattern, text, re.S):
        raise AssertionError(name)

acct = src["accounting"]
update = acct[acct.index("void update_pkg_load("):acct.index("EXPORT_SYMBOL_GPL(update_pkg_load);", acct.index("void update_pkg_load("))]
require("load gate", update, r"runtime_enable.*!delta.*cpu.*PF_IDLE.*pause_mode")
require("live-task lookup under RCU", update, r"rcu_read_lock().*?get_mi_task_struct(p).*?rcu_read_unlock()")
require("UID bound before bitmap access", update, r"uid = __kuid_val(task_uid(p));.*?if (uid >= UID_LIMIT).*?test_tsk_thread_flag",)
require("load hook arguments", update, r"fn(p, cpu, event, wallclock, delta)")
require("hook RCU read", update, r"rcu_dereference(load_hooks[i])")
require("UID discovery bound", acct, r"if (!test_and_set_bit(uid, package_uid_bit))")
require("hook registration bounds", acct, r"if ((unsigned int)mod >= ARRAY_SIZE(load_hooks) || !fn)")
require("hook removal grace period", acct, r"RCU_INIT_POINTER(load_hooks[mod], NULL);s*synchronize_rcu()")
require("fork allocation failure cleanup", acct, r"xa_insert(&mi_tasks.*?kfree(state)",)
require("task erase and deferred free", acct, r"xa_erase(&mi_tasks.*?kfree_rcu(state, rcu)",)

proc = src["proc"]
require("proc UID parser", proc, r"trace_package_write.*?kstrtoint(text, 10, &value).*?UID_LIMIT - 1")
require("proc write permissions", proc, r"0600")
require("proc allocation unwind", proc, r"goto fail;.*?proc_remove(package_rootdir)",)

worker = src["worker"]
require("worker reference array", worker, r"held = kcalloc(1024, sizeof(*held)")
require("worker ref acquisition", worker, r"held[refs++] = task")
require("worker ref release", worker, r"while (refs)s*put_task_struct(held[--refs])")
require("worker stop path", worker, r"kthread_should_stop().*?__set_current_state(TASK_RUNNING).*?return 0",)
require("worker candidate cleanup", worker, r"clear_candidate:.*?user_array[i].unknown_00 = 0",)

api = src["user_api"]
require("privileged control", api, r"capable(CAP_SYS_ADMIN)")
require("mmap denied", api, r"migt_mmap(.*?return -EOPNOTSUPP",)

print("offline scheduler safety audit: 18 invariants OK")
