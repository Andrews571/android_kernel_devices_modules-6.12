#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Offline safety audit for transformed Malachite Xiaomi scheduler sources."""
from pathlib import Path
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

def must(name, text, needle):
    if needle not in text:
        raise AssertionError(name + ": " + needle)

acct = src["accounting"]
update = acct[acct.index("void update_pkg_load("):acct.index("EXPORT_SYMBOL_GPL(update_pkg_load);", acct.index("void update_pkg_load("))]
must("load gate", update, "if (!smp_load_acquire(&runtime_enable) || !p || !delta ||")
must("idle and pause rejection", update, "(p->flags & PF_IDLE) || READ_ONCE(pause_mode)")
must("RCU read-side entry", update, "rcu_read_lock();")
must("live-task lookup", update, "t = get_mi_task_struct(p);")
must("RCU read-side exit", update, "rcu_read_unlock();")
must("UID bound", update, "uid = __kuid_val(task_uid(p));")
must("UID bound check", update, "if (uid >= UID_LIMIT)")
must("32-bit UID accounting", update, "test_tsk_thread_flag(p, TIF_32BIT)")
must("load hook lookup", update, "fn = rcu_dereference(load_hooks[i]);")
must("load hook arguments", update, "fn(p, cpu, event, wallclock, delta);")
must("hook registration bounds", acct, "if ((unsigned int)mod >= ARRAY_SIZE(load_hooks) || !fn)")
must("hook removal grace period", acct, "RCU_INIT_POINTER(load_hooks[mod], NULL);")
must("hook removal synchronization", acct, "synchronize_rcu();")
must("fork allocation failure cleanup", acct, "if (xa_insert(&mi_tasks, (unsigned long)p >> 3, state, GFP_ATOMIC))")
must("fork allocation failure free", acct, "kfree(state);")
must("task erase", acct, "state = xa_erase(&mi_tasks, (unsigned long)p >> 3);")
must("deferred task free", acct, "kfree_rcu(state, rcu);")

proc = src["proc"]
must("proc UID parser", proc, "kstrtoint(text, 10, &value);")
must("proc UID limit", proc, "UID_LIMIT - 1")
must("proc write permissions", proc, "0600")
must("proc allocation unwind", proc, "goto fail;")
must("proc cleanup", proc, "proc_remove(package_rootdir);")

worker = src["worker"]
must("worker reference array", worker, "held = kcalloc(1024, sizeof(*held), GFP_KERNEL);")
must("worker ref acquisition", worker, "held[refs++] = task;")
must("worker ref release", worker, "while (refs)")
must("worker ref release call", worker, "put_task_struct(held[--refs]);")
must("worker stop path", worker, "if (kthread_should_stop())")
must("worker stop wake", worker, "__set_current_state(TASK_RUNNING);")
must("worker candidate cleanup", worker, "clear_candidate:")
must("worker table clear", worker, "user_array[i].unknown_00 = 0;")

api = src["user_api"]
must("privileged control", api, "capable(CAP_SYS_ADMIN)")
must("mmap denied", api, "return -EOPNOTSUPP;")

print("offline scheduler safety audit: 30 invariants OK")
