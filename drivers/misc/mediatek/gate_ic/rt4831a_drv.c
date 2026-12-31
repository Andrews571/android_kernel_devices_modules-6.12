// SPDX-License-Identifier: GPL-2.0
/*
 * Copyright (c) 2021 MediaTek Inc.
 */

#include <linux/gpio/consumer.h>
#include <linux/kernel.h>
#include <linux/module.h>
#include <linux/mutex.h>
#include <linux/i2c.h>
#include <linux/i2c-dev.h>
#include <linux/platform_device.h>
#include <linux/slab.h>
#include <linux/string.h>
#include <linux/gpio.h>
#include <linux/of_gpio.h>

#include "gate_i2c.h"

#if IS_ENABLED(CONFIG_LEDS_MTK)
#define LEDS_BRIGHTNESS_CHANGED
#include <linux/leds-mtk.h>
#endif

/*****************************************************************************
 * Define
 *****************************************************************************/
#define GATE_I2C_ID_NAME "gate_ic_i2c_rt4831"

#undef pr_fmt
#define pr_fmt(fmt) KBUILD_MODNAME " %s(%d) :[GATE][I2C] " fmt, __func__, __LINE__

/*****************************************************************************
 * Define Register
 *****************************************************************************/
#define BACKLIGHT_CONFIG_1		0x02
#define BACKLIGHT_CONFIG_2		0x03
#define BACKLIGHT_BRIGHTNESS_LSB	0x04
#define BACKLIGHT_BRIGHTNESS_MSB	0x05
#define BACKLIGHT_AUTO_FREQ_LOW		0x06
#define BACKLIGHT_AUTO_FREQ_HIGH	0x07
#define BACKLIGHT_ENABLE		0x08
#define FLAGS				0x0F
#define BACKLIGHT_OPTION_1		0x10
#define BACKLIGHT_OPTION_2		0x11
#define BACKLIGHT_SMOOTH		0x14

#define BRIGHTNESS_HIGN_OFFSET		0x3
#define BRIGHTNESS_HIGN_MASK		0xFF
#define BRIGHTNESS_LOW_OFFSET		0x0
#define BRIGHTNESS_LOW_MASK		0x7

#define DISPLAY_BIAS_CONFIGURATION_1	0x09
#define DISPLAY_BIAS_CONFIGURATION_2	0x0A
#define DISPLAY_BIAS_CONFIGURATION_3	0x0B
#define LCM_BIAS			0x0C
#define VPOS_BIAS			0x0D
#define VNEG_BIAS			0x0E

/*****************************************************************************
 * GLobal Variable
 *****************************************************************************/
static const struct of_device_id _gate_ic_i2c_of_match[] = {
	{
		.compatible = "mediatek,gate-ic-i2c",
	 },
	{}
};

/* Legacy exports address one controller. Removal drains pending transfers. */
static DEFINE_MUTEX(gate_lock);

struct gate_ic_client {
	struct i2c_client *i2c_client;
	struct gpio_desc *power;
	bool pwm_enable;
	bool powered;
	atomic_t backlight_status;
#ifdef LEDS_BRIGHTNESS_CHANGED
	struct notifier_block notifier;
#endif
};

static struct gate_ic_client *active;

static int gate_send(const char *buf, int len)
{
	int ret;

	lockdep_assert_held(&gate_lock);
	if (!active)
		return -ENODEV;
	ret = i2c_master_send(active->i2c_client, buf, len);
	return ret < 0 || ret == len ? ret : -EIO;
}

static int gate_write(u8 addr, u8 value)
{
	char buf[] = { addr, value };

	return gate_send(buf, sizeof(buf));
}

static int gate_brightness(unsigned int level)
{
	char buf[] = {
		BACKLIGHT_BRIGHTNESS_LSB,
		level & BRIGHTNESS_LOW_MASK,
		(level >> BRIGHTNESS_HIGN_OFFSET) & BRIGHTNESS_HIGN_MASK,
	};

	return gate_send(buf, sizeof(buf));
}

static void _gate_ic_backlight_enable(void)
{
	lockdep_assert_held(&gate_lock);
	if (active->pwm_enable) {
		gate_write(BACKLIGHT_CONFIG_1, 0x6B);
	} else {
		gate_write(BACKLIGHT_CONFIG_1, 0x68);
		if (!atomic_read(&active->backlight_status))
			gate_brightness(0);
	}

	gate_write(BACKLIGHT_CONFIG_2, 0x9D);
	gate_write(BACKLIGHT_OPTION_1, 0x06);
	gate_write(BACKLIGHT_OPTION_2, 0xB7);
	/*bias enable*/
	gate_write(BACKLIGHT_ENABLE, 0x15);
	gate_write(BACKLIGHT_SMOOTH, 0x03);
}

#ifdef LEDS_BRIGHTNESS_CHANGED
static int gate_event(struct notifier_block *nb, unsigned long event, void *data)
{
	struct gate_ic_client *gate = container_of(nb, struct gate_ic_client, notifier);
	struct led_conf_info *led = data;

	if (event == LED_BRIGHTNESS_CHANGED && led)
		atomic_set(&gate->backlight_status, led->cdev.brightness > 0);
	return NOTIFY_DONE;
}
#endif

