// SPDX-License-Identifier: GPL-2.0-only
/* Malachite ACK 6.12 compile-only scheduler prototype. No OEM slot ownership.
 * Preserve the companion modules' private layouts. The UID table is bounded
 * and owns statistics, never struct user_struct or credentials.
 */
#include <linux/module.h>
#include <linux/workqueue.h>
#include <linux/bitmap.h>
#include <linux/slab.h>
#include <linux/proc_fs.h>
#include <linux/seq_file.h>
#include <linux/cred.h>
#include <linux/sched/user.h>
#include <linux/sched/signal.h>
#include <linux/xarray.h>
#include <linux/topology.h>
#include <linux/ktime.h>
#include <linux/unaligned.h>
#include <trace/hooks/sched.h>
#include <trace/events/sched.h>
#include "kernel/sched/sched.h"
#include "mi_schedule.h"

#define UID_LIMIT 100000
#define MAX_TRACKED 4096
#define STOCK_NR_CPUS 32
static int develop_mode = 1, traced_window = 3, runtime_window_size = 30;
static int runtime_traced_uid = 1000, compact_traced_uid = 1000;
static int curr_runtime_items, uid_max_value;
static int top_package_uid[4];
static int cpu_cluster_map[STOCK_NR_CPUS];
int pause_mode;
static bool runtime_enable;
static DECLARE_BITMAP(package_uid_32B, UID_LIMIT);
static DECLARE_BITMAP(package_uid_bit, UID_LIMIT);
static struct work_struct mi_user_monitor_wk;
static u64 package_runtime_times[6];
static u64 *package_runtime_info = package_runtime_times;
static u64 sys_update_time;
static DEFINE_XARRAY_FLAGS(mi_tasks, XA_FLAGS_LOCK_IRQ);
static DEFINE_XARRAY(mi_users);
static unsigned int tracked_users;
static mi_sched_load_update_fn __rcu load_hooks[3];
static DEFINE_MUTEX(hook_lock);
static DEFINE_RAW_SPINLOCK(uid_lock);

struct mal_task {
	struct mi_task_struct data;
	struct rcu_head rcu;
};
static_assert(sizeof(struct mi_task_struct) == MI_TASK_STATE_SIZE);
DEFINE_PER_CPU_SHARED_ALIGNED(struct mi_rq, mi_runqueues);
EXPORT_SYMBOL_GPL(mi_runqueues);

int get_cluster_type(unsigned int cpu)
{
	return cpu < STOCK_NR_CPUS ? cpu_cluster_map[cpu] : 0;
}
EXPORT_SYMBOL_GPL(get_cluster_type);

static void init_clusters(void)
{
	unsigned int cpu, other, count = 0;

	for_each_possible_cpu(cpu) {
		struct mi_rq *rq = per_cpu_ptr(&mi_runqueues, cpu);

		spin_lock_init(&MI_FIELD(rq, spinlock_t, 0x1c8));
		for_each_possible_cpu(other) {
			if (other >= cpu || cpu_topology[cpu].cluster_id == cpu_topology[other].cluster_id)
				break;
		}
		if (other < cpu)
			cpu_cluster_map[cpu] = cpu_cluster_map[other];
		else {
			cpu_cluster_map[cpu] = min(count, 2U);
			count++;
		}
	}
}

u32 is_32B_user(int uid)
{
	return (unsigned int)uid < UID_LIMIT && test_bit(uid, package_uid_32B);
}
EXPORT_SYMBOL_GPL(is_32B_user);

struct mi_user_struct *get_mi_user_struct(struct user_struct *u)
{
	return u ? xa_load(&mi_users, __kuid_val(u->uid)) : NULL;
}
EXPORT_SYMBOL_GPL(get_mi_user_struct);

bool mi_task_exiting(struct task_struct *p)
{
	return !p || READ_ONCE(p->exit_state) || READ_ONCE(p->__state) == TASK_DEAD;
}
EXPORT_SYMBOL_GPL(mi_task_exiting);

