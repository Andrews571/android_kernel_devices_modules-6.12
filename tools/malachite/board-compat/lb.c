// SPDX-License-Identifier: GPL-2.0-only
/* Poco X7 launch_boost: cold launch read and mapped-page records, 4K ACK. */
#include <linux/bitmap.h>
#include <linux/capability.h>
#include <linux/compat.h>
#include <linux/device.h>
#include <linux/file.h>
#include <linux/fs.h>
#include <linux/module.h>
#include <linux/mutex.h>
#include <linux/proc_fs.h>
#include <linux/seq_file.h>
#include <linux/slab.h>
#include <linux/uaccess.h>
#include <linux/workqueue.h>
#include <trace/hooks/mm.h>

#define LB_NAME "launch_boost"
#define MAX_EVENTS 8192
#define MAX_FILES 256
#define MAX_APPS 100
#define MAX_RECORD (2U << 20)
#define MAX_TOTAL (10U << 20)

struct app { u32 uid; s32 pid; char name[256]; };
struct size_request { struct app id; u64 size; };
struct info { struct app id; u32 files, reserved; u64 size; u8 data[]; };
struct entry {
	s64 sec, nsec;
	u64 ino, pages;
	char path[256];
	u32 words, reserved;
	unsigned long bits[];
};
struct names { u32 count; struct app ids[MAX_APPS]; };
static_assert(PAGE_SIZE == 4096);
static_assert(sizeof(struct app) == 264);
static_assert(sizeof(struct size_request) == 272);
static_assert(sizeof(struct info) == 280);
static_assert(sizeof(struct entry) == 296);
static_assert(sizeof(struct names) == 26404);
#define CMD(n) _IOWR('L', n, struct app)
static_assert(CMD(1) == 0xc1084c01U);

struct event { struct file *file; pgoff_t first, last; };
struct record {
	struct list_head node;
	struct info *data;
};
static LIST_HEAD(history);
static size_t bytes;
static unsigned int count;
static DEFINE_MUTEX(control);
static DEFINE_SPINLOCK(event_lock);
static struct event *events;
static struct app active;
static unsigned int used;
static u32 debug_uid = U32_MAX;
static unsigned int debug_samples;
static unsigned long deadline;
static struct proc_dir_entry *directory;
static struct class *lb_class;
static int major;

static bool same(const struct app *a, const struct app *b)
{
	return a->uid == b->uid && !strcmp(a->name, b->name);
}

/* No path walks, user copies or memory allocations inside filemap hooks. */
static void capture(struct file *file, pgoff_t first, pgoff_t last)
{
	unsigned long flags;
	u32 uid = __kuid_val(current_uid());

	if (!READ_ONCE(events) || !file || last < first ||
	    !S_ISREG(file_inode(file)->i_mode))
		return;
	spin_lock_irqsave(&event_lock, flags);
	if (events && uid == active.uid && used < MAX_EVENTS &&
	    (active.pid <= 0 || active.pid == current->tgid || active.pid == current->pid)) {
		events[used++] = (struct event){ get_file(file), first, last };
		if (uid == debug_uid)
			WRITE_ONCE(debug_samples, debug_samples + 1);
	}
	spin_unlock_irqrestore(&event_lock, flags);
}

static void on_read(void *unused, struct file *file, loff_t pos, size_t len)
{
	if (pos >= 0 && len && len - 1 <= S64_MAX - pos)
		capture(file, pos >> PAGE_SHIFT, (pos + len - 1) >> PAGE_SHIFT);
}

static void on_map(void *unused, struct file *file, pgoff_t orig,
		   pgoff_t first, pgoff_t last, vm_fault_t result)
{
	if (!(result & VM_FAULT_ERROR))
		capture(file, first, last);
}

static struct record *lookup(const struct app *id)
{
	struct record *r;

	list_for_each_entry(r, &history, node)
		if (same(id, &r->data->id))
			return r;
	return NULL;
}

static void discard(struct record *r)
{
	if (!r)
		return;
	list_del(&r->node);
	count--;
	bytes -= r->data->size;
	kvfree(r->data);
	kfree(r);
}

static bool executable_path(const char *path)
{
	static const char * const types[] = { "apk", "dex", "vdex", "odex", "art", "so", "jar" };
	const char *suffix = strrchr(path, '.');
	unsigned int i;

	if (!suffix || *path != '/')
		return false;
	for (i = 0; i < ARRAY_SIZE(types); i++)
		if (!strcmp(suffix + 1, types[i]))
			return true;
	return false;
}

