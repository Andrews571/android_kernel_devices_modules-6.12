// SPDX-License-Identifier: GPL-2.0-only
/* The build prepares the matching ACK timeline implementation next to us. */
#include <linux/miscdevice.h>
#include <linux/module.h>
#include "timeline.inc"

static_assert(SW_SYNC_IOC_CREATE_FENCE == 0xc0285700U);
static_assert(SW_SYNC_IOC_INC == 0x40045701U);

static struct miscdevice sync_device = {
	.minor = MISC_DYNAMIC_MINOR,
	.name = "mi_sw_sync",
	.fops = &sw_sync_debugfs_fops,
	.mode = 0600,
};

static int __init mi_sync_init(void)
{
	return misc_register(&sync_device);
}

/* Exported fences can outlive the device fd. Keep the callbacks resident. */
module_init(mi_sync_init);
MODULE_DESCRIPTION("Malachite software timeline compatibility device");
MODULE_LICENSE("GPL");
