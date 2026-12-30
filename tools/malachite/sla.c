// SPDX-License-Identifier: GPL-2.0-only
// Malachite SLA collector. Retains the 16-byte record ABI of the GPL
// yamaizano/MewType dash collector (1790233566c0179245afbf10a513e777691e3147).
// No routing, packet modification or userspace write access to ring memory.
#include <linux/bitmap.h>
#include <linux/fs.h>
#include <linux/ip.h>
#include <linux/mm.h>
#include <linux/module.h>
#include <linux/netdevice.h>
#include <linux/netfilter_ipv4.h>
#include <linux/proc_fs.h>
#include <linux/seq_file.h>
#include <linux/skbuff.h>
#include <linux/slab.h>
#include <linux/tcp.h>
#include <linux/udp.h>
#include <linux/vmalloc.h>
#include <net/ip.h>
#include <net/sock.h>

#define SLOTS 1279
#define PORTS 127
#define RING_BYTES 20480
#define IFACE_LIMIT 16
struct sample {
	u64 ms;
	u32 length;
	u16 port;
	u8 direction, request;
};
struct ring {
	u32 magic, count, index, reserved;
	struct sample records[SLOTS];
};
static_assert(sizeof(struct sample) == 16);
static_assert(offsetof(struct ring, records) == 16);
static_assert(sizeof(struct ring) == RING_BYTES);

struct tracker {
	struct list_head link;
	char name[IFNAMSIZ];
	struct proc_dir_entry *map, *stats;
	struct ring *buf;
	u64 bytes;
	DECLARE_BITMAP(pending, 65536);
};

static LIST_HEAD(trackers);
static DEFINE_MUTEX(control);
static DEFINE_SPINLOCK(lock);
static struct proc_dir_entry *dir, *config;
static bool enabled, rate_on, voip;
static u32 uid;
static __be32 address;
static __be16 port;
static u16 ports[PORTS] = {80, 443}, limit_ms = 5, max_size = 4096;

/* All tracker lookups, statistics and configuration changes hold lock.
 * control serializes process-context creation and teardown. */
static void record_packet(struct tracker *t, u16 local, bool tx, u32 bytes, u64 now)
{
	struct ring *r = t->buf;
	u32 index = READ_ONCE(r->index);
	struct sample *prev, *rec;
	bool reply;

	if (index >= SLOTS)
		return;
	t->bytes += bytes;
	reply = !tx && test_and_clear_bit(local, t->pending);
	if (tx)
		__set_bit(local, t->pending);
	prev = &r->records[index ? index - 1 : SLOTS - 1];
	bytes += ETH_HLEN;
	if (!tx && !reply && prev->direction == 2 && !prev->request &&
	    prev->port == local && now - prev->ms <= limit_ms &&
	    bytes <= max_size && prev->length <= max_size - bytes) {
		WRITE_ONCE(prev->length, prev->length + bytes);
		return;
	}
	rec = &r->records[index];
	*rec = (struct sample){now, bytes, local, tx ? 1 : 2, tx || reply};
	smp_store_release(&r->index, index + 1 == SLOTS ? 0 : index + 1);
}

static u64 now_ms(void)
{
	struct timespec64 ts;

	ktime_get_real_ts64(&ts);
	return ts.tv_sec * 1000 + ts.tv_nsec / NSEC_PER_MSEC;
}

