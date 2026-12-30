#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Wire the pinned donor's threaded IRQ fault bits to a diagnostic-only chain."""
from pathlib import Path
import sys

root = Path(sys.argv[1])
def edit(name, old, new):
    path = root / name
    text = path.read_text()
    if text.count(old) != 1:
        raise ValueError((name, old))
    path.write_text(text.replace(old, new))

end = '#endif /*LINUX_POWER_CHARGER_CLASS_H*/'
edit('charger_class.h', end, """
void xm_cp_report_fault(struct charger_device *cp, unsigned long code);
int xm_cp_register_fault(struct notifier_block *nb);
int xm_cp_unregister_fault(struct notifier_block *nb);
""" + end)
with (root / 'charger_class.c').open('a') as out:
    out.write("""
/* Independent of the charger policy notifier. Threaded IRQ callers only. */
static BLOCKING_NOTIFIER_HEAD(xm_cp_faults);

void xm_cp_report_fault(struct charger_device *cp, unsigned long code)
{
	if (!IS_ERR_OR_NULL(cp))
		blocking_notifier_call_chain(&xm_cp_faults, code, cp);
}
EXPORT_SYMBOL_GPL(xm_cp_report_fault);

int xm_cp_register_fault(struct notifier_block *nb)
{
	return blocking_notifier_chain_register(&xm_cp_faults, nb);
}
EXPORT_SYMBOL_GPL(xm_cp_register_fault);

int xm_cp_unregister_fault(struct notifier_block *nb)
{
	return blocking_notifier_chain_unregister(&xm_cp_faults, nb);
}
EXPORT_SYMBOL_GPL(xm_cp_unregister_fault);
""")

for chip, dev in [('sc8541', 'sc'), ('bq25960', 'bq')]:
    name = chip + '_charger.c'
    read = f'ret = {chip}_read_block({dev}, cp_intr_flag[i].reg, &flag, 1);'
    edit(name, read, 'flag = 0;\n\t\t' + read + '\n\t\tif (ret < 0)\n\t\t\tcontinue;')
    match = 'if (flag & cp_intr_flag[i].bit[j].mask) {'
    lines = [match, '\t\t\t\tswitch (cp_intr_flag[i].bit[j].notify) {']
    for bit, event in [('VBUSOVP','VBUS_OVP'), ('IBUSOCP','IBUSOCP'),
                       ('VBATOVP','BAT_OVP'), ('IBATOCP','IBATOCP')]:
        lines.extend([f'\t\t\t\tcase {chip.upper()}_NOTIFY_{bit}:',
                      f'\t\t\t\t\txm_cp_report_fault({dev}->chg_dev, CHARGER_DEV_NOTIFY_{event});',
                      '\t\t\t\t\tbreak;'])
    lines += ['\t\t\t\tdefault:', '\t\t\t\t\tbreak;', '\t\t\t\t}']
    edit(name, match, '\n'.join(lines))
