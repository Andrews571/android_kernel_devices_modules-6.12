#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Exercise the patched CPU limit selector with a simulated frequency table."""
from pathlib import Path
import subprocess
import sys
import tempfile

source = Path(sys.argv[1]).read_text()
start = source.index("static int cpu_limits_set_level(")
end = source.index("static void destroy_thermal_cpu(", start)
code = r"""#include <limits.h>
#include <errno.h>
#include <assert.h>
#include <stdio.h>
#define nr_cpu_ids 8
#define min(a,b) ((a)<(b)?(a):(b))
#define max(a,b) ((a)>(b)?(a):(b))
#define mutex_lock(x) assert(!locked++)
#define mutex_unlock(x) assert(!--locked)
#define cpumask_test_cpu(c,mask) ((1u<<(c)) & (mask))
#define cpufreq_for_each_valid_entry(i,t) for ((i)=(t); (i)->frequency; (i)++) if ((i)->frequency!=UINT_MAX)
#define list_for_each_entry(e,list,node) for ((e)=entries;(e)<entries+2;(e)++)
struct cpufreq_frequency_table {unsigned frequency;};
struct cpufreq_policy {unsigned related_cpus; struct cpufreq_frequency_table *freq_table;};
struct cpu_limit {struct cpufreq_policy *policy; unsigned req;};
static struct cpu_limit entries[2];
static int locked, status;
static int freq_qos_update_request(unsigned *req, unsigned next) {
 assert(locked==1);
 if(status>=0)*req=next;
 return status;
}
""" + source[start:end] + r"""int main(void){
 struct cpufreq_frequency_table little[]={{1200},{600},{UINT_MAX},{900},{900},{0}},big[]={{2500},{1400},{2000},{0}},empty[]={{0}};
 struct cpufreq_policy policies[]={{15,little},{112,big}};
 entries[0].policy=policies; entries[1].policy=policies+1;
 for(unsigned cpu=0;cpu<7;cpu++){
  unsigned vals[][3]={{600,900,1200},{1400,2000,2500}};
  unsigned idx=cpu>=4, other=entries[1-idx].req;
  for(unsigned limit=0;limit<=3000;limit++){
   unsigned expected=vals[idx][0];
   for(int i=1;i<3;i++) if(limit>=vals[idx][i])expected=vals[idx][i];
   status=limit%2;
   assert(cpu_limits_set_level(cpu,limit)==0 && !locked);
   assert(entries[idx].req==expected && entries[1-idx].req==other);
  }
 }
 status=-EIO;
 assert(cpu_limits_set_level(5,1800)==-EIO && !locked);
 assert(cpu_limits_set_level(7,1800)==-ENODEV && !locked);
 assert(cpu_limits_set_level(8,1800)==-EINVAL && !locked);
 policies[0].freq_table=empty;
 assert(cpu_limits_set_level(2,1800)==-ENODEV && !locked);
 puts("21007 policy updates + 4 rejection paths passed");
}
"""
with tempfile.TemporaryDirectory() as directory:
    test = Path(directory) / "test"
    subprocess.run(["cc", "-x", "c", "-Wall", "-Werror", "-fsanitize=undefined",
                    "-fno-sanitize-recover=undefined", "-o", test, "-"],
                   input=code, text=True, check=True)
    subprocess.run([test], check=True)
