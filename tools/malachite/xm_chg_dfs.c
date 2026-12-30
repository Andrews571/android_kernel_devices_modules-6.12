// SPDX-License-Identifier: GPL-2.0-only
// Read-only subset of Xiaomi charge fault reporting for MT6878.
// No changes to charger policy, current limits, JEITA thresholds or firmware.
#include <linux/module.h>
#include <linux/of.h>
#include <linux/platform_device.h>
#include <linux/power_supply.h>
#include <linux/notifier.h>
#include <linux/workqueue.h>
#include <linux/ratelimit.h>
#include <miev/mievent.h>
#include "charger_class.h"

struct xm_dfs {
	struct notifier_block cp_nb;
	struct notifier_block psy_nb;
	struct charger_device *cp;
	struct power_supply *battery;
	struct work_struct sample;
	struct ratelimit_state limit;
	int last_health;
	int low, high;
};

static void xm_report(struct xm_dfs *d, unsigned int id, const char *tag,
		      bool thermal, int temp, bool charging)
{
	struct misight_mievent *event;
	int err;

	if (!__ratelimit(&d->limit))
		return;
	event = cdev_tevent_alloc(id);
	if (!event)
		return;
	err = cdev_tevent_add_str(event, thermal ? "chgStatInfo" : "chgErrInfo", tag);
	if (!err && thermal)
		err = cdev_tevent_add_int(event, "tbat", temp / 10);
	if (!err && thermal)
		err = cdev_tevent_add_int(event, id == 909009001 ? "tbatMax" : "tbatMin",
					   (id == 909009001 ? d->high : d->low) / 10);
	if (!err && thermal)
		err = cdev_tevent_add_int(event, "isCharging", charging);
	if (!err)
		cdev_tevent_write(event);
	cdev_tevent_destroy(event);
}

static int xm_cp_event(struct notifier_block *nb, unsigned long code, void *ptr)
{
	struct xm_dfs *d = container_of(nb, struct xm_dfs, cp_nb);

	switch (code) {
	case CHARGER_DEV_NOTIFY_VBUS_OVP:
		if (!ptr || !((struct chgdev_notify *)ptr)->vbusov_stat)
			return NOTIFY_DONE;
		xm_report(d, 909002004, "CpVbusOVP", false, 0, false);
		break;
	case CHARGER_DEV_NOTIFY_IBUSOCP:
		xm_report(d, 909002005, "CpIbusOCP", false, 0, false);
		break;
	case CHARGER_DEV_NOTIFY_BAT_OVP:
		xm_report(d, 909002006, "CpVbatOVP", false, 0, false);
		break;
	case CHARGER_DEV_NOTIFY_IBATOCP:
		xm_report(d, 909002007, "CpIbatOCP", false, 0, false);
		break;
	default:
		return NOTIFY_DONE;
	}
	return NOTIFY_OK;
}

static void xm_sample(struct work_struct *work)
{
	struct xm_dfs *d = container_of(work, struct xm_dfs, sample);
	union power_supply_propval h, t, s;

	if (power_supply_get_property(d->battery, POWER_SUPPLY_PROP_HEALTH, &h) ||
	    power_supply_get_property(d->battery, POWER_SUPPLY_PROP_TEMP, &t) ||
	    power_supply_get_property(d->battery, POWER_SUPPLY_PROP_STATUS, &s))
		return;
	d->high = max(d->high, t.intval);
	d->low = min(d->low, t.intval);
	if (h.intval == d->last_health)
		return;
	d->last_health = h.intval;
	if (h.intval == POWER_SUPPLY_HEALTH_OVERHEAT)
		xm_report(d, 909009001, "TbatHot", true, t.intval,
			  s.intval == POWER_SUPPLY_STATUS_CHARGING);
	else if (h.intval == POWER_SUPPLY_HEALTH_COLD)
		xm_report(d, 909009002, "TbatCold", true, t.intval,
			  s.intval == POWER_SUPPLY_STATUS_CHARGING);
}

static int xm_psy_event(struct notifier_block *nb, unsigned long code, void *ptr)
{
	struct xm_dfs *d = container_of(nb, struct xm_dfs, psy_nb);

	if (code == PSY_EVENT_PROP_CHANGED && ptr == d->battery)
		schedule_work(&d->sample);
	return NOTIFY_DONE;
}

static int xm_probe(struct platform_device *pdev)
{
	struct xm_dfs *d = devm_kzalloc(&pdev->dev, sizeof(*d), GFP_KERNEL);
	int ret;

	if (!d)
		return -ENOMEM;
	d->battery = power_supply_get_by_name("battery");
	if (!d->battery)
		return -EPROBE_DEFER;
	d->cp = get_charger_by_name("cp_master");
	if (!d->cp)
		d->cp = get_charger_by_name("cp_standalone");
	if (!d->cp) {
		ret = -EPROBE_DEFER;
		goto put_bat;
	}
	d->low = INT_MAX;
	d->high = INT_MIN;
	ratelimit_state_init(&d->limit, 60 * HZ, 6);
	INIT_WORK(&d->sample, xm_sample);
	d->cp_nb.notifier_call = xm_cp_event;
	d->psy_nb.notifier_call = xm_psy_event;
	ret = register_charger_device_notifier(d->cp, &d->cp_nb);
	if (ret)
		goto put_cp;
	ret = power_supply_reg_notifier(&d->psy_nb);
	if (ret)
		goto unreg_cp;
	platform_set_drvdata(pdev, d);
	schedule_work(&d->sample);
	return 0;

unreg_cp:
	unregister_charger_device_notifier(d->cp, &d->cp_nb);
put_cp:
	put_device(&d->cp->dev);
put_bat:
	power_supply_put(d->battery);
	return ret;
}

static void xm_remove(struct platform_device *pdev)
{
	struct xm_dfs *d = platform_get_drvdata(pdev);

	power_supply_unreg_notifier(&d->psy_nb);
	unregister_charger_device_notifier(d->cp, &d->cp_nb);
	cancel_work_sync(&d->sample);
	put_device(&d->cp->dev);
	power_supply_put(d->battery);
}

static const struct of_device_id xm_ids[] = {
	{ .compatible = "xiaomi,xm-chg-dfs" }, {}
};
MODULE_DEVICE_TABLE(of, xm_ids);
static struct platform_driver xm_driver = {
	.probe = xm_probe,
	.remove = xm_remove,
	.driver = { .name = "xm_chg_dfs", .of_match_table = xm_ids },
};
module_platform_driver(xm_driver);
MODULE_DESCRIPTION("Malachite charge pump and battery health diagnostics");
MODULE_LICENSE("GPL");
