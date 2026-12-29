// SPDX-License-Identifier: GPL-2.0-only
// Read-only Xiaomi proc ABI. Never change a frequency policy.
#include <linux/cpufreq.h>
#include <linux/module.h>
#include <linux/proc_fs.h>
#include <linux/seq_file.h>

static struct proc_dir_entry *entry;

static int maxfreq_show(struct seq_file *seq, void *unused)
{
	unsigned int cpu, khz = 0;

	for_each_possible_cpu(cpu) {
		struct cpufreq_policy *policy = cpufreq_cpu_get(cpu);

		if (!policy)
			continue;
		khz = max(khz, READ_ONCE(policy->cpuinfo.max_freq));
		cpufreq_cpu_put(policy);
	}
	if (!khz)
		return -EAGAIN;

	/* The board interface truncates GHz to one decimal place. */
	seq_printf(seq, "%u.%u\n", khz / 1000000, khz / 100000 % 10);
	return 0;
}

static int __init maxfreq_init(void)
{
	entry = proc_create_single("cpumaxfreq", 0444, NULL, maxfreq_show);
	return entry ? 0 : -ENOMEM;
}

static void __exit maxfreq_exit(void)
{
	proc_remove(entry);
}

module_init(maxfreq_init);
module_exit(maxfreq_exit);
MODULE_DESCRIPTION("Malachite maximum CPU frequency in GHz");
MODULE_LICENSE("GPL v2");
