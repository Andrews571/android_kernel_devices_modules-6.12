// SPDX-License-Identifier: GPL-2.0-only
/*
 * Based on the GPL-2.0-only perf_helper reimplementation from
 * https://github.com/Content-Creation-Club/android_kernel_device_modules_xiaomi_dash
 * 403b9da3dbb03e216b1cc8f4f4127e634e15bf04, drivers/misc/xiaomi/perf_helper/perf_helper.c
 */

/* Malachite 6.12: scope reclaim to the requester, serialize commands and
 * expose only the controls present in the Poco X7 module.
 */
#include <linux/capability.h>
#include <linux/wait.h>
#include <linux/atomic.h>
#include <linux/cgroup.h>
#include <linux/cpumask.h>
#include <linux/err.h>
#include <linux/kthread.h>
#include <linux/list.h>
#include <linux/memcontrol.h>
#include <linux/module.h>
#include <linux/mutex.h>
#include <linux/pm_wakeup.h>
#include <linux/proc_fs.h>
#include <linux/rcupdate.h>
#include <linux/rtc.h>
#include <linux/sched/signal.h>
#include <linux/seq_file.h>
#include <linux/slab.h>
#include <linux/spinlock.h>
#include <linux/swap.h>
#include <linux/timekeeping.h>
#include <linux/uaccess.h>

#include <trace/hooks/vmscan.h>

#define PERF_RECORD_COUNT	2048
#define PERF_RECORD_LEN		128
#define PERF_EXCEPTION_COUNT	128
#define PERF_EXCEPTION_LEN	1024
#define PERF_TRIGGER_COUNT	11
#define PERF_TRIGGER_LEN	64
#define PERF_RECLAIM_TYPE_BASE	10000000U
#define PERF_RECLAIM_RETRIES	10
#define PERF_RECLAIM_WAKE_MS	30000

struct perf_log_record {
	char text[PERF_RECORD_LEN];
	struct timespec64 timestamp;
};

struct perf_exception_record {
	char text[PERF_EXCEPTION_LEN];
	struct timespec64 timestamp;
	int repeats;
};

struct perf_trigger_event {
	struct list_head node;
	char text[PERF_TRIGGER_LEN];
};

static DEFINE_MUTEX(reclaim_lock);
static DEFINE_MUTEX(affinity_lock);
static DEFINE_MUTEX(memcg_lock);
static struct mem_cgroup *active_group;
static bool stop_group;
static struct task_struct *scan_owner;
static DECLARE_WAIT_QUEUE_HEAD(requests);
static struct perf_log_record perflock_records[PERF_RECORD_COUNT];
static DEFINE_MUTEX(perflock_lock);
static unsigned int perflock_count;
static unsigned int perflock_next;

static struct perf_log_record mimd_records[PERF_RECORD_COUNT];
static DEFINE_MUTEX(mimd_log_lock);
static unsigned int mimd_count;
static unsigned int mimd_next;

static struct perf_exception_record exceptions[PERF_EXCEPTION_COUNT];
static DEFINE_MUTEX(exception_lock);
static unsigned int exception_count;
static unsigned int exception_next;

static LIST_HEAD(trigger_events);
static DEFINE_MUTEX(trigger_lock);
static unsigned int trigger_count;

static struct task_struct *reclaim_task;
static struct wakeup_source *reclaim_ws;
static atomic_t reclaim_pending = ATOMIC_INIT(0);
static u32 reclaim_target;
static int reclaim_scan_type;
static DEFINE_MUTEX(reclaim_status_lock);
static char reclaim_status[PERF_TRIGGER_LEN];

static char kdamond_cpu_set[PERF_TRIGGER_LEN];
static int kdamond_pid = -1;
static s64 mimd_notifier_data;
static struct kobject *mimd_kobj;

static struct proc_dir_entry *perflock_records_entry;
static struct proc_dir_entry *mimd_log_entry;
static struct proc_dir_entry *global_reclaim_entry;
static struct proc_dir_entry *kswapd_pid_entry;
static struct proc_dir_entry *kdamond_cpuset_entry;
static struct proc_dir_entry *kcompactd_pid_entry;
static struct proc_dir_entry *exception_entry;
static bool vmscan_hook_registered;
static bool memcg_files_registered;

