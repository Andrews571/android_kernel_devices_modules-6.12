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