static int compile_record(struct event *batch, unsigned int nr)
{
	struct entry **index;
	struct record *r;
	struct info *info;
	unsigned int i;
	int ret = -ENOMEM;

	index = kcalloc(MAX_FILES, sizeof(*index), GFP_KERNEL);
	if (!index)
		return ret;
	r = kzalloc(sizeof(*r), GFP_KERNEL);
	if (!r)
		goto free_index;
	info = kvzalloc(MAX_RECORD, GFP_KERNEL);
	if (!info)
		goto free_record;
	info->id = active;
	info->size = sizeof(*info);
	for (i = 0; i < nr; ++i) {
		struct event *e = &batch[i];
		struct inode *inode = file_inode(e->file);
		struct timespec64 stamp = inode_get_mtime(inode);
		char buf[256], *path;
		loff_t len = i_size_read(inode);
		u64 pages;
		unsigned int j;
		struct entry *f = NULL;

		cond_resched();
		if (len <= 0)
			continue;
		pages = DIV_ROUND_UP_ULL((u64)len, PAGE_SIZE);
		if (pages > MAX_RECORD * 8 || e->first >= pages)
			continue;
		path = d_path(&e->file->f_path, buf, sizeof(buf));
		if (IS_ERR(path) || !executable_path(path))
			continue;
		for (j = 0; j < info->files; ++j)
			if (index[j]->ino == inode->i_ino && !strcmp(index[j]->path, path)) {
				f = index[j];
				break;
			}
		if (!f) {
			size_t words = BITS_TO_LONGS(pages);
			size_t size = struct_size(f, bits, words);

			if (info->files == MAX_FILES || size > MAX_RECORD - info->size)
				continue;
			f = (void *)((u8 *)info + info->size);
			f->sec = stamp.tv_sec;
			f->nsec = stamp.tv_nsec;
			f->ino = inode->i_ino;
			f->pages = pages;
			f->words = words;
			strscpy(f->path, path, sizeof(f->path));
			index[info->files++] = f;
			info->size += size;
		}
		if (f->pages == pages && f->sec == stamp.tv_sec && f->nsec == stamp.tv_nsec)
			bitmap_set(f->bits, e->first, min_t(u64, e->last, pages - 1) - e->first + 1);
	}
	if (!info->files) {
		ret = -ENODATA;
		goto free_info;
	}
	r->data = kvmalloc(info->size, GFP_KERNEL);
	if (!r->data)
		goto free_info;
	memcpy(r->data, info, info->size);
	discard(lookup(&active));
	while (count >= MAX_APPS || bytes + info->size > MAX_TOTAL)
		discard(list_first_entry(&history, struct record, node));
	list_add_tail(&r->node, &history);
	bytes += info->size;
	count++;
	kvfree(info);
	kfree(index);
	return 0;
free_info:
	kvfree(info);
free_record:
	kfree(r);
free_index:
	kfree(index);
	return ret;
}

/* Caller holds control. Detach before dropping file references. */
static int finish(bool save)
{
	struct event *batch;
	unsigned long flags;
	unsigned int nr;
	int ret;

	spin_lock_irqsave(&event_lock, flags);
	batch = events;
	WRITE_ONCE(events, NULL);
	debug_uid = U32_MAX;
	nr = used;
	used = 0;
	spin_unlock_irqrestore(&event_lock, flags);
	if (!batch)
		return -ENOENT;
	ret = save ? compile_record(batch, nr) : 0;
	while (nr)
		fput(batch[--nr].file);
	kvfree(batch);
	return ret;
}

static void expire(struct work_struct *work)
{
	mutex_lock(&control);
	if (events && time_after_eq(jiffies, deadline))
		finish(false);
	mutex_unlock(&control);
}
static DECLARE_DELAYED_WORK(timeout_work, expire);

static int start(const struct app *id)
{
	struct event *batch;
	unsigned long flags;

	if (events)
		return -EBUSY;
	batch = kvcalloc(MAX_EVENTS, sizeof(*batch), GFP_KERNEL);
	if (!batch)
		return -ENOMEM;
	spin_lock_irqsave(&event_lock, flags);
	active = *id;
	WRITE_ONCE(events, batch);
	spin_unlock_irqrestore(&event_lock, flags);
	deadline = jiffies + 30 * HZ;
	mod_delayed_work(system_wq, &timeout_work, 30 * HZ);
	return 0;
}

