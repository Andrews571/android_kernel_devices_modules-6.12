# SPDX-License-Identifier: GPL-2.0
"""Exercise the real RT4831A callbacks on the host. No GPIO or I2C access."""
from pathlib import Path
import subprocess
import tempfile

driver = Path("drivers/misc/mediatek/gate_ic/rt4831a_drv.c").read_text()
defs = driver[driver.index("#define BACKLIGHT_CONFIG_1"):driver.index("static const struct of_device_id")]
body = driver[driver.index("static DEFINE_MUTEX"):driver.index("static const struct i2c_device_id")]
host = r"""
#include <assert.h>
#include <stdint.h>
#include <errno.h>
#include <stdlib.h>
#include <stdbool.h>
#include <stddef.h>
#include <string.h>
typedef uint8_t u8;
typedef uint32_t u32;
typedef int atomic_t;
#define atomic_read(p) (*(p))
#define atomic_set(p,v) (*(p)=(v))
#define EXPORT_SYMBOL_GPL(x)
#define DEFINE_MUTEX(x) int x
#define lockdep_assert_held(p) assert(*(p)==1)
static void unlock(int **p) { assert(**p==1); **p=0; }
static int *take(int *p) { assert(!*p); *p=1; return p; }
#define guard(t) int *held __attribute__((cleanup(unlock))) = take
#define container_of(p,t,f) ((t *)((char *)(p)-offsetof(t,f)))
#define LED_BRIGHTNESS_CHANGED 1
#define NOTIFY_DONE 0
#define GFP_KERNEL 0
#define GPIOD_OUT_HIGH 1
#define IS_ERR(x) ((x)==NULL)
#define PTR_ERR(x) (-EAGAIN)
#define dev_err_probe(d,e,s) (e)
struct device { void *of_node; };
struct gpio_desc { int level; };
struct i2c_client { struct device dev; void *data; };
struct notifier_block { int (*notifier_call)(struct notifier_block *,unsigned long,void *); };
struct led_conf_info { struct { int brightness; } cdev; };
static int fail_gpio, sends, reads, transfer=99, mock_pwm=-1;
static void *resource;
static struct gpio_desc gpio;
static struct notifier_block *listener;
static unsigned char last[3];
#define devm_kzalloc(d,n,g) ((void)(d),resource=calloc(1,n))
#define devm_gpiod_get(d,n,v) (fail_gpio ? NULL : (gpio.level=(v), &gpio))
#define gpiod_set_value_cansleep(p,v) ((p)->level=(v))
#define i2c_set_clientdata(c,p) ((c)->data=(p))
#define i2c_get_clientdata(c) ((c)->data)
#define of_property_read_u32(d,n,v) do {if(mock_pwm>=0) *(v)=mock_pwm;} while(0)
#ifdef LEDS_BRIGHTNESS_CHANGED
static int fail_reg;
static int mtk_leds_register_notifier(struct notifier_block *nb) {
    assert(!listener);
    if(fail_reg) return -EBUSY;
    listener=nb;
    return 0;
}
static int mtk_leds_unregister_notifier(struct notifier_block *nb) {
    assert(nb && listener==nb);
    listener=NULL;
    return 0;
}
#endif
static int i2c_master_send(struct i2c_client *c,const char *buf,int n) {
    assert(c->data && n>0 && n<=3);
    memcpy(last,buf,n);
    sends++;
    return transfer==99 ? n : transfer;
}
static int i2c_master_recv(struct i2c_client *c,char *buf,int len) {
    assert(c->data && len==1);
    reads++;
    *buf=42;
    return 1;
}
"""
tests = r"""
int main(void) {
    struct i2c_client c={0}, other={0};
    unsigned char byte=0;
    assert(_gate_ic_backlight_set(0)==-ENODEV);
    assert(_gate_ic_i2c_read_bytes(0,NULL)==-EINVAL);
    fail_gpio=1;
    assert(_gate_ic_i2c_probe(&c)==-EAGAIN && !active);
    free(resource);
    fail_gpio=0;
#ifdef LEDS_BRIGHTNESS_CHANGED
    fail_reg=1;
    assert(_gate_ic_i2c_probe(&c)==-EBUSY && !active && !listener);
    free(resource);
    fail_reg=0;
#endif
    assert(!_gate_ic_i2c_probe(&c) && active && !active->pwm_enable);
    assert(_gate_ic_i2c_probe(&other)==-EBUSY);
    assert(_gate_ic_backlight_set(2047)==3 && last[0]==4 && last[1]==7 && last[2]==255);
    transfer=1;
    assert(_gate_ic_i2c_write_bytes(1,2)==-EIO);
    transfer=0;
    assert(_gate_ic_i2c_read_bytes(1,&byte)==-EIO && !reads);
    transfer=-ETIMEDOUT;
    assert(_gate_ic_i2c_read_bytes(1,&byte)==-ETIMEDOUT && !reads);
    transfer=99;
    assert(_gate_ic_i2c_read_bytes(1,&byte)==1 && reads==1 && byte==42);
#ifdef LEDS_BRIGHTNESS_CHANGED
    struct led_conf_info led={{1}};
    listener->notifier_call(listener,LED_BRIGHTNESS_CHANGED,&led);
    _gate_ic_Power_off();
    assert(gpio.level==1);
    led.cdev.brightness=0;
    listener->notifier_call(listener,LED_BRIGHTNESS_CHANGED,&led);
#endif
    _gate_ic_Power_off();
    assert(!gpio.level);
    _gate_ic_Power_on();
    assert(gpio.level==1);
    _gate_ic_i2c_remove(&c);
    free(resource);
    assert(!listener && !active && !c.data);
    int old=sends;
    _gate_ic_i2c_panel_bias_enable(1);
    _gate_ic_Power_on();
    _gate_ic_Power_off();
    assert(_gate_ic_i2c_write_bytes(1,2)==-ENODEV && old==sends);
    mock_pwm=1;
    assert(!_gate_ic_i2c_probe(&other) && active->pwm_enable);
    _gate_ic_i2c_remove(&other);
    free(resource);
    assert(!gate_lock && !listener && !active);
    return 0;
}
"""
with tempfile.TemporaryDirectory() as folder:
    exe = Path(folder)/"callbacks"
    for flags in ([],["-DLEDS_BRIGHTNESS_CHANGED"]):
        subprocess.run(["cc","-std=gnu11","-Wall","-Werror",*flags,"-x","c","-","-o",exe],
                       input=host+defs+body+tests,text=True,check=True)
        subprocess.run([exe],check=True)
