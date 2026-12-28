// SPDX-License-Identifier: GPL-2.0
/*
 * Copyright (C) 2021 MediaTek Inc.
 */

#include <linux/kernel.h>
#include <linux/module.h>
#include <linux/of.h>
#include <linux/of_platform.h>
#include <linux/platform_device.h>
#include <linux/pm_runtime.h>

static void scpsys_drop_reference(void *data)
{
	pm_runtime_put_sync(data);
}

static int pd_bring_up_probe(struct platform_device *pdev)
{
	struct device *dev = &pdev->dev;
	int ret;

	ret = devm_pm_runtime_enable(dev);
	if (ret)
		return ret;
	ret = pm_runtime_resume_and_get(dev);
	if (ret < 0)
		return ret;
	return devm_add_action_or_reset(dev, scpsys_drop_reference, dev);
}

static int pd_post_ao_probe(struct platform_device *pdev)
{
	u32 enabled;

	if (of_property_read_u32(pdev->dev.of_node, "mediatek,post_ao", &enabled) ||
	    enabled != 1)
		return devm_pm_runtime_enable(&pdev->dev);

	return pd_bring_up_probe(pdev);
}

static const struct of_device_id scpsys_bring_up_id_table[] = {
	{
		.compatible = "mediatek,scpsys-bringup",
		.data = pd_bring_up_probe,
	}, {
		.compatible = "mediatek,scpsys-bring-up",
		.data = pd_bring_up_probe,
	}, {
		.compatible = "mediatek,scpsys-post-ao",
		.data = pd_post_ao_probe,
	}, {
		/* sentinel */
	}
};

static int scpsys_bring_up_probe(struct platform_device *pdev)
{
	int (*pd_probe)(struct platform_device *pd);
	int r;

	pd_probe = of_device_get_match_data(&pdev->dev);
	if (!pd_probe)
		return -EINVAL;

	r = pd_probe(pdev);
	if (r)
		dev_err(&pdev->dev,
			"could not register power-domain provider: %s: %d\n",
			pdev->name, r);

	return r;
}

static struct platform_driver scpsys_bring_up = {
	.probe          = scpsys_bring_up_probe,
	.driver         = {
		.name   = "scpsys_bring_up",
		.owner  = THIS_MODULE,
		.of_match_table = scpsys_bring_up_id_table,
	},
};
module_platform_driver(scpsys_bring_up);
MODULE_LICENSE("GPL");
