/* SPDX-License-Identifier: GPL-2.0-only */
#ifndef MALACHITE_GAME_POLICY_H
#define MALACHITE_GAME_POLICY_H
#include <linux/cpumask.h>
#include <linux/rcupdate.h>
#include <linux/sched.h>
struct cpufreq_policy;
struct mal_game_ops {
	int (*enabled)(void);
	int (*choose)(struct task_struct *);
	bool (*reserved)(struct cpumask *);
	bool (*skip_rt)(struct task_struct *, unsigned int);
	bool (*skip_move)(struct task_struct *, unsigned int);
	bool (*skip_idle)(unsigned int);
	void (*lowest)(struct cpumask *);
};
typedef void (*mal_freq_fn)(void *, unsigned long, unsigned long, unsigned long,
			    unsigned long *, struct cpufreq_policy *, bool *);
int mal_bind_game(const struct mal_game_ops *ops);
void mal_unbind_game(const struct mal_game_ops *ops);
int mal_bind_freq(mal_freq_fn fn);
void mal_unbind_freq(mal_freq_fn fn);

extern const struct mal_game_ops __rcu *mal_game;
static inline const struct mal_game_ops *mal_active(void)
{
	const struct mal_game_ops *ops = rcu_dereference(mal_game);

	return ops && ops->enabled() ? ops : NULL;
}

/* Only narrow a nonempty set already selected by MediaTek. */
static inline void mal_candidates(struct task_struct *p, struct cpumask *mask)
{
	const struct mal_game_ops *ops;
	cpumask_t reserved;
	int cpu;

	rcu_read_lock();
	ops = mal_active();
	if (ops && !cpumask_empty(mask)) {
		cpu = ops->choose(p);
		if (cpu >= 0 && cpu < nr_cpu_ids && cpumask_test_cpu(cpu, mask) &&
		    cpumask_test_cpu(cpu, p->cpus_ptr) && cpu_active(cpu)) {
			cpumask_copy(mask, cpumask_of(cpu));
		} else if (cpu < 0) {
			cpumask_clear(&reserved);
			if (ops->reserved(&reserved) && !cpumask_subset(mask, &reserved))
				cpumask_andnot(mask, mask, &reserved);
		}
	}
	rcu_read_unlock();
}

static inline void mal_rt_mask(struct task_struct *p, struct cpumask *mask, bool lowest)
{
	const struct mal_game_ops *ops;
	cpumask_t trial;
	int cpu;

	rcu_read_lock();
	ops = mal_active();
	if (ops) {
		cpumask_copy(&trial, mask);
		if (lowest)
			ops->lowest(&trial);
		else
			for_each_cpu(cpu, mask)
				if (ops->skip_rt(p, cpu))
					cpumask_clear_cpu(cpu, &trial);
		if (!cpumask_empty(&trial) && cpumask_subset(&trial, mask))
			cpumask_copy(mask, &trial);
	}
	rcu_read_unlock();
}

static inline bool mal_skip(struct task_struct *p, int cpu)
{
	const struct mal_game_ops *ops;
	bool skip = false;

	if (cpu < 0 || cpu >= nr_cpu_ids)
		return false;
	rcu_read_lock();
	ops = mal_active();
	if (ops)
		skip = p ? ops->skip_move(p, cpu) : ops->skip_idle(cpu);
	rcu_read_unlock();
	return skip;
}
#endif
