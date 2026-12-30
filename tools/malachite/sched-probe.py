#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Compile probe only. Do not package the reconstructed scheduler.
The MiCode tanzanite mi_sched.h user layout ends in a user pointer,
but ACK has no OEM user_struct slots. Bound and pin entries for the
duration of this isolated prototype. Reclamation and task ownership
must be designed before any runtime trial.
"""
from pathlib import Path
import sys
p = Path(sys.argv[1])
s = p.read_text()
def section(a, b, body):
    global s
    i = s.index(a)
    j = s.index(b,i)
    s = s[:i] + body + s[j:]

section('static struct user_struct zero_user', 'static struct user_struct *user_zero', """
#include <linux/xarray.h>
static DEFINE_XARRAY(mi_uid_table);
static unsigned int tracked_users;
static struct user_struct mi_fallback_user = {
	.__count = REFCOUNT_INIT(1),
};
""")
section('\tif (u->android_oem_data1[0] == MI_USER_OEM_MAGIC)', '\n}', """
	struct mi_user_struct *mu;

	if (!u)
		return NULL;
	if (u == &mi_fallback_user)
		return &zero_mi_user;
	mu = xa_load(&mi_uid_table, __kuid_val(u->uid));
	return mu && mu->user == u ? mu : NULL;""")
section('\t\tif (u->android_oem_data1[0] != MI_USER_OEM_MAGIC)', '\n\t\tuid++;', """
		/* Only the single roll work item publishes new entries. */
		if (!mu && tracked_users < 4096) {
			mu = kmem_cache_zalloc(mi_user_struct_cachep, GFP_KERNEL);
			if (mu) {
				init_mi_user(mu, u);
				if (xa_insert(&mi_uid_table, __kuid_val(u->uid), mu, GFP_KERNEL)) {
					free_uid(u);
					kmem_cache_free(mi_user_struct_cachep, mu);
					mu = NULL;
				} else {
					tracked_users++;
				}
			}
		}
		if (mu)
			snapshot_user(mu, curr_runtime_items);
		free_uid(u);""")
s = s.replace('&zero_user', '&mi_fallback_user')
s = s.replace('MI_FIELD(mu, u64, 0x10) = 0;', 'rwlock_init(&mu->lock);')
s = s.replace('memset(mu->sup_runtime, 0, 0x90);', '''memset(mu->sup_runtime, 0, sizeof(mu->sup_runtime));
	memset(mu->big_runtime, 0, sizeof(mu->big_runtime));
	memset(mu->little_runtime, 0, sizeof(mu->little_runtime));''')
s = s.replace('struct mi_task_struct *t, *next;\n\tint uid = 0, max', 'int uid = 0, max')
s = s.replace('SLAB_ACCOUNT | SLAB_PANIC |', 'SLAB_ACCOUNT |')
s = s.replace('sched_wq = alloc_workqueue', '''if (!mi_task_struct_cachep || !mi_user_struct_cachep) {
		if (mi_task_struct_cachep)
			kmem_cache_destroy(mi_task_struct_cachep);
		if (mi_user_struct_cachep)
			kmem_cache_destroy(mi_user_struct_cachep);
		return -ENOMEM;
	}
	sched_wq = alloc_workqueue''').replace('return 0;\n\t}\n\tcreate_runtime_proc();','return -ENOMEM;\n\t}\n\tcreate_runtime_proc();')
section('static void __exit mi_sched_exit', 'module_init(mi_sched_init);', '')
s = s.replace('module_exit(mi_sched_exit);','').replace('static void delete_runtimeproc(', 'static void __maybe_unused delete_runtimeproc(')
assert 'u->android_oem' not in s and 'zero_user' not in s
p.write_text(s)
