#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Strict version checks only. Do not ship reconstructed scheduler modules."""
import os, runpy, sys
from pathlib import Path
here=Path(__file__).resolve().parent
read=runpy.run_path(str(here/'stage-ramdisk.py'))['evidence']
verify=runpy.run_path(str(here/'drm/audit.py'))['verify']
base=Path(os.environ['MALACHITE_EXPORTS'])/'xiaomi'
fresh=read(Path(sys.argv[2]))
ack=(Path(sys.argv[1])/'Module.symvers').read_text()
assert set(fresh)=={'mi_schedule','metis','migt','mtk_core_ctl','scheduler','cpufreq_sugov_ext'}
for profile in ('standard','ISE'):
    mods=read(base)
    if profile=='standard':
        for name in ('ise_lpm','mtk_ise_mailbox'):
            del mods[name]
        mods.update(read(base/'standard'))
    for name in ('mtk_core_ctl','scheduler','cpufreq_sugov_ext'):
        if not mods[name]['exports'].items() <= fresh[name]['exports'].items():
            raise ValueError(('existing export changed',name))
    mods.update(fresh)
    graph=verify(mods,ack)
    assert graph['migt']==set(fresh)-{'migt'}
    assert graph['metis']=={'mi_schedule'}
    print('MIGT_STRICT',profile,len(graph),len(fresh['migt']['imports']),sorted(graph['migt']))
