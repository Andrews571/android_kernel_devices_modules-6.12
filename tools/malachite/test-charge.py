#!/usr/bin/env python3
"""Run the actual charge callback logic with deterministic synthetic events."""
import subprocess,tempfile
from pathlib import Path
here=Path(__file__).resolve().parent
src=(here/'xm_chg_dfs.c').read_text()
logic=src[src.index('struct xm_dfs {'):src.index('static int xm_probe(')]
header=r"""
#include <assert.h>
#include <stdbool.h>
#include <limits.h>
#include <string.h>
#include <stddef.h>
#define max(a,b) ((a)>(b)?(a):(b))
#define min(a,b) ((a)<(b)?(a):(b))
#define container_of(v,t,f) ((t *)((char *)(v)-offsetof(t,f)))
struct charger_device {int id;};
struct power_supply {};
struct work_struct {int count;};
struct ratelimit_state {int allowed;};
struct notifier_block {};
struct chgdev_notify { bool vbusov_stat; };
union power_supply_propval {int intval;};
struct misight_mievent { unsigned id; int count; };
static struct misight_mievent last;
static int reports, frees, fault, values[3], failed_property=-1;
enum {CHARGER_DEV_NOTIFY_VBUS_OVP, CHARGER_DEV_NOTIFY_BAT_OVP,
 CHARGER_DEV_NOTIFY_IBATOCP=7, CHARGER_DEV_NOTIFY_IBUSOCP};
enum {POWER_SUPPLY_PROP_HEALTH, POWER_SUPPLY_PROP_TEMP, POWER_SUPPLY_PROP_STATUS};
enum {NOTIFY_DONE,NOTIFY_OK,PSY_EVENT_PROP_CHANGED,POWER_SUPPLY_HEALTH_OVERHEAT,
 POWER_SUPPLY_HEALTH_COLD,POWER_SUPPLY_STATUS_CHARGING};
static int __ratelimit(struct ratelimit_state *r){return r->allowed;}
static struct misight_mievent *cdev_tevent_alloc(unsigned id){
 last=(struct misight_mievent){id,0}; return fault==1?NULL:&last;
}
static int cdev_tevent_add_int(struct misight_mievent *e,const char *k,int v){
 assert(k);e->count++;return fault==3;
}
static int cdev_tevent_add_str(struct misight_mievent *e,const char *k,const char *v){
 assert(k && v);e->count++;return fault==2;
}
static void cdev_tevent_write(struct misight_mievent *e){assert(e==&last);reports++;}
static void cdev_tevent_destroy(struct misight_mievent *e){assert(e==&last);frees++;}
static int power_supply_get_property(struct power_supply *p,int k,union power_supply_propval *v){
 v->intval=values[k];return failed_property==k;
}
static void schedule_work(struct work_struct *w){w->count++;}
"""
tests=r"""
int main(void){
 struct xm_dfs d={.low=INT_MAX,.high=INT_MIN,.limit.allowed=1};
 struct charger_device data, other; d.cp=&data;
 int codes[]={0,8,1,7};
 assert(xm_cp_event(&d.cp_nb,99,&data)==NOTIFY_DONE);
 assert(xm_cp_event(&d.cp_nb,0,NULL)==NOTIFY_DONE);
 assert(xm_cp_event(&d.cp_nb,0,&other)==NOTIFY_DONE && reports==0);
 for(int i=0;i<4;i++){
  assert(xm_cp_event(&d.cp_nb,codes[i],&data)==NOTIFY_OK);
  assert(last.id==909002004u+i && last.count==1 && reports==i+1);
 }
 values[1]=297;xm_sample(&d.sample);
 values[0]=POWER_SUPPLY_HEALTH_OVERHEAT;values[1]=601;
 for(failed_property=0;failed_property<3;failed_property++)xm_sample(&d.sample);
 assert(reports==4);failed_property=-1;
 xm_sample(&d.sample);xm_sample(&d.sample);
 assert(reports==5 && last.id==909009001 && last.count==4 && d.high==601);
 values[0]=POWER_SUPPLY_HEALTH_COLD;values[1]=-102;
 xm_sample(&d.sample);
 assert(reports==6 && frees==6 && last.id==909009002 && d.low==-102);
 d.limit.allowed=0;xm_cp_event(&d.cp_nb,1,&data);assert(reports==6);
 d.limit.allowed=1;
 for(fault=1;fault<=3;fault++)xm_report(&d,909009001,"TbatHot",true,600,true);
 assert(reports==6 && frees==8);
 xm_psy_event(&d.psy_nb,PSY_EVENT_PROP_CHANGED,&data);
 xm_psy_event(&d.psy_nb,0,d.battery);
 assert(!d.sample.count);
 xm_psy_event(&d.psy_nb,PSY_EVENT_PROP_CHANGED,d.battery);
 assert(d.sample.count==1);
 return 0;
}
"""
with tempfile.TemporaryDirectory() as td:
    binary=Path(td)/'check'
    subprocess.run(['cc','-Wall','-Werror','-std=gnu11','-x','c','-o',binary,'-'],input=header+logic+tests,text=True,check=True)
    subprocess.run([binary],check=True)
print('Six event mappings, duplicate suppression, rate limit and error paths passed.')