static int perf_copy_user_string(char *dst, size_t dst_size,
				 const char __user *src, size_t count)
{
	/* Safety fix vs stock: reserve and write a terminating NUL. */
	if (count >= dst_size)
		return -EINVAL;
	if (copy_from_user(dst, src, count))
		return -EFAULT;
	dst[count] = '\0';
	return 0;
}

static void perf_print_timestamped(struct seq_file *m,
				   const struct perf_log_record *record)
{
	struct rtc_time tm;

	rtc_time64_to_tm(record->timestamp.tv_sec, &tm);
	seq_printf(m, "%d-%02d-%02d %02d:%02d:%02d UTC { %s }\n",
		   tm.tm_year + 1900, tm.tm_mon + 1, tm.tm_mday,
		   tm.tm_hour, tm.tm_min, tm.tm_sec, record->text);
}

static int perf_log_show(struct seq_file *m, struct perf_log_record *records,
			 unsigned int count, unsigned int next)
{
	unsigned int i;
	unsigned int index = count == PERF_RECORD_COUNT ? next : 0;

	for (i = 0; i < count; i++) {
		perf_print_timestamped(m, &records[index]);
		index = (index + 1) % PERF_RECORD_COUNT;
	}

	return 0;
}

static ssize_t perf_log_write(struct perf_log_record *records,
			      struct mutex *lock, unsigned int *count,
			      unsigned int *next, const char __user *buffer,
			      size_t size)
{
	char text[PERF_RECORD_LEN + 1] = { 0 };
	struct perf_log_record *record;
	int ret;

	ret = perf_copy_user_string(text, sizeof(text), buffer, size);
	if (ret)
		return ret;

	/* Stock treats logging as best-effort and silently drops on contention. */
	if (!mutex_trylock(lock))
		return size;

	record = &records[*next];
	ktime_get_real_ts64(&record->timestamp);
	snprintf(record->text, sizeof(record->text), "%s", text);
	*next = (*next + 1) % PERF_RECORD_COUNT;
	if (*count < PERF_RECORD_COUNT)
		(*count)++;

	mutex_unlock(lock);
	return size;
}

static pid_t perf_find_kernel_task(const char *name, size_t len)
{
	struct task_struct *task;
	pid_t found = 0;

	read_lock(&tasklist_lock);
	for_each_process(task) {
		if (!task->mm && !strncmp(task->comm, name, len)) {
			found = task_pid_nr(task);
			break;
		}
	}
	read_unlock(&tasklist_lock);

	return found;
}

static int perflock_records_show(struct seq_file *m, void *unused)
{
	int ret;

	mutex_lock(&perflock_lock);
	ret = perf_log_show(m, perflock_records, perflock_count, perflock_next);
	mutex_unlock(&perflock_lock);
	return ret;
}

static int perflock_records_open(struct inode *inode, struct file *file)
{
	return single_open(file, perflock_records_show, NULL);
}

static ssize_t perflock_records_write(struct file *file,
				      const char __user *buffer, size_t size,
				      loff_t *offset)
{
	return perf_log_write(perflock_records, &perflock_lock,
			      &perflock_count, &perflock_next, buffer, size);
}

static const struct proc_ops perflock_records_ops = {
	.proc_open = perflock_records_open,
	.proc_read = seq_read,
	.proc_write = perflock_records_write,
	.proc_lseek = seq_lseek,
	.proc_release = single_release,
};

static int mimd_log_show(struct seq_file *m, void *unused)
{
	int ret;

	mutex_lock(&mimd_log_lock);
	/* Safety fix vs stock: use the MIMD ring's own wrap index. */
	ret = perf_log_show(m, mimd_records, mimd_count, mimd_next);
	mutex_unlock(&mimd_log_lock);
	return ret;
}

static int mimd_log_open(struct inode *inode, struct file *file)
{
	return single_open(file, mimd_log_show, NULL);
}

static ssize_t mimd_log_write(struct file *file, const char __user *buffer,
			      size_t size, loff_t *offset)
{
	return perf_log_write(mimd_records, &mimd_log_lock,
			      &mimd_count, &mimd_next, buffer, size);
}