static long lb_ioctl(struct file *file, unsigned int op, unsigned long arg)
{
	void __user *user = (void __user *)arg;
	struct app id = {};
	struct record *r;
	struct size_request size = {};
	struct names *names;
	u64 capacity = 0;
	size_t len = 0;
	void *out = NULL;
	long ret = 0;

	if (!capable(CAP_SYS_ADMIN))
		return -EPERM;
	if (op != CMD(9)) {
		if (copy_from_user(&id, user, sizeof(id)))
			return -EFAULT;
		if (op != CMD(2) && (!id.name[0] || !memchr(id.name, 0, sizeof(id.name))))
			return -EINVAL;
		if (op != CMD(2))
			memset(id.name + strlen(id.name), 0, sizeof(id.name) - strlen(id.name));
	}
	if (op == CMD(8) && get_user(capacity, &((struct info __user *)user)->size))
		return -EFAULT;
	mutex_lock(&control);
	r = lookup(&id);
	switch (op) {
	case CMD(1):
		ret = start(&id);
		break;
	case CMD(2):
		/* The reference copies only the UID for diagnostics. */
		spin_lock_irq(&event_lock);
		debug_uid = id.uid;
		debug_samples = 0;
		spin_unlock_irq(&event_lock);
		break;
	case CMD(3):
		if (events && same(&id, &active))
			finish(false);
		discard(r);
		break;
	case CMD(5):
	case CMD(6):
		ret = events && same(&id, &active) ? finish(op == CMD(5)) : -ENOENT;
		break;
	case CMD(7):
		if (!r) {
			ret = -ENOENT;
			break;
		}
		size.id = id;
		size.size = r->data->size + sizeof(size);
		out = &size;
		len = sizeof(size);
		break;
	case CMD(8):
		if (!r || capacity < r->data->size || capacity > MAX_TOTAL) {
			ret = !r ? -ENOENT : -EINVAL;
			break;
		}
		out = kvzalloc(capacity, GFP_KERNEL);
		if (!out) {
			ret = -ENOMEM;
			break;
		}
		memcpy(out, r->data, r->data->size);
		len = capacity;
		break;
	case CMD(9):
		names = kvzalloc(sizeof(*names), GFP_KERNEL);
		if (!names) {
			ret = -ENOMEM;
			break;
		}
		list_for_each_entry(r, &history, node)
			names->ids[names->count++] = r->data->id;
		out = names;
		len = sizeof(*names);
		break;
	default:
		ret = -ENOTTY;
	}
	mutex_unlock(&control);
	if (out && copy_to_user(user, out, len))
		ret = -EFAULT;
	if (out != &size)
		kvfree(out);
	return ret;
}

static const struct file_operations lb_fops = {
	.owner = THIS_MODULE,
	.unlocked_ioctl = lb_ioctl,
#ifdef CONFIG_COMPAT
	.compat_ioctl = compat_ptr_ioctl,
#endif
};

static int summary(struct seq_file *seq, void *unused)
{
	struct record *r;

	if (!capable(CAP_SYS_ADMIN))
		return -EPERM;
	mutex_lock(&control);
	seq_printf(seq, "debug samples: %u\n", READ_ONCE(debug_samples));
	seq_printf(seq, "total memory size %zu app_num: %u\n", bytes, count);
	list_for_each_entry(r, &history, node)
		seq_printf(seq, "app:%s, uid:%u, file num:%u, size:%llu\n",
			   r->data->id.name, r->data->id.uid, r->data->files, r->data->size);
	mutex_unlock(&control);
	return 0;
}

static int __init lb_init(void)
{
	struct device *dev;
	int err;

	major = register_chrdev(0, LB_NAME, &lb_fops);
	if (major < 0)
		return major;
	lb_class = class_create("lb");
	if (IS_ERR(lb_class)) {
		err = PTR_ERR(lb_class);
		goto chr;
	}
	directory = proc_mkdir(LB_NAME, NULL);
	if (!directory || !proc_create_single("collect", 0400, directory, summary)) {
		err = -ENOMEM;
		goto proc;
	}
	err = register_trace_android_vh_filemap_read(on_read, NULL);
	if (err)
		goto proc;
	err = register_trace_android_vh_filemap_map_pages(on_map, NULL);
	if (err)
		goto read;
	dev = device_create(lb_class, NULL, MKDEV(major, 0), NULL, LB_NAME);
	if (!IS_ERR(dev))
		return 0;
	err = PTR_ERR(dev);
	unregister_trace_android_vh_filemap_map_pages(on_map, NULL);
read:
	unregister_trace_android_vh_filemap_read(on_read, NULL);
	tracepoint_synchronize_unregister();
proc:
	proc_remove(directory);
	class_destroy(lb_class);
chr:
	unregister_chrdev(major, LB_NAME);
	return err;
}

static void __exit lb_exit(void)
{
	device_destroy(lb_class, MKDEV(major, 0));
	unregister_chrdev(major, LB_NAME);
	class_destroy(lb_class);
	proc_remove(directory);
	unregister_trace_android_vh_filemap_map_pages(on_map, NULL);
	unregister_trace_android_vh_filemap_read(on_read, NULL);
	tracepoint_synchronize_unregister();
	cancel_delayed_work_sync(&timeout_work);
	mutex_lock(&control);
	finish(false);
	while (!list_empty(&history))
		discard(list_first_entry(&history, struct record, node));
	mutex_unlock(&control);
}
module_init(lb_init);
module_exit(lb_exit);
MODULE_LICENSE("GPL");
MODULE_DESCRIPTION("Malachite launch page collection");