/* Consumer must hold a live task reference or an enclosing RCU read lock. */
struct mi_task_struct *get_mi_task_struct_unsafe(struct task_struct *p)
{
	struct mal_task *state = p ? xa_load(&mi_tasks, (unsigned long)p >> 3) : NULL;

	return state ? &state->data : NULL;
}
EXPORT_SYMBOL_GPL(get_mi_task_struct_unsafe);

struct mi_task_struct *get_mi_task_struct(struct task_struct *p)
{
	return mi_task_exiting(p) ? NULL : get_mi_task_struct_unsafe(p);
}
EXPORT_SYMBOL_GPL(get_mi_task_struct);

#include "mal-task-init.inc"

void mi_task_fork(void *unused, struct task_struct *p)
{
	struct mal_task *state;

	if (!smp_load_acquire(&runtime_enable) || !p || get_mi_task_struct_unsafe(p))
		return;
	state = kzalloc(sizeof(*state), GFP_ATOMIC | __GFP_NOWARN);
	if (!state)
		return;
	init_mi_task(&state->data, p);
	INIT_LIST_HEAD(&state->data.user_node);
	if (xa_insert(&mi_tasks, (unsigned long)p >> 3, state, GFP_ATOMIC))
		kfree(state);
}
EXPORT_SYMBOL(mi_task_fork);

static void on_dup(void *unused, struct task_struct *p, struct task_struct *parent)
{
	mi_task_fork(NULL, p);
}

void free_mi_task_struct(void *unused, struct task_struct *p)
{
	struct mal_task *state;
	struct mi_task_struct *t;
	struct mi_rq *rq;
	struct rb_root_cached *root;
	unsigned long flags;

	if (!p)
		return;
	state = xa_erase(&mi_tasks, (unsigned long)p >> 3);
	if (!state)
		return;
	t = &state->data;
	if (t->user && t->user_linked) {
		write_lock_irqsave(&t->user->lock, flags);
		list_del_init(&t->user_node);
		write_unlock_irqrestore(&t->user->lock, flags);
	}
	if ((unsigned int)task_cpu(p) >= nr_cpu_ids || !cpu_possible(task_cpu(p))) {
		kfree_rcu(state, rcu);
		return;
	}
	rq = per_cpu_ptr(&mi_runqueues, task_cpu(p));
	spin_lock_irqsave(&MI_FIELD(rq, spinlock_t, 0x1c8), flags);
	if (t->rb_magic_270 == 0xbadc && !RB_EMPTY_NODE(&t->rb_node_258)) {
		root = &MI_FIELD(rq, struct rb_root_cached, 0x160);
		rb_erase_cached(&t->rb_node_258, root);
		RB_CLEAR_NODE(&t->rb_node_258);
	}
	if (!list_empty(&t->node_2c0))
		list_del_init(&t->node_2c0);
	spin_unlock_irqrestore(&MI_FIELD(rq, spinlock_t, 0x1c8), flags);
	kfree_rcu(state, rcu);
}
EXPORT_SYMBOL(free_mi_task_struct);

void register_sched_load_update_hook(int mod, mi_sched_load_update_fn fn)
{
	if ((unsigned int)mod >= ARRAY_SIZE(load_hooks) || !fn)
		return;
	mutex_lock(&hook_lock);
	if (!rcu_access_pointer(load_hooks[mod]))
		rcu_assign_pointer(load_hooks[mod], fn);
	mutex_unlock(&hook_lock);
}
EXPORT_SYMBOL(register_sched_load_update_hook);

void unregister_sched_load_update_hook(int mod)
{
	if ((unsigned int)mod >= ARRAY_SIZE(load_hooks))
		return;
	mutex_lock(&hook_lock);
	RCU_INIT_POINTER(load_hooks[mod], NULL);
	synchronize_rcu();
	mutex_unlock(&hook_lock);
}
EXPORT_SYMBOL(unregister_sched_load_update_hook);