static unsigned int observe(void *priv, struct sk_buff *skb,
			    const struct nf_hook_state *st)
{
	bool tx = st->hook == NF_INET_POST_ROUTING;
	const struct net_device *dev = tx ? st->out : st->in;
	struct iphdr ip;
	struct tcphdr tcp;
	struct tracker *t;
	int offset = skb_network_offset(skb);
	u32 len, hdr;
	u16 local;

	if (!READ_ONCE(enabled) || !dev || offset < 0 ||
	    skb_copy_bits(skb, offset, &ip, sizeof(ip)) ||
	    ip.version != 4 || ip.ihl < 5 || ip_is_fragment(&ip))
		return NF_ACCEPT;
	len = ntohs(ip.tot_len);
	hdr = ip.ihl * 4;
	if (len < hdr || len > skb->len - offset)
		return NF_ACCEPT;
	if (ip.protocol == IPPROTO_UDP && tx && READ_ONCE(voip)) {
		struct udphdr udp;
		struct sock *sk = skb->sk;

		if (sk && sk_fullsock(sk) && len >= hdr + sizeof(udp) &&
		    !skb_copy_bits(skb, offset + hdr, &udp, sizeof(udp)) &&
		    udp.dest != htons(53)) {
			spin_lock_bh(&lock);
			if (enabled && voip && uid && uid == __kuid_val(sk->sk_uid) && !address) {
				address = ip.daddr;
				port = udp.dest;
			}
			spin_unlock_bh(&lock);
		}
		return NF_ACCEPT;
	}
	if (ip.protocol != IPPROTO_TCP || len < hdr + sizeof(tcp) ||
	    skb_copy_bits(skb, offset + hdr, &tcp, sizeof(tcp)) || tcp.doff < 5)
		return NF_ACCEPT;
	hdr += tcp.doff * 4;
	if (len < hdr)
		return NF_ACCEPT;
	local = ntohs(tx ? tcp.source : tcp.dest);
	spin_lock_bh(&lock);
	if (enabled && rate_on) {
		list_for_each_entry(t, &trackers, link) {
			if (strcmp(t->name, dev->name))
				continue;
			if (len > hdr)
				record_packet(t, local, tx, skb->len,
					      now_ms());
			else if (tcp.fin || tcp.rst)
				__clear_bit(local, t->pending);
			break;
		}
	}
	spin_unlock_bh(&lock);
	return NF_ACCEPT;
}

static struct nf_hook_ops hooks[] = {
	{ .hook = observe, .pf = NFPROTO_IPV4, .hooknum = NF_INET_PRE_ROUTING,
	  .priority = NF_IP_PRI_CONNTRACK + 2 },
	{ .hook = observe, .pf = NFPROTO_IPV4, .hooknum = NF_INET_POST_ROUTING,
	  .priority = NF_IP_PRI_LAST },
};

static int map_ring(struct file *f, struct vm_area_struct *vma)
{
	struct tracker *t = pde_data(file_inode(f));

	if (vma->vm_pgoff || vma->vm_end - vma->vm_start != RING_BYTES ||
	    (vma->vm_flags & (VM_WRITE | VM_EXEC)))
		return -EINVAL;
	vm_flags_clear(vma, VM_MAYWRITE | VM_MAYEXEC);
	vm_flags_set(vma, VM_DONTEXPAND | VM_DONTDUMP);
	return remap_vmalloc_range(vma, t->buf, 0);
}

static ssize_t read_ring(struct file *f, char __user *dst, size_t n, loff_t *pos)
{
	struct tracker *t = pde_data(file_inode(f));
	struct ring *copy = kvmalloc(RING_BYTES, GFP_KERNEL);
	ssize_t ret;

	if (!copy)
		return -ENOMEM;
	spin_lock_bh(&lock);
	memcpy(copy, t->buf, RING_BYTES);
	spin_unlock_bh(&lock);
	ret = simple_read_from_buffer(dst, n, pos, copy, RING_BYTES);
	kvfree(copy);
	return ret;
}

static const struct proc_ops map_ops = {
	.proc_read = read_ring, .proc_mmap = map_ring, .proc_lseek = default_llseek,
};

static ssize_t traffic_read(struct file *f, char __user *dst, size_t n, loff_t *pos)
{
	struct tracker *t = pde_data(file_inode(f));
	char text[24];
	u64 value;

	spin_lock_bh(&lock);
	value = t->bytes;
	spin_unlock_bh(&lock);
	return simple_read_from_buffer(dst, n, pos, text,
				       scnprintf(text, sizeof(text), "%llu\n", value));
}

