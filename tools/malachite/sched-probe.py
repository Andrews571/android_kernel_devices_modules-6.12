#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Generate isolated ACK build inputs from the pinned donor."""
from pathlib import Path
import re, sys
p = Path(sys.argv[1])
s = p.read_text()
init = s[s.index('static void init_mi_task('):s.index('void mi_task_fork(')]
assert 'RB_CLEAR_NODE' in init
p.with_name('mal-task-init.inc').write_text(init)
v = s[s.index('static int *get_curr_runtime_items'):s.index('/* .text+0x24c..0x368')]
v = re.sub(r'^.*(?:get_user_zero|get_package_runtime_info|struct user_struct \*u;|free_uid\(u\);).*\n', '', v, flags=re.M)
i = v.index('u = find_user(')
v = v[:i] + 'mu = xa_load(&mi_users, uid);\n\t\tif (!mu)\n\t\t\tgoto next;\n\t\t' + v[v.index('if (mu->sup_runtime[5]', i):]
i = v.index('u = find_user(')
v = v[:i] + """mu = xa_load(&mi_users, uid);
		if (mu) {
			unsigned long flags;
			write_lock_irqsave(&mu->lock, flags);
			mu->sup_runtime[5] = mu->sup_runtime[slot];
			mu->big_runtime[5] = mu->big_runtime[slot];
			mu->little_runtime[5] = mu->little_runtime[slot];
			write_unlock_irqrestore(&mu->lock, flags);
		}
		uid++;
	}
	""" + v[v.index('package_runtime_info[5] = jiffies;', i):]
v = v.replace('min(*get_uid_max_value() + 1, 99999)', 'min(READ_ONCE(uid_max_value) + 1, UID_LIMIT)')
v = v.replace('slot %= 4;', 'slot &= 3;').replace('BUG_ON((unsigned int)slot > 5);', '')
v = v.replace('int uid = *(int *)m->private;', 'int uid = READ_ONCE(*(int *)m->private);')
writes = ''
for name, target, upper in [
    ('trace_package_write','*(int *)((struct seq_file *)file->private_data)->private','UID_LIMIT - 1'),
    ('traced_window_write','traced_window',3),
    ('develop_mode_set','develop_mode',1),
    ('pause_mode_set','pause_mode',1),
]:
    writes += f"""static ssize_t {name}(struct file *file, const char __user *buffer,
		size_t count, loff_t *pos)
{{
	char text[32];
	int ret, value;

	if (!count)
		return 0;
	if (count >= sizeof(text))
		return -E2BIG;
	if (copy_from_user(text, buffer, count))
		return -EFAULT;
	if (memchr(text, 0, count))
		return -EINVAL;
	text[count] = 0;
	ret = kstrtoint(text, 10, &value);
	if (ret)
		return ret;
	if ((unsigned int)value > {upper})
		return -ERANGE;
	WRITE_ONCE({target}, value);
	return count;
}}
"""
v = v[:v.index('/* .text+0xe10')] + writes + v[v.index('#define MI_OPEN'):]
v, tail = v.split('static void create_runtime_proc(void)')
tail = tail.replace('return;', 'return -ENOMEM;', 1).replace('return;', 'goto fail;')
tail = re.sub('066[46]', '0600', tail)
tail, n = re.subn(r'(\t(\w+) = proc_create\(.*?;)', r'\1\n\tif (!\2)\n\t\tgoto fail;', tail)
assert n == 12
v += 'static int create_runtime_proc(void)' + tail[:tail.rindex('}')] + """	return 0;
fail:
	proc_remove(package_rootdir);
	package_rootdir = NULL;
	return -ENOMEM;
}
"""
assert not re.search(r'BUG_ON|find_user|free_uid|0666|simple_strtol', v)
p.with_name('mal-proc.inc').write_text(v)
p.write_text(Path(__file__).with_name('mal-accounting.c').read_text())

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

# Restricted Android hooks cannot be rolled back. Reserve the misc node
# before any registration, gate opens until ready, and disallow unload.
f = root/'metis-final-module.c'
v = f.read_text()
i = v.index('/* Stock init_module')
j = v.index('register_mi_dequeue_task_fair_hook(1',i)
v = '''#include <linux/miscdevice.h>
#include <linux/capability.h>
''' + v[:i] + '''static struct file_operations guarded_ops;
static const struct file_operations *original_ops;
static bool endpoint_ready;
static bool hook_failure;

static int guarded_open(struct inode *inode, struct file *file)
{
	if (!smp_load_acquire(&endpoint_ready))
		return -ENODEV;
	if (!capable(CAP_SYS_ADMIN))
		return -EPERM;
	return original_ops->open ? original_ops->open(inode, file) : 0;
}

static int __init metis_module_init(void)
{
	int ret;

	original_ops = metis_misc.fops;
	if (!original_ops)
		return -EINVAL;
	guarded_ops = *original_ops;
	guarded_ops.owner = THIS_MODULE;
	guarded_ops.open = guarded_open;
	metis_misc.fops = &guarded_ops;
	ret = misc_register(&metis_misc);
	if (ret) {
		metis_misc.fops = original_ops;
		return ret;
	}
	''' + v[j:]
v = v.replace('ret = misc_register(&metis_misc);\n\tframe_boost_start', 'frame_boost_start')
v = v[:v.index('/* Stock cleanup_module')] + 'module_init(metis_module_init);\nMODULE_LICENSE("GPL");\n'
v = v.replace('static bool hook_failure;\n', '')
v = v.replace('#include "metis_io.h"', '#include "metis_io.h"\nstatic bool hook_failure;')
v = v.replace('proc_create("fas", 0644', 'proc_create("fas", 0600')
v,n = re.subn(r'^\t(register_trace_android_[^;]+);',r'\tif (\1)\n\t\thook_failure = true;',v,flags=re.M)
assert n == 5
i = v.rindex('return ret;')
v = v[:i]+'''if (hook_failure || !proc_fas_file) {
		pr_err("metis: incomplete registrations, misc access disabled\\n");
		misc_deregister(&metis_misc);
	} else {
		smp_store_release(&endpoint_ready, true);
	}
	/* Never free text referenced by permanent Android hooks. */
	return 0;''' + v[i+len('return ret;'):]
assert v.count('misc_register(')==1 and v.index('misc_register(')<v.index('register_mi_dequeue_task_fair_hook(1')
f.write_text(v)
