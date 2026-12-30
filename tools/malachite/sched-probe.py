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

s = s.replace('printk("mi user struct is null\\n");', 'free_uid(u);')
section('\t\t/* Keep the stock NULL dereference', '\n\t\tuid++;', '')
p.write_text(s)

# Isolated ABI build only. Use native declarations from the exact ACK checkout.
import re
root = p.parents[1] / 'metis'
rw = (Path(sys.argv[2]) / 'kernel/locking/rwsem.c').read_text()
parts = [re.search(r'(?ms)^' + tag + r' \{.*?^\};', rw)[0]
         for tag in ['enum rwsem_waiter_type', 'struct rwsem_waiter']]
(root / 'ack-waiter.h').write_text('\n'.join(parts) + '\n')
for f in [*root.glob('*.h'), *root.glob('*.c')]:
    v = f.read_text()
    v = v.replace('<kernel/locking/rwsem.h>', '"ack-waiter.h"')
    v = re.sub(r'cpu_rq\((\w+)\)->cpu_capacity_orig', r'arch_scale_cpu_capacity(\1)', v)
    v = v.replace('check_preempt_curr(rq, task, 0);', 'wakeup_preempt(rq, task, 0);')
    v = re.sub(r'(proc_viptask_cpus_set\(\s*)struct ctl_table', r'\1const struct ctl_table', v)
    v = re.sub(r'(probe_android_vh_cgroup_set_task\(void \*unused, int result,\s*)struct task_struct \*task\)',
               r'\1struct cgroup *cgrp, struct task_struct *task, bool threadgroup)', v)
    if f.name == 'metis-io.c':
        v = re.sub(r'extern void fortify_panic.*?;\n', '', v)
        v = re.sub(r'\tif \(length > sizeof\(VERITY_WORK_NAME\)\).*?;\n\tif \(length == sizeof\(VERITY_WORK_NAME\)\).*?;', '\tif (length >= sizeof(VERITY_WORK_NAME))\n\t\treturn;', v, flags=re.S)
    if f.name == 'metis-wakeup.c':
        i = v.index('/* Stock FORTIFY')
        j = v.index('if (!length)', i)
        v = v[:i] + 'length = strnlen(pattern, min_t(size_t, remaining, 16));\n\t\tif (length >= 16 || length >= remaining)\n\t\t\tbreak;\n\t\t' + v[j:]
        v = v.replace('fortify_panic("strcpy");', 'break;')
        v = v.replace('/* Stock leaks allocation on these malformed-input failures. */','')
        v = v.replace('if (!token || sscanf(token, "%d ", &tid) != 1)\n\t\treturn -EINVAL;', 'if (!token || sscanf(token, "%d ", &tid) != 1) {\n\t\tkfree(allocation);\n\t\treturn -EINVAL;\n\t}')
    # XR-QI is optional on this target. Its QoS exclusions apply only
    # when the provider is actually configured and reachable.
    if f.name in ('metis-final-link.c','metis-final-link-spin.c','metis-lock-wait.c'):
        v = re.sub(r'\b(is_qi_feat_enabled|is_qos_task)\(([^()]*)\)',
                   r'(IS_REACHABLE(CONFIG_XIAOMI_XR_QI) && \1(\2))', v)
        v = v.replace('if ((IS_REACHABLE(CONFIG_XIAOMI_XR_QI) && is_qi_feat_enabled(5)))','if (IS_REACHABLE(CONFIG_XIAOMI_XR_QI) && (is_qi_feat_enabled(5) & 1))')
        v = re.sub(r'\(IS_REACHABLE\(CONFIG_XIAOMI_XR_QI\) && is_qi_feat_enabled\((\d)\)\) & 1',
                   r'(IS_REACHABLE(CONFIG_XIAOMI_XR_QI) && (is_qi_feat_enabled(\1) & 1))', v)
    f.write_text(v)

game = root.parent / 'migt'
for f in [*game.glob('*.h'), *game.glob('*.c')]:
    v = f.read_text()
    v = v.replace('cpu_rq(policy->cpu)->cpu_capacity_orig', 'arch_scale_cpu_capacity(policy->cpu)')
    v = re.sub(r'(?<!const )struct ctl_table \*', 'const struct ctl_table *', v)
    f.write_text(v)

f = game / 'user-api.c'
v = f.read_text()
old = '\tmutex_lock(&proc_glk_dointvec_mutex);\n\tif (table->maxlen != 12)\n\t\ttable->maxlen = 12;'
assert v.count(old) == 1
v = v.replace(old, '\tif (!data || table->maxlen != 3 * sizeof(int))\n\t\treturn -EINVAL;\n\tmutex_lock(&proc_glk_dointvec_mutex);')
v = re.sub(r'^\s*BUG_ON\(\(u32\)table->maxlen > 12\);$', '', v, flags=re.M)
f.write_text(v)
