// SPDX-License-Identifier: GPL-2.0-only
#include <linux/module.h>
#include <linux/tracepoint.h>

int mctrl_init(void);
void mctrl_exit(void);
int smart_cache_init(void);
void smart_cache_exit(void);

static int __init sc_start(void)
{
	int ret = mctrl_init();

	if (ret)
		return ret;
	ret = smart_cache_init();
	if (ret) {
		mctrl_exit();
		tracepoint_synchronize_unregister();
	}
	return ret;
}

static void __exit sc_stop(void)
{
	smart_cache_exit();
	tracepoint_synchronize_unregister();
	mctrl_exit();
	tracepoint_synchronize_unregister();
}
module_init(sc_start);
module_exit(sc_stop);
MODULE_LICENSE("GPL");
MODULE_DESCRIPTION("Smart cache for malachite");