bool pkg_enable(void)
{
	return READ_ONCE(runtime_enable) && !READ_ONCE(pause_mode);
}
EXPORT_SYMBOL_GPL(pkg_enable);

static void remember_uid(u32 uid)
{
	unsigned long flags;

	if (!test_and_set_bit(uid, package_uid_bit)) {
		raw_spin_lock_irqsave(&uid_lock, flags);
		if (uid > uid_max_value)
			WRITE_ONCE(uid_max_value, uid);
		raw_spin_unlock_irqrestore(&uid_lock, flags);
	}
}

void update_pkg_load(struct task_struct *p, int cpu, int event, u64 wallclock, u64 delta)
{
	struct mi_task_struct *t;
	struct mi_user_struct *mu;
	mi_sched_load_update_fn fn;
	unsigned long flags;
	u64 *a, *b;
	u32 uid, slot;
	int i;

	if (!smp_load_acquire(&runtime_enable) || !p || !delta ||
	    (unsigned int)cpu >= nr_cpu_ids || (p->flags & PF_IDLE) || READ_ONCE(pause_mode))
		return;
	rcu_read_lock();
	t = get_mi_task_struct(p);
	if (!t)
		goto out;
	uid = __kuid_val(task_uid(p));
	if (uid >= UID_LIMIT)
		goto out;
	if (test_tsk_thread_flag(p, TIF_32BIT))
		set_bit(uid, package_uid_32B);
	mu = xa_load(&mi_users, uid);
	if (!mu) {
		remember_uid(uid);
		goto callbacks;
	}
	slot = READ_ONCE(curr_runtime_items) & 3;
	switch (get_cluster_type(cpu)) {
	case 0: a = t->little_runtime; b = mu->little_runtime; break;
	case 1: a = t->big_runtime; b = mu->big_runtime; break;
	default: a = t->sup_runtime; b = mu->sup_runtime; break;
	}
	write_lock_irqsave(&mu->lock, flags);
	a[4] += delta;
	b[4] += delta;
	a[slot] = a[4];
	b[slot] = b[4];
	write_unlock_irqrestore(&mu->lock, flags);
callbacks:
	for (i = 0; i < ARRAY_SIZE(load_hooks); i++) {
		fn = rcu_dereference(load_hooks[i]);
		if (fn)
			fn(p, cpu, event, wallclock, delta);
	}
out:
	rcu_read_unlock();
}
EXPORT_SYMBOL_GPL(update_pkg_load);

static void on_runtime(void *unused, struct task_struct *p, u64 delta)
{
	if (smp_load_acquire(&runtime_enable) && p && delta)
		update_pkg_load(p, task_cpu(p), 0, ktime_get_ns(), delta);
}

/* One worker owns allocations. Entries are stable for the non-unloadable
 * module's lifetime. Reaching the cap skips new UIDs without pinning users. */
static void mi_user_roll_wk(struct work_struct *w)
{
	unsigned int uid;
	int slot = READ_ONCE(curr_runtime_items) & 3;
	unsigned long flags;

	for_each_set_bit(uid, package_uid_bit, UID_LIMIT) {
		struct mi_user_struct *mu = xa_load(&mi_users, uid);

		if (!mu) {
			if (tracked_users >= MAX_TRACKED) {
				clear_bit(uid, package_uid_bit);
				continue;
			}
			mu = kzalloc(sizeof(*mu), GFP_KERNEL);
			if (!mu)
				continue;
			mu->magic = MI_STATE_MAGIC;
			rwlock_init(&mu->lock);
			INIT_LIST_HEAD(&mu->tasks);
			mu->initialized = 1;
			if (xa_insert(&mi_users, uid, mu, GFP_KERNEL)) {
				kfree(mu);
				continue;
			}
			tracked_users++;
		}
		write_lock_irqsave(&mu->lock, flags);
		mu->sup_runtime[slot] = mu->sup_runtime[4];
		mu->big_runtime[slot] = mu->big_runtime[4];
		mu->little_runtime[slot] = mu->little_runtime[4];
		write_unlock_irqrestore(&mu->lock, flags);
	}
	package_runtime_times[slot] = READ_ONCE(sys_update_time);
	WRITE_ONCE(curr_runtime_items, (slot + 1) & 3);
	WRITE_ONCE(sys_update_time, get_jiffies_64());
	package_runtime_times[4] = jiffies;
}