static ssize_t traffic_write(struct file *f, const char __user *src, size_t n, loff_t *pos)
{
	struct tracker *t = pde_data(file_inode(f));
	u64 value;
	int ret = kstrtoull_from_user(src, n, 10, &value);

	if (ret)
		return ret;
	spin_lock_bh(&lock);
	t->bytes = value;
	spin_unlock_bh(&lock);
	return n;
}

static const struct proc_ops stats_ops = {
	.proc_read = traffic_read, .proc_write = traffic_write, .proc_lseek = default_llseek,
};

static int add_tracker(const char *name)
{
	struct tracker *t;
	char path[IFNAMSIZ + 6];
	int count = 0;

	if (!dev_valid_name(name))
		return -EINVAL;
	list_for_each_entry(t, &trackers, link) {
		if (!strcmp(t->name, name))
			return 0;
		count++;
	}
	if (count >= IFACE_LIMIT)
		return -ENOSPC;
	t = kzalloc(sizeof(*t), GFP_KERNEL);
	if (!t)
		return -ENOMEM;
	strscpy(t->name, name, sizeof(t->name));
	t->buf = vmalloc_user(RING_BYTES);
	if (!t->buf)
		goto fail;
	t->buf->magic = 0x686a7379;
	t->buf->count = SLOTS;
	snprintf(path, sizeof(path), "%s_mmap", name);
	t->map = proc_create_data(path, 0440, dir, &map_ops, t);
	if (!t->map)
		goto fail;
	snprintf(path, sizeof(path), "%s_stats", name);
	t->stats = proc_create_data(path, 0640, dir, &stats_ops, t);
	if (!t->stats) {
		proc_remove(t->map);
		goto fail;
	}
	spin_lock_bh(&lock);
	list_add(&t->link, &trackers);
	spin_unlock_bh(&lock);
	return 0;
fail:
	vfree(t->buf);
	kfree(t);
	return -ENOMEM;
}

static void disable_tracking(void)
{
	struct tracker *t, *next;
	LIST_HEAD(old);

	spin_lock_bh(&lock);
	WRITE_ONCE(enabled, false);
	rate_on = false;
	address = 0;
	port = 0;
	list_splice_init(&trackers, &old);
	spin_unlock_bh(&lock);
	list_for_each_entry_safe(t, next, &old, link) {
		list_del(&t->link);
		proc_remove(t->map);
		proc_remove(t->stats);
		vfree(t->buf);
		kfree(t);
	}
}

static int config_show(struct seq_file *m, void *unused)
{
	int i;

	mutex_lock(&control);
	seq_printf(m, "enable=%d\nrate_on=%d\nports=", enabled, rate_on);
	for (i = 0; i < PORTS && ports[i]; i++)
		seq_printf(m, i ? ",%u" : "%u", ports[i]);
	seq_printf(m, "\nmax_size=%u\nlimit_time=%u\nvoip_enable=%d\nvoip_uid=%u\n",
		   max_size, limit_ms, voip, uid);
	mutex_unlock(&control);
	return 0;
}

static int config_open(struct inode *inode, struct file *f)
{
	return single_open(f, config_show, NULL);
}