static const struct proc_ops mimd_log_ops = {
	.proc_open = mimd_log_open,
	.proc_read = seq_read,
	.proc_write = mimd_log_write,
	.proc_lseek = seq_lseek,
	.proc_release = single_release,
};

/* SCAN_ANON and SCAN_FILE are 2 and 3 in the pinned ACK mm/vmscan.c.
 * The trace header only forward-declares enum scan_balance.
 */
static void perf_tune_scan_type(void *unused, enum scan_balance *balance)
{
	if (READ_ONCE(scan_owner) == current && READ_ONCE(reclaim_scan_type))
		WRITE_ONCE(*(int *)balance, READ_ONCE(reclaim_scan_type));
}

static int validate_request(u64 packed)
{
	u64 type = packed / PERF_RECLAIM_TYPE_BASE;

	if (!capable(CAP_SYS_ADMIN))
		return -EPERM;
	if (type > 3 || packed % PERF_RECLAIM_TYPE_BASE > totalram_pages())
		return -ERANGE;
	return 0;
}

static unsigned long reclaim_pages_for_request(struct mem_cgroup *group, u32 packed)
{
	unsigned long target = packed % PERF_RECLAIM_TYPE_BASE, done = 0;
	unsigned int type = packed / PERF_RECLAIM_TYPE_BASE;
	unsigned int attempt;

	mutex_lock(&reclaim_lock);
	mutex_lock(&memcg_lock);
	active_group = group;
	stop_group = false;
	mutex_unlock(&memcg_lock);
	WRITE_ONCE(reclaim_scan_type, type >= 2 ? type : 0);
	for (attempt = 0; attempt < PERF_RECLAIM_RETRIES && done < target; attempt++) {
		unsigned long freed;

		if (READ_ONCE(stop_group) || (!group && kthread_should_stop()))
			break;
		WRITE_ONCE(scan_owner, current);
		freed = try_to_free_mem_cgroup_pages(group, target - done, GFP_KERNEL,
				group ? 0 : MEMCG_RECLAIM_MAY_SWAP, NULL);
		WRITE_ONCE(scan_owner, NULL);
		if (!freed)
			break;
		done += freed;
		cond_resched();
	}
	mutex_lock(&memcg_lock);
	active_group = NULL;
	mutex_unlock(&memcg_lock);
	mutex_unlock(&reclaim_lock);
	return done;
}

static int global_reclaim_thread(void *unused)
{
	for (;;) {
		unsigned long done;

		wait_event(requests, kthread_should_stop() ||
			   atomic_read_acquire(&reclaim_pending) == 1);
		if (kthread_should_stop())
			break;
		__pm_wakeup_event(reclaim_ws, PERF_RECLAIM_WAKE_MS);
		done = reclaim_pages_for_request(NULL, READ_ONCE(reclaim_target));
		__pm_relax(reclaim_ws);
		mutex_lock(&reclaim_status_lock);
		snprintf(reclaim_status, sizeof(reclaim_status), "reclaim %lu pages", done);
		mutex_unlock(&reclaim_status_lock);
		atomic_set_release(&reclaim_pending, 0);
	}
	return 0;
}

static int global_reclaim_show(struct seq_file *m, void *unused)
{
	/* Safety fix vs stock: pair the reader with the status writer's lock. */
	mutex_lock(&reclaim_status_lock);
	seq_printf(m, "%s", reclaim_status);
	mutex_unlock(&reclaim_status_lock);
	return 0;
}

static int global_reclaim_open(struct inode *inode, struct file *file)
{
	return single_open(file, global_reclaim_show, NULL);
}

static ssize_t global_reclaim_write(struct file *file,
				    const char __user *buffer, size_t size,
				    loff_t *offset)
{
	char input[PERF_TRIGGER_LEN + 1] = { 0 };
	u64 target;
	int ret;

	ret = perf_copy_user_string(input, sizeof(input), buffer, size);
	if (ret)
		return ret;
	ret = kstrtoull(input, 10, &target);
	if (ret)
		return ret;

	ret = validate_request(target);
	if (ret)
		return ret;
	if (atomic_cmpxchg(&reclaim_pending, 0, -1))
		return -EBUSY;
	WRITE_ONCE(reclaim_target, (u32)target);
	atomic_set_release(&reclaim_pending, 1);
	wake_up(&requests);
	return size;
}