void mi_sched_tick(void *unused, struct rq *rq)
{
	struct task_struct *p;
	struct mi_task_struct *t;
	struct mi_user_struct *mu;
	unsigned long flags;
	u32 uid;

	if (!smp_load_acquire(&runtime_enable) || READ_ONCE(pause_mode))
		return;
	p = rq->curr;
	if (!p || p->flags & PF_IDLE)
		return;
	/* Cover pre-existing tasks without a racy all-task walk. */
	t = get_mi_task_struct(p);
	if (!t) {
		mi_task_fork(NULL, p);
		t = get_mi_task_struct(p);
	}
	uid = __kuid_val(task_uid(p));
	if (!t || uid >= UID_LIMIT)
		return;
	mu = xa_load(&mi_users, uid);
	if (!mu)
		remember_uid(uid);
	if (t->user != mu) {
		if (t->user) {
			write_lock_irqsave(&t->user->lock, flags);
			list_del_init(&t->user_node);
			t->user_linked = 0;
			write_unlock_irqrestore(&t->user->lock, flags);
		}
		t->user = mu;
		if (mu) {
			write_lock_irqsave(&mu->lock, flags);
			list_add(&t->user_node, &mu->tasks);
			t->user_linked = 1;
			write_unlock_irqrestore(&mu->lock, flags);
		}
	}
	t->uid = uid;
	if (get_jiffies_64() - READ_ONCE(sys_update_time) >= (u64)runtime_window_size * HZ)
		schedule_work(&mi_user_monitor_wk);
}
EXPORT_SYMBOL(mi_sched_tick);

#include "mal-proc.inc"

static int __init mi_sched_init(void)
{
	int ret;

	if (nr_cpu_ids > STOCK_NR_CPUS)
		return -EOPNOTSUPP;
	init_clusters();
	INIT_WORK(&mi_user_monitor_wk, mi_user_roll_wk);
	sys_update_time = get_jiffies_64();
	package_runtime_times[4] = package_runtime_times[5] = jiffies;
	ret = register_trace_android_vh_free_task(free_mi_task_struct, NULL);
	if (ret)
		return ret;
	ret = register_trace_android_vh_dup_task_struct(on_dup, NULL);
	if (ret)
		goto undo_free;
	ret = register_trace_sched_stat_runtime(on_runtime, NULL);
	if (ret)
		goto undo_dup;
	ret = register_trace_android_vh_scheduler_tick(mi_sched_tick, NULL);
	if (ret)
		goto undo_runtime;
	ret = create_runtime_proc();
	if (ret)
		goto undo_tick;
	smp_store_release(&runtime_enable, true);
	schedule_work(&mi_user_monitor_wk);
	return 0;
undo_tick:
	unregister_trace_android_vh_scheduler_tick(mi_sched_tick, NULL);
undo_runtime:
	unregister_trace_sched_stat_runtime(on_runtime, NULL);
undo_dup:
	unregister_trace_android_vh_dup_task_struct(on_dup, NULL);
undo_free:
	unregister_trace_android_vh_free_task(free_mi_task_struct, NULL);
	tracepoint_synchronize_unregister();
	return ret;
}
module_init(mi_sched_init);
MODULE_LICENSE("GPL");
MODULE_DESCRIPTION("Malachite experimental runtime accounting");
