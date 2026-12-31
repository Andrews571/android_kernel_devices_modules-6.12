#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Compile-only integration for the pinned OEM reconstruction and MT6878.
Never apply to the baseline or ship these experiments.
"""
from pathlib import Path
import re, shutil, sys
base = Path(__file__).resolve().parent
out, game = map(Path, sys.argv[1:])
for target in (out,game):
    shutil.copyfile(base/'mal-game.h', target/'mal-game.h')
sched = out/'sched'
def edit(path, old, new):
    s = path.read_text()
    if s.count(old) != 1:
        raise ValueError((path,old,s.count(old)))
    path.write_text(s.replace(old,new))

for file in ('fair.c','eas/rt.c','eas/balance.c'):
    f = sched/file
    f.write_text('#include "mal-game.h"\n'+f.read_text())
shutil.copyfile(base/'mal-game.c', out/'mal-game.c')
f = sched/'fair.c'
edit(f, 'weight = cpumask_weight(candidates);',
     'mal_candidates(p, candidates);\n\tweight = cpumask_weight(candidates);')
f = sched/'eas/rt.c'
for mask,flag in [('lowest_mask','false'),('avail_lowest_mask','true')]:
    arg = ('&' if flag=='true' else '')+mask
    anchor = f'cpumask_and({arg}, {arg}, cpu_active_mask);'
    edit(f, anchor, anchor+f'\n\tmal_rt_mask(p, {arg}, {flag});')
f = sched/'eas/balance.c'
edit(f, 'if (p->se.sched_delayed)', 'if (mal_skip(p, dst_cpu) || p->se.sched_delayed)')
edit(f,'if (cpu_paused(this_cpu)) {','if (cpu_paused(this_cpu) || mal_skip(NULL, this_cpu)) {')
tick = 'migrate_running_task(new_cpu, p, rq, MIGR_TICK_PULL_MISFIT_RUNNING);'
edit(f,tick,'if (new_cpu >= 0 && !mal_skip(p, new_cpu))\n\t\t\t\t'+tick)
f = sched/'sugov/cpufreq_sugov_main.c'
s = f.read_text()
start = s.index('static unsigned int get_next_freq_dpt_v2(')
s = s[:start]+'#define MAL_FREQ\n#include "mal-game.c"\n#undef MAL_FREQ\n'+s[start:]
for name,args in [('get_next_freq_dpt_v2','cpu_util_local, arch_scale_cpu_capacity(cpu)'),
                  ('get_next_freq','util, cap')]:
    i=s.index('static unsigned int '+name+'(')
    j=s.index('\n}',i)
    assert s[i:j].count('return freq;') == 1
    s=s[:i]+s[i:j].replace('return freq;',f'return mal_limit_freq(policy, freq, {args});')+s[j:]
f.write_text(s)

# Use the identical native FLT calculation without exporting private scheduler internals.
flt = (sched/'eas/flt_cal.c').read_text()
scale = re.search(r'(?ms)^static inline u64 scale_exec_time\(.*?^\}',flt)[0]
assert 'cap_scale(delta, cie)' in scale and 'cap_scale(delta, fie)' in scale
edit(game/'runtime.c','extern u64 scale_exec_time(u64 runtime, struct rq *rq);',scale)
# Preserve Metis registration. Three newer donor-only paths (VIP masks, affinity,
# second group) have no matching consumer in the target ROM. Leave them disabled.
f = game/'subsystem-lifecycle.c'
v=f.read_text()
v,n=re.subn(r'^\s*(?:un)?register_game_migt_(?!skip_cpus_metis_)\w+_hook\(.*?\);$', '', v, flags=re.M)
assert n == 20, n
v,n=re.subn(r'^\s*(?:(?:un)?register_oem_freq_hook|unregister_trace_android_vh_map_util_freq)\(.*?\);$', '', v, flags=re.M)
assert n==3,n
f.write_text(v)
f=game/'module-lifecycle.c'
edit(f,'int migt_init(void)', '''#include "mal-game.h"
static const struct mal_game_ops policy_ops = {
	.enabled = migt_enable,
	.choose = migt_choose_exclusive_cpu,
	.reserved = migt_skip_cpus,
	.skip_rt = migt_should_skip_this_cpu_rt,
	.skip_move = migt_should_skip_migrate,
	.skip_idle = migt_should_skip_this_cpu,
	.lowest = migt_skip_lowest_rt,
};
int migt_init(void)''')
edit(f,'\tmigt_sched_init();\n\tgame_load_init();','''	ret = migt_sched_init();
	if (ret)
		return ret;
	ret = game_load_init();
	if (ret) {
		migt_sched_exit();
		return ret;
	}''')
edit(f,'\tmigt_sched_enable = migt_enable;', '''	ret = mal_bind_game(&policy_ops);
	if (ret)
		goto remove_device;
	ret = mal_bind_freq(set_next_freq);
	if (ret) {
		mal_unbind_game(&policy_ops);
		goto remove_device;
	}''')
edit(f,'\ndestroy_queue:', '''
remove_device:
	misc_deregister(&migt_misc);
	migt_remove_proc_entries();
destroy_queue:''')
edit(f,'\tframe_load_exit();\n\tmigt_sched_enable = NULL;', '''	mal_unbind_freq(set_next_freq);
	mal_unbind_game(&policy_ops);
	frame_load_exit();''')

# Keep one reference to each original task through the sort. No intrusive
# writes into opaque task state and no release via a re-read owner pointer.
f = game/'worker.c'
v = '#include <linux/slab.h>\n' + f.read_text()
v = v.replace('BUG_ON((u32)source_cpu >= 32);',
              'if ((u32)source_cpu >= nr_cpu_ids || source_cpu >= 32 || !cpu_possible(source_cpu))\n\t\treturn false;')
v = v.replace('struct list_head held, *node, *next;',
              'struct list_head *node;\n\tstruct task_struct **held;\n\tunsigned int refs = 0;')
v = v.replace('worker_snapshot_render(0);', '''held = kcalloc(1024, sizeof(*held), GFP_KERNEL);
	if (!held)
		return false;
	worker_snapshot_render(0);''')
v = v.replace('/* This branch does not consume force_reset_runtime. */','kfree(held);')
v = v.replace('INIT_LIST_HEAD(&held);', '').replace('if (!entry || !entry->task)', 'if (refs >= 1024 || !entry || !entry->task)')
i = v.index('/* Stock takes a second reference')
v = v[:i] + 'held[refs++] = task;\n\t\t' + v[v.index('mi = get_mi_task_struct(task);',i):]
i = v.index('/* Stock writes slot1023')
v = v[:i]+v[v.index('count++;',i):]
i = v.index('/* This node belongs')
v = v[:i]+'''}
	read_unlock_irq(&user_state->lock);
	if (!count)
		goto release;
	''' + v[v.index('sort(user_array',i):]
i = v.index('/* Deliberately no NULL guard')
v = v[:i]+'''clear_candidate:
		''' + v[v.index('user_array[i].unknown_00 = 0;',i):]
v = v.replace('/* Stock skips the release and table clear in this case. */\n\t\t\tcontinue;', 'goto clear_candidate;')
v = v.replace('/* Stock also has no task NULL check on this diagnostic path. */','if (!task)\n\t\t\t\tgoto clear_candidate;')
v = v.replace('/* Stock has no NULL-candidate guard in this selection pass. */','if (!gt)\n\t\t\tcontinue;')
v = v.replace('task = worker_owner(gt);\n\t\tif (i == selected)', 'task = worker_owner(gt);\n\t\tif (!task)\n\t\t\tgoto clear_candidate;\n\t\tif (i == selected)')
v = v.replace('BUG_ON(i >= 1024);','if (i >= 1024)\n\t\t\tbreak;').replace('BUG_ON(count >= 1024);','if (count >= 1024)\n\t\t\t\t\tbreak;')
i = v.index('return true;', v.index('clear_candidate:'))
v = v[:i]+'''release:
	while (refs)
		put_task_struct(held[--refs]);
	kfree(held);
	''' + v[i:]
i = v.index('if (!migt_has_work_todo) {', v.index('int migt_hardwork('))
v = v[:i]+'''if (kthread_should_stop()) {
			__set_current_state(TASK_RUNNING);
			return 0;
		}
		if (!READ_ONCE(migt_has_work_todo)) {
			schedule();
			continue;
		}
		''' + v[v.index('set_current_state(TASK_RUNNING);',i):]
assert 'BUG_ON' not in v and v.count('held[refs++]') == v.count('held[--refs]') == 1
f.write_text(v)

f = game/'user-api.c'
v = f.read_text()
v = v.replace('BUG_ON((u32)admitted > 9);', 'if ((u32)admitted > 9)\n\t\t\treturn -ERANGE;')
v = v.replace('BUG_ON(slot > 20);','if (slot > 20)\n\t\treturn;')
v = v.replace('BUG_ON(cluster == 3 && migt_game_cluster_number > 3);','')
v = v.replace('BUG_ON(index > 20);','if (index > 20)\n\t\treturn -ERANGE;')
v = v.replace('BUG_ON(cluster == 3);','if (cluster >= 3)\n\t\t\treturn -ERANGE;')
v = v.replace('info = &per_cpu(migt_game_load_info, cpu);','if (cpu >= nr_cpu_ids || !cpu_possible(cpu))\n\t\t\t\treturn -ERANGE;\n\t\t\tinfo = &per_cpu(migt_game_load_info, cpu);')
v = v.replace('0664, game_load_dir', '0400, game_load_dir')
v = v.replace('int migt_open(struct inode *inode, struct file *file) { return 0; }',
              'int migt_open(struct inode *inode, struct file *file) { return capable(CAP_SYS_ADMIN) ? 0 : -EPERM; }')
v = v.replace('int migt_mmap(struct file *file, struct vm_area_struct *vma) { return 0; }',
              'int migt_mmap(struct file *file, struct vm_area_struct *vma) { return -EOPNOTSUPP; }')
assert 'BUG_ON' not in v
f.write_text('#include <linux/capability.h>\n'+v)

# Undo ordinary registrations on error. Do not permit unloading a module
# with restricted callbacks that cannot be unregistered.
f = game/'subsystem-lifecycle.c'
v = f.read_text()
i = v.index('thread = kthread_create_on_node')
j = v.index('seqlock_init', i)
v = v[:i]+'''if (migt_sched_header)
		return -EBUSY;
	''' + v[j:]
v = v.replace('register_vip_task_detect(0, game_vvip_task);','''migt_sched_header = register_sysctl_sz("migt", migt_table, 6);
	if (!migt_sched_header)
		return -ENOMEM;
	thread = kthread_create_on_node(migt_hardwork, &g_work, -1, "migt_thread");
	if (IS_ERR_OR_NULL(thread)) {
		unregister_sysctl_table(migt_sched_header);
		migt_sched_header = NULL;
		return thread ? PTR_ERR(thread) : -ENOMEM;
	}
	migt_thread = thread;
	register_vip_task_detect(0, game_vvip_task);''')
v = v.replace('BUG_ON(migt_sched_header != NULL);\n\tmigt_sched_header = register_sysctl_sz("migt", migt_table, 6);','wake_up_process(thread);')
v = v.replace('unregister_vip_task_detect(0);','unregister_render_task_detect(0);\n\tunregister_ui_task_detect(0);\n\tunregister_vip_task_detect(0);')
v = v.replace('kthread_stop(migt_thread);','kthread_stop(migt_thread);\n\tmigt_thread = NULL;')
v = v.replace('group_bits = cpumask_bits(&group)[0];', 'group_bits = cpumask_bits(&group)[0] & cpumask_bits(cpu_possible_mask)[0];')
v = v.replace('BUG_ON(cluster >= 3);', '')
v = v.replace('BUG_ON(game_load_header != NULL);','if (game_load_header)\n\t\treturn -EBUSY;')
v = v.replace('game_load_has_init = 1;', 'if (!game_load_header)\n\t\treturn -ENOMEM;\n\tgame_load_has_init = 1;')
v = v.replace('/* .text+0x5124..0x51cc. The omitted UI/render unregisters are stock behavior. */','')
assert v.count('register_sysctl_sz(')==2
f.write_text('extern void unregister_render_task_detect(unsigned int);\nextern void unregister_ui_task_detect(unsigned int);\n'+v)

f = game/'module-lifecycle.c'
v = f.read_text()
i = v.index('/* The stock misc device')
j = v.index('ret = mal_bind_game',i)
work = v[v.index('INIT_DELAYED_WORK',i):j]
v = v[:i]+v[j:]
v = v.replace('ret = migt_sched_init();', '''if (nr_cpu_ids > 32)
		return -EOPNOTSUPP;
	''' + work + 'ret = migt_sched_init();')
# No asynchronous notifier fallback until its lifetime is proven.
i = v.index('initial_qos_failed:')
j = v.index('init_timers:',i)
v = v[:i]+'''initial_qos_failed:
	if (ret >= 0)
		ret = -EAGAIN;
	goto remove_qos;

''' + v[j:]
i = v.index('unregister_notifier:')
v = v[:i]+v[v.index('game_load_exit();',i):]
v = v.replace('0664, migt_dir', '0400, migt_dir')
i = v.index('create_game_load_proc(migt_dir);')
j = v.index('ret = mal_bind_game',i)
v = v[:i]+'''if (!exec_buckets_entry) {
		ret = -ENOMEM;
		goto remove_device;
	}
	create_game_load_proc(migt_dir);
	''' + v[j:]
v = v.replace('register_mi_sched_enable(0, migt_enable);','''ret = misc_register(&migt_misc);
	if (ret) {
		mal_unbind_freq(set_next_freq);
		mal_unbind_game(&policy_ops);
		goto remove_device;
	}
	register_mi_sched_enable(0, migt_enable);''')
v = v.replace('remove_device:\n\tmisc_deregister(&migt_misc);','remove_device:')
v = v.replace('module_exit(migt_exit);','')
assert v.index('INIT_DELAYED_WORK') < v.index('mal_bind_freq') < v.index('misc_register')
assert 'cpufreq_register_notifier' not in v
f.write_text(v)
