# SPDX-License-Identifier: GPL-2.0
"""Adjust the pinned out-of-tree builds for absolute Kbuild paths."""
from pathlib import Path
import sys
import re
root = Path(sys.argv[1])
for path in root.rglob("Kbuild*"):
    if not path.is_file() or path.is_symlink():
        continue
    src = path.read_bytes()
    src = src.replace(b'$(srctree)/$(src)', b'$(src)')
    src = src.replace(b'$(srctree)/$(shell echo ${src})', b'$(src)')
    if path == root / 'wlan/adaptor/Kbuild':
        src = b'MODULE_NAME := wmt_chrdev_wifi_connac2\n' + src
    if path == root / 'wlan/core/gen4m/Kbuild':
        src = b'SEGMENT := SP\nMODULE_NAME := wlan_drv_gen4m_6878\n' + src
    path.write_bytes(src)

def remove_callback(m):
    return 'void ' + re.sub(r'\breturn\s+0\s*;', 'return;', m[1])

for path in root.rglob('*'):
    if path.is_symlink() or path.suffix not in ('.c', '.h') or not path.is_file():
        continue
    old = path.read_bytes().decode('latin1')
    src = re.sub(r'class_create\(\s*THIS_MODULE,\s*', 'class_create(', old)
    src = src.replace('asm/unaligned.h', 'linux/unaligned.h')
    src = re.sub(r'\bint\s+((?:mtk_conninfra_remove|mtk_connv3_remove|gps_dl_remove|mt_fm_remove)\s*\([^)]*\)\s*(?:;|\{.*?^\}))',
                 remove_callback, src, flags=re.M | re.S)
    if path.name in ('connv3_hw_plat_data.c', 'connv3_pmic_mng.c', 'gps_dl_linux_clock_mng.c'):
        src = '#include <linux/of.h>\n' + src
    if path.name in ('btmtk_beif.c', 'connsyslog.c', 'connsys_coredump.c'):
        src = '#include <linux/vmalloc.h>\n' + src
    if 'MTK_SIP_KERNEL_' in src:
        src = '#include <linux/arm-smccc.h>\n#include "malachite_sip.h"\n' + src
    if src != old:
        path.write_bytes(src.encode('latin1'))
