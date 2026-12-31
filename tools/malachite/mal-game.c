// SPDX-License-Identifier: GPL-2.0-only
#include <linux/module.h>
#include <linux/mutex.h>
#include <linux/cpufreq.h>
#include "mal-game.h"

static DEFINE_MUTEX(mal_lock);
#ifdef MAL_FREQ
static mal_freq_fn __rcu mal_freq;
#define MAL_SLOT mal_freq
#define MAL_TYPE mal_freq_fn
#define MAL_BIND mal_bind_freq
#define MAL_UNBIND mal_unbind_freq
#else
const struct mal_game_ops __rcu *mal_game;
#define MAL_SLOT mal_game
#define MAL_TYPE const struct mal_game_ops *
#define MAL_BIND mal_bind_game
#define MAL_UNBIND mal_unbind_game
#endif

int MAL_BIND(MAL_TYPE fn)
{
	int ret = 0;

	if (!fn)
		return -EINVAL;
#ifndef MAL_FREQ
	if (!fn->enabled || !fn->choose || !fn->reserved || !fn->skip_rt ||
	    !fn->skip_move || !fn->skip_idle || !fn->lowest)
		return -EINVAL;
#endif
	mutex_lock(&mal_lock);
	if (rcu_access_pointer(MAL_SLOT))
		ret = -EBUSY;
	else
		rcu_assign_pointer(MAL_SLOT, fn);
	mutex_unlock(&mal_lock);
	return ret;
}
EXPORT_SYMBOL_GPL(MAL_BIND);

void MAL_UNBIND(MAL_TYPE fn)
{
	mutex_lock(&mal_lock);
	if (rcu_access_pointer(MAL_SLOT) == fn) {
		RCU_INIT_POINTER(MAL_SLOT, NULL);
		synchronize_rcu();
	}
	mutex_unlock(&mal_lock);
}
EXPORT_SYMBOL_GPL(MAL_UNBIND);

#ifdef MAL_FREQ
static unsigned int mal_limit_freq(struct cpufreq_policy *policy, unsigned int freq,
				   unsigned long util, unsigned long cap)
{
	unsigned long requested = freq;
	mal_freq_fn fn;
	bool update = false;

	rcu_read_lock();
	fn = rcu_dereference(mal_freq);
	if (fn && policy->cpu < 8)
		fn(NULL, util, freq, cap, &requested, policy, &update);
	rcu_read_unlock();
	/* Keep the thermal and governor ceiling. Never request a boost. */
	if (!update || requested >= freq || requested < READ_ONCE(policy->min) ||
	    requested > READ_ONCE(policy->max))
		return freq;
	return min(freq, cpufreq_driver_resolve_freq(policy, requested));
}
#endif
