#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0
"""Run the vendor FF-A version selectors with synthetic firmware responses."""
import pathlib
import re
import subprocess
import tempfile

root = pathlib.Path("drivers/misc/mediatek/trusted_mem/ffa_v11")
header = (root / "arm_ffa.h").read_text().replace("\\\n", " ")
driver = (root / "driver.c").read_text()
names = "FFA_MAJOR_VERSION_MASK FFA_MINOR_VERSION_MASK FFA_MAJOR_VERSION FFA_MINOR_VERSION FFA_PACK_VERSION_INFO FFA_VERSION_1_0 FFA_VERSION_1_1 FFA_RET_NOT_SUPPORTED FFA_MIN_VERSION FFA_DRIVER_VERSION"
defines = []
for name in names.split():
    match, = re.findall(r"^#define\s+" + name + r"\b.*$", header + "\n" + driver, re.M)
    defines.append(match)
start = driver.index("static u32 ffa_compatible_version_find(")
end = driver.index("\n}", driver.index("static int ffa_version_check(", start)) + 2
src = r"""
#include <stdint.h>
#include <errno.h>
#include <assert.h>
typedef uint32_t u32;
typedef uint16_t u16;
typedef struct { unsigned long a0, a1; } ffa_value_t;
#define GENMASK(hi,lo) ((~0U >> (31-(hi))) & (~0U << (lo)))
#define FIELD_GET(m,v) (((v)&(m)) >> __builtin_ctz(m))
#define FIELD_PREP(m,v) (((v) << __builtin_ctz(m)) & (m))
#define pr_info(...) ((void)0)
#define pr_err(...) ((void)0)
#define FFA_VERSION 0x84000063U
static unsigned long reply;
static void invoke_ffa_fn(ffa_value_t req, ffa_value_t *res) {
    assert(req.a0 == FFA_VERSION && req.a1 == 0x10001);
    res->a0 = reply;
}
""" + "\n".join(defines) + "\n" + driver[start:end] + r"""
int main(void) {
    u32 version = 0;
    reply = (unsigned long)-1;
    assert(ffa_version_check(&version) == -EOPNOTSUPP && version == 0);
    reply = 0x00009;
    assert(ffa_version_check(&version) == -EINVAL && version == 0);
    reply = 0x10000;
    assert(!ffa_version_check(&version) && version == 0x10000);
    reply = 0x10001;
    assert(!ffa_version_check(&version) && version == 0x10001);
    reply = 0x10002;
    assert(!ffa_version_check(&version) && version == 0x10001);
    return 0;
}
"""
with tempfile.TemporaryDirectory() as out:
    exe = pathlib.Path(out) / "ffa-test"
    subprocess.run(["cc", "-std=c11", "-Wall", "-Werror", "-x", "c", "-", "-o", exe],
                   input=src, text=True, check=True)
    subprocess.run([exe], check=True)
print("FF-A version selection passed 5 simulated replies, including 1.0 and 1.1")