int _gate_ic_backlight_set(unsigned int level)
{
	guard(mutex)(&gate_lock);
	return gate_brightness(level);
}
EXPORT_SYMBOL_GPL(_gate_ic_backlight_set);

int _gate_ic_i2c_read_bytes(unsigned char addr, unsigned char *data)
{
	int ret;

	if (!data)
		return -EINVAL;
	guard(mutex)(&gate_lock);
	ret = gate_send((const char *)&addr, 1);
	if (ret < 0)
		return ret;
	ret = i2c_master_recv(active->i2c_client, (char *)data, 1);
	return ret == 0 ? -EIO : ret;
}
EXPORT_SYMBOL_GPL(_gate_ic_i2c_read_bytes);

int _gate_ic_i2c_write_bytes(unsigned char addr, unsigned char value)
{
	guard(mutex)(&gate_lock);
	return gate_write(addr, value);
}
EXPORT_SYMBOL_GPL(_gate_ic_i2c_write_bytes);

void _gate_ic_Power_on(void)
{
	guard(mutex)(&gate_lock);
	if (!active || active->powered)
		return;
	gpiod_set_value_cansleep(active->power, 1);
	active->powered = true;
	_gate_ic_backlight_enable();
}
EXPORT_SYMBOL_GPL(_gate_ic_Power_on);

void _gate_ic_Power_off(void)
{
	guard(mutex)(&gate_lock);
	if (!active || !active->powered || atomic_read(&active->backlight_status))
		return;
	gpiod_set_value_cansleep(active->power, 0);
	active->powered = false;
}
EXPORT_SYMBOL_GPL(_gate_ic_Power_off);

void _gate_ic_i2c_panel_bias_enable(unsigned int power_status)
{
	guard(mutex)(&gate_lock);
	if (!active)
		return;
	if (power_status) {
		gate_write(DISPLAY_BIAS_CONFIGURATION_2, 0x11);
		gate_write(DISPLAY_BIAS_CONFIGURATION_3, 0x00);
		/* set bias to 5.4v */
		gate_write(LCM_BIAS, 0x24);
		gate_write(VPOS_BIAS, 0x1c);
		gate_write(VNEG_BIAS, 0x1c);
		/* set dsv FPWM mode */
		gate_write(0xF0, 0x69);
		gate_write(0xB1, 0x6c);
		/* bias enable */
		gate_write(DISPLAY_BIAS_CONFIGURATION_1, 0x9e);
	} else {
		gate_write(DISPLAY_BIAS_CONFIGURATION_1, 0x18);
	}
}
EXPORT_SYMBOL_GPL(_gate_ic_i2c_panel_bias_enable);

/*****************************************************************************
 * Function
 *****************************************************************************/

static int _gate_ic_i2c_probe(struct i2c_client *client)
{
	struct device *dev = &client->dev;
	struct gate_ic_client *gate;
	u32 pwm = 0;
#ifdef LEDS_BRIGHTNESS_CHANGED
	int ret;
#endif

	guard(mutex)(&gate_lock);
	if (active)
		return -EBUSY;
	gate = devm_kzalloc(dev, sizeof(*gate), GFP_KERNEL);
	if (!gate)
		return -ENOMEM;
	gate->i2c_client = client;
	gate->power = devm_gpiod_get(dev, "gate-power", GPIOD_OUT_HIGH);
	if (IS_ERR(gate->power))
		return dev_err_probe(dev, PTR_ERR(gate->power), "gate-power GPIO unavailable\n");
	gate->powered = true;
	of_property_read_u32(dev->of_node, "pwm-enable", &pwm);
	gate->pwm_enable = !!pwm;
	atomic_set(&gate->backlight_status, 0);
#ifdef LEDS_BRIGHTNESS_CHANGED
	gate->notifier.notifier_call = gate_event;
	ret = mtk_leds_register_notifier(&gate->notifier);
	if (ret)
		return ret;
#endif
	i2c_set_clientdata(client, gate);
	active = gate;
	return 0;
}

static void _gate_ic_i2c_remove(struct i2c_client *client)
{
#ifdef LEDS_BRIGHTNESS_CHANGED
	struct gate_ic_client *gate = i2c_get_clientdata(client);

	mtk_leds_unregister_notifier(&gate->notifier);
#endif
	guard(mutex)(&gate_lock);
	active = NULL;
	i2c_set_clientdata(client, NULL);
}

static const struct i2c_device_id _gate_ic_i2c_id[] = {
	{GATE_I2C_ID_NAME, 0},
	{}
};

static struct i2c_driver _gate_ic_i2c_driver = {
	.id_table = _gate_ic_i2c_id,
	.probe = _gate_ic_i2c_probe,
	.remove = _gate_ic_i2c_remove,
	.driver = {
		   .owner = THIS_MODULE,
		   .name = GATE_I2C_ID_NAME,
		   .of_match_table = _gate_ic_i2c_of_match,
		   },
};

module_i2c_driver(_gate_ic_i2c_driver);

MODULE_AUTHOR("Mediatek Corporation");
MODULE_DESCRIPTION("MTK RT4831 I2C Driver");
MODULE_LICENSE("GPL");
