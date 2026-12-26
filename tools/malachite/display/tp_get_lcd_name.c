// SPDX-License-Identifier: GPL-2.0
// MT6878 O16U panel identity for the touchscreen drivers.
#include <linux/compiler.h>
#include <linux/module.h>
#include <linux/string.h>
#include "tp_get_lcd_name.h"

static int panel_id = -1;

/* Keep only the ID. A panel module can release its string on unload. */
void get_panel_name(const char *name)
{
	int id = -1;

	if (name) {
		if (strstr(name, "panel_name=dsi_o16u_42_02_0a_dsc_vdo"))
			id = 0;
		else if (strstr(name, "panel_name=dsi_o16u_36_02_0b_dsc_vdo"))
			id = 1;
		else if (strstr(name, "panel_name=dsi_o16u_44_0f_0c_dsc_vdo"))
			id = 2;
	}
	WRITE_ONCE(panel_id, id);
}
EXPORT_SYMBOL_GPL(get_panel_name);

int goodix_focal_panel_name(void)
{
	return READ_ONCE(panel_id);
}
EXPORT_SYMBOL_GPL(goodix_focal_panel_name);

MODULE_DESCRIPTION("MT6878 O16U touchscreen panel identity");
MODULE_LICENSE("GPL v2");
