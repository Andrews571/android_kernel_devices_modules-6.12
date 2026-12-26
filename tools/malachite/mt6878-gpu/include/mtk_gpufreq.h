/* SPDX-License-Identifier: GPL-2.0 */
#ifndef MT6878_GPUFREQ_SELECTOR_H
#define MT6878_GPUFREQ_SELECTOR_H

/* Use the board ABI for both sides of GPU HAL and PBM callbacks. */
#include <linux/build_bug.h>
#include "gpufreq_v2.h"

static_assert(TARGET_DEFAULT == 0 && TARGET_GPU == 1);
static_assert(GPUPPM_CEILING == 0 && GPUPPM_FLOOR == 1);
static_assert(LIMIT_PBM == 10 && GPUPPM_KEEP_IDX == -3);
static_assert(LIMIT_FPSGO == 12 && LIMIT_NUM == 13);

#endif
