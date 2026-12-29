# SPDX-License-Identifier: GPL-2.0
"""Adjust the pinned out-of-tree builds for absolute Kbuild paths."""
from pathlib import Path
import sys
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