static const struct proc_ops global_reclaim_ops = {
	.proc_open = global_reclaim_open,
	.proc_read = seq_read,
	.proc_write = global_reclaim_write,
	.proc_lseek = seq_lseek,
	.proc_release = single_release,
};

static int kswapd_pid_show(struct seq_file *m, void *unused)
{
	pid_t pid = perf_find_kernel_task("kswapd0", 7);

	seq_printf(m, "%d\n", pid);
	return 0;
}

static int kswapd_pid_open(struct inode *inode, struct file *file)
{
	return single_open(file, kswapd_pid_show, NULL);
}

static const struct proc_ops kswapd_pid_ops = {
	.proc_open = kswapd_pid_open,
	.proc_read = seq_read,
	.proc_lseek = seq_lseek,
	.proc_release = single_release,
};

static int kcompactd_pid_show(struct seq_file *m, void *unused)
{
	pid_t pid = perf_find_kernel_task("kcompactd0", 10);

	seq_printf(m, "%d\n", pid);
	return 0;
}

static int kcompactd_pid_open(struct inode *inode, struct file *file)
{
	return single_open(file, kcompactd_pid_show, NULL);
}

static const struct proc_ops kcompactd_pid_ops = {
	.proc_open = kcompactd_pid_open,
	.proc_read = seq_read,
	.proc_lseek = seq_lseek,
	.proc_release = single_release,
};

static int kdamond_cpuset_show(struct seq_file *m, void *unused)
{
	mutex_lock(&affinity_lock);
	seq_printf(m, "kdamond pid:%d cpu_set:%s\n",
		   kdamond_pid, kdamond_cpu_set);
	mutex_unlock(&affinity_lock);
	return 0;
}

static int kdamond_cpuset_open(struct inode *inode, struct file *file)
{
	return single_open(file, kdamond_cpuset_show, NULL);
}

static ssize_t kdamond_cpuset_write(struct file *file,
				    const char __user *buffer, size_t size,
				    loff_t *offset)
{
	char input[PERF_TRIGGER_LEN + 1] = { 0 };
	char *allocation;
	char *cursor;
	char *cpu_list;
	char *pid_text;
	char *token;
	cpumask_t mask;
	struct task_struct *task;
	int cpu;
	int pid;
	int ret;

	ret = perf_copy_user_string(input, sizeof(input), buffer, size);
	if (ret)
		return ret;
	if (!capable(CAP_SYS_NICE))
		return -EPERM;
	if (size >= sizeof(kdamond_cpu_set))
		return -EINVAL;

	allocation = kstrdup(input, GFP_KERNEL);
	if (!allocation)
		return -ENOMEM;
	/* Safety fix vs stock: keep the allocation base separate from strsep. */
	cursor = allocation;
	cpu_list = strsep(&cursor, ";");
	pid_text = strsep(&cursor, ";");
	if (!cpu_list || !pid_text) {
		ret = -EINVAL;
		goto out_free;
	}

	cpumask_clear(&mask);
	while ((token = strsep(&cpu_list, ",")) != NULL) {
		ret = kstrtoint(token, 10, &cpu);
		/* Safety fix vs stock: reject CPU IDs outside cpumask storage. */
		if (ret || cpu < 0 || cpu >= nr_cpu_ids || !cpu_possible(cpu)) {
			pr_err("Failed to convert string to integer\n");
			ret = -EINVAL;
			goto out_free;
		}
		cpumask_set_cpu(cpu, &mask);
	}

	ret = kstrtoint(pid_text, 10, &pid);
	if (ret || pid <= 0) {
		ret = -EINVAL;
		goto out_free;
	}

	rcu_read_lock();
	task = find_task_by_vpid(pid);
	/* Safety fix vs stock: keep the task alive after dropping RCU. */
	if (task)
		get_task_struct(task);
	rcu_read_unlock();
	if (!task) {
		ret = -EINVAL;
		goto out_free;
	}
	if (!(task->flags & PF_KTHREAD) || strncmp(task->comm, "kdamond.", 8)) {
		put_task_struct(task);
		ret = -EPERM;
		goto out_free;
	}
	mutex_lock(&affinity_lock);
	ret = set_cpus_allowed_ptr(task, &mask);
	if (!ret) {
		kdamond_pid = pid;
		strscpy(kdamond_cpu_set, input, sizeof(kdamond_cpu_set));
		ret = size;
	}
	mutex_unlock(&affinity_lock);
	put_task_struct(task);

out_free:
	kfree(allocation);
	if (ret < 0)
		pr_err("kdamond_cpuset_input_parse: param err(%s)\n", input);
	return ret;
}

