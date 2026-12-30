#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0
"""Adapt the pinned FocalTech tree only in the disposable ACK checkout."""
from pathlib import Path
import re
import sys

root = Path(sys.argv[1])
def edit(name, pattern, replacement):
    p = root / name
    data, count = re.subn(pattern, lambda _: replacement, p.read_text(), flags=re.S)
    if count != 1:
        raise ValueError((name, pattern, count))
    p.write_text(data)

# Keep the existing controller firmware during bring-up.
edit("focaltech_config.h", r"#define FTS_AUTO_UPGRADE_EN[ \t]+1",
     "#define FTS_AUTO_UPGRADE_EN 0")
edit("focaltech_core.c", 'class_create\\(THIS_MODULE, "touch"\\)', 'class_create("touch")')
edit("focaltech_core.c", r'int focal_fw_name = 0;.*?module_init\(fts_ts_init\);.*?module_exit\(fts_ts_exit\);',
     "module_spi_driver(fts_ts_driver);")
# Match at probe time so the driver can defer while the display comes up.
edit("focaltech_core.c", r'static int fts_ts_probe\(struct spi_device \*spi\)\s*\{\s*int ret = 0;\s*struct fts_ts_data \*ts_data = NULL;',
     """int focal_fw_name;
extern bool xiaomi_touch_ready(void);

static int fts_ts_probe(struct spi_device *spi)
{
    struct fts_ts_data *ts_data = NULL;
    int ret = goodix_focal_panel_name();

    if (ret < 0)
        return -EPROBE_DEFER;
    if (ret != 1 && ret != 2)
        return -ENODEV;
    if (!xiaomi_touch_ready())
        return -EPROBE_DEFER;
    focal_fw_name = ret;""")
edit("focaltech_test/focaltech_test.c", r'strlcpy\(info->name, name, TEST_ITEM_NAME_MAX - 1\);',
     'strscpy(info->name, name, TEST_ITEM_NAME_MAX - 1);')

edit("focaltech_core.c", r'#include <linux/of_gpio.h>',
     "#include <linux/of_gpio.h>\n#include <linux/pinctrl/consumer.h>")
# Reset uses raw levels. IRQ flags are explicitly set at registration.
for line in ("irq", "reset"):
    edit("focaltech_core.c",
         rf'of_get_named_gpio_flags\(np, "focaltech,{line}-gpio",\s*0, &pdata->{line}_gpio_flags\);\s*if \(pdata->{line}_gpio < 0\)\s*FTS_ERROR\("Unable to get {line}_gpio"\);',
         f'of_get_named_gpio(np, "focaltech,{line}-gpio", 0);\n'
         f'    if (pdata->{line}_gpio < 0)\n        return pdata->{line}_gpio;')
edit("focaltech_core.c", r'FTS_ERROR\("device-tree parse fail"\);',
     'kfree(ts_data->pdata);\n            return ret;')
edit("focaltech_core.c", r'FTS_ERROR\("Touch Screen\(SPI BUS\) driver probe fail"\);',
     'spi_set_drvdata(spi, NULL);\n        fts_data = NULL;')
