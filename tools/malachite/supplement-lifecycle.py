#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
from pathlib import Path
import re
import sys
root = Path(sys.argv[1])

p = root / 'miev/midevice.c'
s = p.read_text()
def once(old, new):
    global s
    if s.count(old) != 1:
        raise ValueError(old)
    s = s.replace(old, new)
# fops.owner handles module references. Never publish a partially ready FIFO.
once('try_module_get(THIS_MODULE);', 'if (!smp_load_acquire(&bInited))\n\t\treturn -ENODEV;')
once('module_put(THIS_MODULE);', '')
once('bInited = 1;', 'smp_store_release(&bInited, 1);')
once('goto err_mem_alloc;', 'ret = -ENOMEM;\n\t\t\tgoto err_mem_alloc;')
once('flush_workqueue(miev_workqueue);', '')
once('\tbInited = 0;', '\tWRITE_ONCE(bInited, 0);\n\tflush_workqueue(miev_workqueue);')
p.write_text(s)

p = root / 'binder_prio/binder_prio.c'
s = p.read_text()
a = s.index('int __init binder_prio_init')
hooks = re.findall(r'^\s*(register_trace_android_vh_\w+\(\w+, NULL\));', s[a:], re.M)
if len(hooks) != 4:
    raise ValueError(hooks)
new = 'static int __init binder_prio_init(void)\n{\n\tint ret;\n'
for i, hook in enumerate(hooks):
    new += f'\tret = {hook};\n\tif (ret)\n\t\tgoto undo{i};\n'
new += '\tsysctl_header = register_sysctl("binder_prio", binder_prio_table);\n'
new += '\tif (sysctl_header)\n\t\treturn 0;\n\tret = -ENOMEM;\n'
for i in reversed(range(len(hooks))):
    new += f'\tun{hooks[i]};\nundo{i}:\n'
new += '\ttracepoint_synchronize_unregister();\n\treturn ret;\n}\n'
new += 'static void __exit binder_prio_exit(void)\n{\n\tunregister_sysctl_table(sysctl_header);\n'
new += ''.join('\tun' + hook + ';\n' for hook in reversed(hooks))
new += '\ttracepoint_synchronize_unregister();\n}\n'
p.write_text(s[:a] + new + s[s.index('module_init(binder_prio_init);'):])

# The cpuidle API does not export an unregister operation. Avoid a dangling
# governor after rmmod and unwind the hotplug callbacks on registration error.
p = root / 'gov/lpm-mhsp.c'
s = p.read_text()
a = s.index('static int __init mtk_cpuidle_gov_init')
b = s.index('MODULE_LICENSE(', a)
p.write_text(s[:a] + """static int __init mtk_cpuidle_gov_init(void)
{
	int state, ret;

	lpm_gov_enabled();
	state = cpuhp_setup_state(CPUHP_AP_ONLINE_DYN, "mtk-cpu-lpm",
				   lpm_online_cpu, lpm_offline_cpu);
	if (state < 0)
		return state;
	ret = cpuidle_register_governor(&mtk_gov_drv);
	if (ret) {
		cpuhp_remove_state(state);
		return ret;
	}
	lpm_gov_fs_init();
	return 0;
}
module_init(mtk_cpuidle_gov_init);

""" + s[b:])