static const struct proc_ops kdamond_cpuset_ops = {
	.proc_open = kdamond_cpuset_open,
	.proc_read = seq_read,
	.proc_write = kdamond_cpuset_write,
	.proc_lseek = seq_lseek,
	.proc_release = single_release,
};

static ssize_t mimd_trigger_show(struct kobject *kobj,
				 struct kobj_attribute *attr, char *buffer)
{
	struct perf_trigger_event *event;
	ssize_t ret = 0;

	mutex_lock(&trigger_lock);
	if (!list_empty(&trigger_events)) {
		event = list_first_entry(&trigger_events,
					 struct perf_trigger_event, node);
		ret = snprintf(buffer, PERF_TRIGGER_LEN, "%s\n", event->text);
		list_del(&event->node);
		kfree(event);
		trigger_count--;
	}
	mutex_unlock(&trigger_lock);
	return ret;
}

static ssize_t mimd_trigger_store(struct kobject *kobj,
				  struct kobj_attribute *attr,
				  const char *buffer, size_t size)
{
	struct perf_trigger_event *event;

	mutex_lock(&trigger_lock);
	if (trigger_count >= PERF_TRIGGER_COUNT) {
		mutex_unlock(&trigger_lock);
		pr_err("mimdtrigger: trigger_event so manay that discard\n");
		return size;
	}

	event = kzalloc(sizeof(*event), GFP_KERNEL);
	if (!event) {
		mutex_unlock(&trigger_lock);
		pr_err("mimdtrigger: kmalloc struct trigger_event failed\n");
		return size;
	}
	strscpy(event->text, buffer, sizeof(event->text));
	list_add_tail(&event->node, &trigger_events);
	trigger_count++;
	mutex_unlock(&trigger_lock);
	return size;
}

static ssize_t mimd_notifier_show(struct kobject *kobj,
				  struct kobj_attribute *attr, char *buffer)
{
	return snprintf(buffer, PAGE_SIZE, "%lld\n", READ_ONCE(mimd_notifier_data));
}

static ssize_t mimd_notifier_store(struct kobject *kobj,
				   struct kobj_attribute *attr,
				   const char *buffer, size_t size)
{
	s64 value;
	int ret = kstrtoll(buffer, 10, &value);

	if (ret)
		return ret;
	WRITE_ONCE(mimd_notifier_data, value);
	return size;
}

static struct kobj_attribute mimd_trigger_attr =
	__ATTR(mimdtrigger, 0664, mimd_trigger_show, mimd_trigger_store);
static struct kobj_attribute mimd_notifier_attr =
	__ATTR(mimdnotifier, 0664, mimd_notifier_show, mimd_notifier_store);

static struct attribute *mimd_attrs[] = {
	&mimd_trigger_attr.attr,
	&mimd_notifier_attr.attr,
	NULL,
};

static const struct attribute_group mimd_attr_group = {
	.attrs = mimd_attrs,
};

static int exception_show(struct seq_file *m, void *unused)
{
	struct rtc_time tm;
	unsigned int index;
	unsigned int i;

	mutex_lock(&exception_lock);
	index = exception_count == PERF_EXCEPTION_COUNT ? exception_next : 0;
	for (i = 0; i < exception_count; i++) {
		struct perf_exception_record *record = &exceptions[index];

		rtc_time64_to_tm(record->timestamp.tv_sec, &tm);
		seq_printf(m,
			   "%d-%02d-%02d %02d:%02d:%02d UTC { %s count = %d }\n",
			   tm.tm_year + 1900, tm.tm_mon + 1, tm.tm_mday,
			   tm.tm_hour, tm.tm_min, tm.tm_sec, record->text,
			   record->repeats + 1);
		index = (index + 1) % PERF_EXCEPTION_COUNT;
	}
	mutex_unlock(&exception_lock);
	return 0;
}