print("RT4831A host callback tests passed with and without LED notifications")

led = Path("drivers/leds/leds-mtk-disp.c").read_text()
callback = led[led.index("static int __maybe_unused led_i2c_set("):
               led.index("static int __maybe_unused led_i2c_set_sgm37604a(")]
src = r"""
#include <assert.h>
#include <errno.h>
#include <stddef.h>
#define __maybe_unused
#define pr_debug(...)
#define pr_notice(...)
enum {MTK_COMMON_LCM_DRV, MTK_LEGACY_LCM_DRV};
struct mt_led_data;
static int mode;
static int mtk_drm_get_lcm_version(void) { return mode; }
extern int __attribute__((weak)) mtk_drm_gateic_set_backlight(unsigned int, char);
extern int __attribute__((weak)) _gate_ic_backlight_set(unsigned int);
""" + callback + r"""
int main(void) {
    mode=MTK_COMMON_LCM_DRV;
    assert(led_i2c_set(NULL,9,0,0)==(COMMON ? 11 : -ENODEV));
    mode=MTK_LEGACY_LCM_DRV;
    assert(led_i2c_set(NULL,9,0,0)==(LEGACY ? 9 : -ENODEV));
    return 0;
}
"""
with tempfile.TemporaryDirectory() as folder:
    exe = Path(folder)/"weak"
    for common in (0,1):
        for legacy in (0,1):
            source = src
            if common:
                source += "int mtk_drm_gateic_set_backlight(unsigned int x,char f){return x+f;}\n"
            if legacy:
                source += "int _gate_ic_backlight_set(unsigned int x){return x;}\n"
            subprocess.run(["cc","-O2","-Wall","-Werror",f"-DCOMMON={common}",f"-DLEGACY={legacy}",
                            "-x","c","-","-o",exe],input=source,text=True,check=True)
            subprocess.run([exe],check=True)
print("Checked all four combinations of weak backlight providers")
