// SPDX-License-Identifier: GPL-2.0-only
// MT6878 CN antenna status reporter. No transmit-power controls.
#include <linux/gpio/consumer.h>
#include <linux/interrupt.h>
#include <linux/module.h>
#include <linux/of.h>
#include <linux/platform_device.h>
#include <linux/pm_wakeirq.h>
#include <linux/workqueue.h>
#include <net/genetlink.h>

struct antenna {
	struct device *dev;
	struct gpio_desc *pin;
	struct delayed_work work;
	u32 delay_ms;
	int irq;
};

static struct genl_family family;
static int last_value = -1;

static int announce(int value)
{
	struct sk_buff *msg;
	void *hdr;

	if (value < 0)
		return -ENODATA;
	msg = genlmsg_new(nla_total_size(sizeof(u32)), GFP_KERNEL);
	if (!msg)
		return -ENOMEM;
	hdr = genlmsg_put(msg, 0, 0, &family, 0, 2);
	if (!hdr || nla_put_u32(msg, 1, value)) {
		nlmsg_free(msg);
		return -EMSGSIZE;
	}
	genlmsg_end(msg, hdr);
	return genlmsg_multicast(&family, msg, 0, 0, GFP_KERNEL);
}

static int ready(struct sk_buff *skb, struct genl_info *info)
{
	return announce(READ_ONCE(last_value));
}

static const struct nla_policy policy[2] = {
	[1] = { .type = NLA_U32 },
};

static const struct genl_ops ops[] = {
	{ .cmd = 1, .flags = GENL_ADMIN_PERM, .doit = ready },
};

static const struct genl_multicast_group groups[] = {
	{ .name = "sar_event" },
};

static struct genl_family family = {
	.name = "wifi_sar",
	.version = 1,
	.maxattr = 1,
	.policy = policy,
	.module = THIS_MODULE,
	.ops = ops,
	.n_ops = ARRAY_SIZE(ops),
	.mcgrps = groups,
	.n_mcgrps = ARRAY_SIZE(groups),
	.resv_start_op = 3,
};

static void sample(struct work_struct *w)
{
	struct antenna *a = container_of(to_delayed_work(w), struct antenna, work);
	int value = gpiod_get_raw_value_cansleep(a->pin);

	if (value < 0) {
		dev_err_ratelimited(a->dev, "antenna read failed %d\n", value);
		return;
	}
	WRITE_ONCE(last_value, value);
	announce(value);
}

static irqreturn_t changed(int irq, void *arg)
{
	struct antenna *a = arg;

	pm_wakeup_event(a->dev, a->delay_ms + 250);
	mod_delayed_work(system_wq, &a->work, msecs_to_jiffies(a->delay_ms));
	return IRQ_HANDLED;
}

static bool cn_board(void)
{
	struct device_node *node = of_find_node_by_path("/chosen");
	const char *info, *p;
	bool cn = false;

	if (!node)
		return false;
	if (!of_property_read_string(node, "hwinfo", &info)) {
		p = strstr(info, "androidboot.hwc=");
		if (p && (p == info || p[-1] == ' ')) {
			p += strlen("androidboot.hwc=");
			cn = !strncmp(p, "CN", 2) && (!p[2] || p[2] == ' ');
		}
	}
	of_node_put(node);
	return cn;
}

static int antenna_probe(struct platform_device *pdev)
{
	struct device *dev = &pdev->dev;
	struct antenna *a;
	int err;

	if (!cn_board())
		return -ENODEV;
	a = devm_kzalloc(dev, sizeof(*a), GFP_KERNEL);
	if (!a)
		return -ENOMEM;
	a->dev = dev;
	a->delay_ms = 50;
	of_property_read_u32(dev->of_node, "debounce-time", &a->delay_ms);
	if (a->delay_ms > 5000)
		return -EINVAL;
	a->pin = devm_gpiod_get(dev, "status", GPIOD_IN);
	if (IS_ERR(a->pin))
		return PTR_ERR(a->pin);
	a->irq = gpiod_to_irq(a->pin);
	if (a->irq < 0)
		return a->irq;
	INIT_DELAYED_WORK(&a->work, sample);
	platform_set_drvdata(pdev, a);
	err = genl_register_family(&family);
	if (err)
		return err;
	err = device_init_wakeup(dev, true);
	if (err)
		goto unregister;
	err = devm_request_threaded_irq(dev, a->irq, NULL, changed,
				IRQF_ONESHOT | IRQF_TRIGGER_RISING | IRQF_TRIGGER_FALLING,
				dev_name(dev), a);
	if (err)
		goto disable;
	err = dev_pm_set_wake_irq(dev, a->irq);
	if (err) {
		devm_free_irq(dev, a->irq, a);
		cancel_delayed_work_sync(&a->work);
		goto disable;
	}
	mod_delayed_work(system_wq, &a->work, 0);
	return 0;
disable:
	device_init_wakeup(dev, false);
unregister:
	genl_unregister_family(&family);
	WRITE_ONCE(last_value, -1);
	return err;
}

static void antenna_remove(struct platform_device *pdev)
{
	struct antenna *a = platform_get_drvdata(pdev);

	dev_pm_clear_wake_irq(a->dev);
	devm_free_irq(a->dev, a->irq, a);
	cancel_delayed_work_sync(&a->work);
	device_init_wakeup(a->dev, false);
	genl_unregister_family(&family);
	WRITE_ONCE(last_value, -1);
}

static const struct of_device_id matches[] = {
	{ .compatible = "wlan,xiaomi_wifi_gpio" }, {}
};
MODULE_DEVICE_TABLE(of, matches);
static struct platform_driver antenna_driver = {
	.probe = antenna_probe,
	.remove = antenna_remove,
	.driver = { .name = "xiaomi_wifi_gpio", .of_match_table = matches },
};
module_platform_driver(antenna_driver);
MODULE_LICENSE("GPL");