static int exception_open(struct inode *inode, struct file *file)
{
	return single_open(file, exception_show, NULL);
}

static ssize_t exception_write(struct file *file, const char __user *buffer,
			       size_t size, loff_t *offset)
{
	char text[PERF_EXCEPTION_LEN + 1] = { 0 };
	struct perf_exception_record *record;
	unsigned int i;
	int ret;

	ret = perf_copy_user_string(text, sizeof(text), buffer, size);
	if (ret) {
		if (ret == -EINVAL)
			pr_err("perflock_exception userbuf size longer than 1024\n");
		else
			pr_err("perflock_exception cant copy_from_userbuf\n");
		return ret;
	}

	if (!mutex_trylock(&exception_lock))
		return size;

	for (i = 0; i < exception_count; i++) {
		record = &exceptions[i];
		if (!strcmp(text, record->text)) {
			/* Safety fix vs stock: saturate instead of duplicating at INT_MAX. */
			if (record->repeats < INT_MAX)
				record->repeats++;
			mutex_unlock(&exception_lock);
			return size;
		}
	}

	record = &exceptions[exception_next];
	ktime_get_real_ts64(&record->timestamp);
	snprintf(record->text, sizeof(record->text), "%s", text);
	record->repeats = 0;
	exception_next = (exception_next + 1) % PERF_EXCEPTION_COUNT;
	if (exception_count < PERF_EXCEPTION_COUNT)
		exception_count++;
	mutex_unlock(&exception_lock);
	return size;
}

static const struct proc_ops exception_ops = {
	.proc_open = exception_open,
	.proc_read = seq_read,
	.proc_write = exception_write,
	.proc_lseek = seq_lseek,
	.proc_release = single_release,
};

static ssize_t memcg_reclaim_once(struct kernfs_open_file *of, char *buffer,
				  size_t size, loff_t offset)
{
	u64 target;
	int ret = kstrtoull(strim(buffer), 10, &target);

	if (ret)
		return ret;
	ret = validate_request(target);
	if (ret)
		return ret;
	reclaim_pages_for_request(mem_cgroup_from_css(of_css(of)), target);
	return size;
}

static ssize_t memcg_process_fg(struct kernfs_open_file *of, char *buffer,
				size_t size, loff_t offset)
{
	int value, ret = kstrtoint(strim(buffer), 10, &value);

	if (ret)
		return ret;
	mutex_lock(&memcg_lock);
	if (active_group == mem_cgroup_from_css(of_css(of)))
		WRITE_ONCE(stop_group, value > 0);
	mutex_unlock(&memcg_lock);
	return size;
}

static struct cftype memcg_ctrl_files[] = {
	{
		.name = "reclaim_once",
		.write = memcg_reclaim_once,
	},
	{
		.name = "process_fg",
		.write = memcg_process_fg,
	},
	{ }
};

static void perf_remove_proc_entries(void)
{
	proc_remove(exception_entry);
	proc_remove(kcompactd_pid_entry);
	proc_remove(kdamond_cpuset_entry);
	proc_remove(kswapd_pid_entry);
	proc_remove(global_reclaim_entry);
	proc_remove(mimd_log_entry);
	proc_remove(perflock_records_entry);

	exception_entry = NULL;
	kcompactd_pid_entry = NULL;
	kdamond_cpuset_entry = NULL;
	kswapd_pid_entry = NULL;
	global_reclaim_entry = NULL;
	mimd_log_entry = NULL;
	perflock_records_entry = NULL;
}

static void perf_free_lists(void)
{
	struct perf_trigger_event *event;
	struct perf_trigger_event *event_tmp;

	mutex_lock(&trigger_lock);
	list_for_each_entry_safe(event, event_tmp, &trigger_events, node) {
		list_del(&event->node);
		kfree(event);
	}
	trigger_count = 0;
	mutex_unlock(&trigger_lock);

}

