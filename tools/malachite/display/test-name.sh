#!/bin/bash
# SPDX-License-Identifier: GPL-2.0
set -euo pipefail
cd "$(dirname "$0")"
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
# Run the actual mapping logic in userspace with sequential loads and stores.
{
    cat <<'C'
#include <assert.h>
#include <string.h>
#define READ_ONCE(x) (x)
#define WRITE_ONCE(x, v) ((x) = (v))
C
    sed -e '/^#include/d' -e '/^EXPORT_SYMBOL_GPL/d' -e '/^MODULE_/d' tp_get_lcd_name.c
    cat <<'C'
int main(void)
{
    char first[] = "panel_name=dsi_o16u_42_02_0a_dsc_vdo";
    assert(goodix_focal_panel_name() == -1);
    get_panel_name(first);
    memset(first, 0, sizeof(first));
    assert(goodix_focal_panel_name() == 0);
    get_panel_name("panel_name=dsi_o16u_36_02_0b_dsc_vdo");
    assert(goodix_focal_panel_name() == 1);
    get_panel_name("panel_name=dsi_o16u_44_0f_0c_dsc_vdo");
    assert(goodix_focal_panel_name() == 2);
    get_panel_name("panel_name=dsi_o16u_42_02_0d_dsc_vdo");
    assert(goodix_focal_panel_name() == -1);
    get_panel_name(NULL);
    assert(goodix_focal_panel_name() == -1);
    return 0;
}
C
} | cc -Wall -Werror -x c - -o "$tmp/test"
"$tmp/test"