static int apply_command(char *cmd)
{
	struct tracker *t;
	char *value = strchr(cmd, '=');
	u32 v;
	int ret = 0;

	if (!strcmp(cmd, "hash_clear")) {
		spin_lock_bh(&lock);
		list_for_each_entry(t, &trackers, link)
			bitmap_zero(t->pending, 65536);
		spin_unlock_bh(&lock);
		return 0;
	}
	if (!value)
		return -EINVAL;
	*value++ = '\0';
	if (!strcmp(cmd, "iface"))
		return add_tracker(value);
	if (!strcmp(cmd, "ports")) {
		u16 list[PORTS] = {};
		char *item;
		int i = 0;

		while ((item = strsep(&value, ","))) {
			if (i == PORTS || kstrtou16(item, 10, &list[i]) || !list[i])
				return -EINVAL;
			i++;
		}
		memcpy(ports, list, sizeof(list));
		return 0;
	}
	if (kstrtou32(value, 10, &v))
		return -EINVAL;
	if (!strcmp(cmd, "enable") && !v) {
		disable_tracking();
		return 0;
	}
	spin_lock_bh(&lock);
	if (!strcmp(cmd, "enable") && v == 1) {
		rate_on = true;
		WRITE_ONCE(enabled, true);
	} else if (!strcmp(cmd, "rate_on") && v <= 1) {
		rate_on = v;
	} else if (!strcmp(cmd, "reset_traffic") && v == 1) {
		list_for_each_entry(t, &trackers, link)
			t->bytes = 0;
	} else if (!strcmp(cmd, "max_size") && v >= 4096 && v <= U16_MAX) {
		max_size = v;
	} else if (!strcmp(cmd, "limit_time") && v >= 5 && v <= U16_MAX) {
		limit_ms = v;
	} else if (!strcmp(cmd, "voip_enable") && v <= 1) {
		address = 0;
		port = 0;
		WRITE_ONCE(voip, !!v);
	} else if (!strcmp(cmd, "voip_uid")) {
		address = 0;
		port = 0;
		uid = v;
	} else {
		ret = -EINVAL;
	}
	spin_unlock_bh(&lock);
	return ret;
}

static ssize_t config_write(struct file *f, const char __user *src, size_t n, loff_t *pos)
{
	char cmd[781];
	int ret;

	if (!n)
		return 0;
	if (n >= sizeof(cmd))
		return -E2BIG;
	if (copy_from_user(cmd, src, n))
		return -EFAULT;
	cmd[n] = 0;
	mutex_lock(&control);
	ret = apply_command(strim(cmd));
	mutex_unlock(&control);
	if (ret)
		return ret;
	return n;
}

static const struct proc_ops config_ops = {
	.proc_open = config_open, .proc_read = seq_read, .proc_write = config_write,
	.proc_lseek = seq_lseek, .proc_release = single_release,
};

static int voip_show(struct seq_file *m, void *unused)
{
	__be32 a;
	__be16 p;

	spin_lock_bh(&lock);
	a = address;
	p = port;
	address = 0;
	port = 0;
	spin_unlock_bh(&lock);
	seq_printf(m, "%u,%u", (__force u32)a, (__force u16)p);
	return 0;
}
DEFINE_PROC_SHOW_ATTRIBUTE(voip);

static int __init collector_init(void)
{
	int ret;

	if (PAGE_SIZE != 4096)
		return -EOPNOTSUPP;
	ret = nf_register_net_hooks(&init_net, hooks, ARRAY_SIZE(hooks));
	if (ret)
		return ret;
	dir = proc_mkdir("sla", NULL);
	if (!dir)
		goto fail;
	if (!proc_create("sla_voip_state", 0440, dir, &voip_proc_ops))
		goto fail;
	config = proc_create("config", 0640, dir, &config_ops);
	if (!config)
		goto fail;
	return 0;
fail:
	if (dir)
		proc_remove(dir);
	nf_unregister_net_hooks(&init_net, hooks, ARRAY_SIZE(hooks));
	return -ENOMEM;
}

static void __exit collector_exit(void)
{
	proc_remove(config);
	nf_unregister_net_hooks(&init_net, hooks, ARRAY_SIZE(hooks));
	disable_tracking();
	proc_remove(dir);
}
module_init(collector_init);
module_exit(collector_exit);
MODULE_DESCRIPTION("Malachite IPv4 statistics collector");
MODULE_LICENSE("GPL v2");