static int __init perf_helper_init(void)
{
	int ret;

	ret = register_trace_android_vh_tune_scan_type(perf_tune_scan_type, NULL);
	if (ret)
		goto err;
	vmscan_hook_registered = true;

	reclaim_task = kthread_create(global_reclaim_thread, NULL,
				      "g_reclaim_thread");
	if (IS_ERR(reclaim_task)) {
		ret = PTR_ERR(reclaim_task);
		reclaim_task = NULL;
		goto err;
	}
	reclaim_ws = wakeup_source_register(NULL, "reclaim_wakeup_source");
	if (!reclaim_ws) {
		ret = -ENOMEM;
		goto err;
	}

	wake_up_process(reclaim_task);
	perflock_records_entry = proc_create("perflock_records", 0664, NULL,
					     &perflock_records_ops);
	mimd_log_entry = proc_create("mimdlog", 0664, NULL, &mimd_log_ops);
	global_reclaim_entry = proc_create("global_reclaim", 0664, NULL,
					   &global_reclaim_ops);
	kswapd_pid_entry = proc_create("kswapd_pid", 0440, NULL,
				       &kswapd_pid_ops);
	kdamond_cpuset_entry = proc_create("kdamond_cpuset", 0664, NULL,
					   &kdamond_cpuset_ops);
	kcompactd_pid_entry = proc_create("kcompactd_pid", 0664, NULL,
					  &kcompactd_pid_ops);
	exception_entry = proc_create("perflock_exception", 0664, NULL,
				      &exception_ops);
	if (!perflock_records_entry || !mimd_log_entry || !global_reclaim_entry ||
	    !kswapd_pid_entry || !kdamond_cpuset_entry ||
	    !kcompactd_pid_entry || !exception_entry) {
		ret = -ENOMEM;
		goto err;
	}

	mimd_kobj = kobject_create_and_add("mimd", &THIS_MODULE->mkobj.kobj);
	if (!mimd_kobj) {
		ret = -ENOMEM;
		goto err;
	}
	ret = sysfs_create_group(mimd_kobj, &mimd_attr_group);
	if (ret)
		goto err;

	ret = cgroup_add_legacy_cftypes(&memory_cgrp_subsys, memcg_ctrl_files);
	if (ret)
		goto err;
	memcg_files_registered = true;

	return 0;

err:
	if (mimd_kobj) {
		sysfs_remove_group(mimd_kobj, &mimd_attr_group);
		kobject_put(mimd_kobj);
		mimd_kobj = NULL;
	}
	perf_remove_proc_entries();
	if (reclaim_task) {
		kthread_stop(reclaim_task);
		reclaim_task = NULL;
	}
	if (reclaim_ws) {
		wakeup_source_unregister(reclaim_ws);
		reclaim_ws = NULL;
	}
	if (vmscan_hook_registered) {
		unregister_trace_android_vh_tune_scan_type(perf_tune_scan_type, NULL);
		tracepoint_synchronize_unregister();
		vmscan_hook_registered = false;
	}
	perf_free_lists();
	return ret;
}

static void __exit perf_helper_exit(void)
{
	/* Safety fix vs stock: unregister every callback and exposed interface. */
	if (memcg_files_registered) {
		cgroup_rm_cftypes(memcg_ctrl_files);
		memcg_files_registered = false;
	}
	perf_remove_proc_entries();

	if (mimd_kobj) {
		sysfs_remove_group(mimd_kobj, &mimd_attr_group);
		kobject_put(mimd_kobj);
		mimd_kobj = NULL;
	}
	if (vmscan_hook_registered) {
		unregister_trace_android_vh_tune_scan_type(perf_tune_scan_type, NULL);
		tracepoint_synchronize_unregister();
		vmscan_hook_registered = false;
	}
	if (reclaim_task) {
		kthread_stop(reclaim_task);
		reclaim_task = NULL;
	}
	if (reclaim_ws) {
		wakeup_source_unregister(reclaim_ws);
		reclaim_ws = NULL;
	}
	perf_free_lists();
}

module_init(perf_helper_init);
module_exit(perf_helper_exit);

MODULE_DESCRIPTION("Malachite MIMD and memory management controls");
MODULE_LICENSE("GPL");
