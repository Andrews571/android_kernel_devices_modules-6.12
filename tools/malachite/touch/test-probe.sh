#!/bin/bash
# SPDX-License-Identifier: GPL-2.0
# Exercise the actual pre-I/O gate and registration functions with fake buses.
set -euo pipefail
dir=$1/GT9916R
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
{
cat <<'C'
#include <assert.h>
#include <errno.h>
#include <stdbool.h>
#include <string.h>
#define EPROBE_DEFER 517
#define __init
#define __exit
#define ts_info(...) ((void)0)
static int id, ready, platform_error, spi_error, goodix_ts_driver;
static int goodix_focal_panel_name(void) { return id; }
static bool xiaomi_touch_ready(void) { return ready; }
static char events[16];
static int n;
static int platform_driver_register(int *p) { events[n++] = 'P'; return platform_error; }
static void platform_driver_unregister(int *p) { events[n++] = 'p'; }
static int goodix_spi_bus_init(void) { events[n++] = 'S'; return spi_error; }
static void goodix_spi_bus_exit(void) { events[n++] = 's'; }
static int before_spi_setup(void)
{
    int ret;
C
sed -n '/^static int goodix_spi_probe(/,/init spi_device/p' "$dir/goodix_brl_spi.c" |
    sed -n '/ret = goodix_focal_panel_name();/,/init spi_device/{ /init spi_device/!p; }'
echo '    return 0; }'
sed -n '/^static int __init goodix_ts_core_init(/,/^}/p; /^static void __exit goodix_ts_core_exit(/,/^}/p' "$dir/goodix_ts_core.c"
cat <<'C'
int main(void)
{
    id = -1;
    assert(goodix_ts_core_init() == 0);
    assert(!strcmp(events, "PS"));
    assert(before_spi_setup() == -EPROBE_DEFER);
    id = 0;
    assert(before_spi_setup() == -EPROBE_DEFER);
    ready = 1;
    assert(before_spi_setup() == 0);
    id = -1;
    assert(before_spi_setup() == -EPROBE_DEFER);
    for (id = 1; id <= 2; ++id)
        assert(before_spi_setup() == -ENODEV);
    goodix_ts_core_exit();
    assert(!strcmp(events, "PSsp"));
    platform_error = -ENOMEM;
    assert(goodix_ts_core_init() == -ENOMEM);
    assert(!strcmp(events, "PSspP"));
    platform_error = 0;
    spi_error = -EBUSY;
    assert(goodix_ts_core_init() == -EBUSY);
    assert(!strcmp(events, "PSspPPSp"));
    return 0;
}
C
} > "$tmp/check.c"
cc -Wall -Werror "$tmp/check.c" -o "$tmp/check"
"$tmp/check"
echo "GT9916R: deferred probe, non-Goodix panels, registration and unwind passed"
