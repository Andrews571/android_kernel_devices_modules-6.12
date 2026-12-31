# SPDX-License-Identifier: GPL-2.0-only
"""Verify the alternative module against ACK, Xiaomi providers and the MDP build."""
import json
from pathlib import Path
import runpy
import shutil
import sys

kernel, work, external, dest = map(Path, sys.argv[1:])
inspect = runpy.run_path(str(Path(__file__).with_name("check-packaging.py")))["inspect"]
release = (kernel/"include/config/kernel.release").read_text().strip()
module = work/"mtk_dpc.ko"
info, imports = inspect(module, release)
providers = {}
for table in (kernel/"Module.symvers", external, work/"mdp.symvers"):
    for row in table.read_text().splitlines():
        crc, name, owner, *_ = row.split()
        if name in imports:
            if name in providers or imports[name] != int(crc, 16):
                raise ValueError(name)
            providers[name] = Path(owner).name.replace("-", "_")
deps = set(info["depends"].replace("-", "_").split(","))
callbacks = {"mtk_vidle_register", "mml_dpc_register", "mdp_dpc_register"}
if providers.get("mtk_mmdvfs_enable_vcp") != "mtk_mmdvfs_v3":
    raise ValueError("missing MT6878 VCP power provider")
if (info["name"] != "mtk_dpc" or not callbacks <= imports.keys()
        or imports.keys() != providers.keys() or deps != set(providers.values()) - {"vmlinux"}):
    raise ValueError((deps, imports.keys() - providers.keys(), callbacks - imports.keys()))
dest.mkdir()
shutil.copyfile(module, dest/module.name)
(dest/"verified.json").write_text(json.dumps(dict(flashable=False, imports=providers,
    dependencies=sorted(deps), release=release), indent=2)+"\n")
print("DPC_V1_ABI", len(imports), sorted(deps))
