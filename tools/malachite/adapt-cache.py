#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Adapt XRing smart cache to 6.12 without borrowing inode or folio bits."""
from pathlib import Path
import sys
p = Path(sys.argv[1]) / "smart_cache.c"
s = p.read_text()
def section(start, end, replacement):
    global s
    a = s.index(start)
    b = s.index(end, a + len(start))
    s = s[:a] + replacement + s[b:]

section("/* HACK: need to avoid conflict", "#define FILE_SHRINK_TIMEOUT", """
#include <trace/hooks/fs.h>
static DEFINE_XARRAY(sc_levels);
static DEFINE_XARRAY(sc_pending);

static void sc_evict(void *unused, struct inode *inode)
{
	xa_erase(&sc_levels, (unsigned long)inode);
}

""")
section("	if (!(mapping->host->i_state", "/* TODO: need hook mem_cgroup", """
	/* In this ACK filemap_add_folio calls mem_cgroup_charge immediately.
	 * A failed allocation leaves the original charge target unchanged. */
	{
		void *entry = xa_load(&sc_levels, (unsigned long)mapping->host);

		if (entry && xa_insert(&sc_pending, (unsigned long)folio, entry, GFP_NOWAIT))
			return;
	}
}

static void vh_mem_cgroup_charge(void *data, struct folio *folio,
				 struct mem_cgroup **memcg)
{
	struct mem_cgroup *target;
	void *entry;

	if (xa_empty(&sc_pending))
		return;
	entry = xa_erase(&sc_pending, (unsigned long)folio);
	if (!entry || !memcg || !*memcg)
		return;
	rcu_read_lock();
	target = get_cache_memcg(xa_to_value(entry));
	if (target && css_tryget_online(&target->css)) {
		css_put(&(*memcg)->css);
		*memcg = target;
	}
	rcu_read_unlock();
}

""")
section("	while (inode->i_sb->s_magic", "	return inode;", """	/* Do not assume a private overlayfs file layout. */
	if (inode->i_sb->s_magic == OVERLAYFS_SUPER_MAGIC)
		return NULL;
""")
section("	spin_lock(&inode->i_lock);\n	inode->i_state", "out:\n	fdput(f);", """
	if (level)
		ret = xa_err(xa_store(&sc_levels, (unsigned long)inode,
				      xa_mk_value(level), GFP_KERNEL));
	else {
		xa_erase(&sc_levels, (unsigned long)inode);
		sc_file_shrink(inode, 0, -1);
	}
""")
s = s[:s.index("int smart_cache_init(void)")] + """
static void sc_release_tables(void)
{
	tracepoint_synchronize_unregister();
	xa_destroy(&sc_pending);
	xa_destroy(&sc_levels);
}

int smart_cache_init(void)
{
	int ret = register_trace_android_vh_evict(sc_evict, NULL);

	if (ret)
		return ret;
	ret = sc_register_hooks();
	if (ret)
		goto undo_evict;
	ret = sysfs_create_group(kernel_kobj, &smart_cache_attr_group);
	if (!ret)
		return 0;
	sc_unregister_hooks();
undo_evict:
	unregister_trace_android_vh_evict(sc_evict, NULL);
	sc_release_tables();
	return ret;
}

void smart_cache_exit(void)
{
	sysfs_remove_group(kernel_kobj, &smart_cache_attr_group);
	sc_unregister_hooks();
	unregister_trace_android_vh_evict(sc_evict, NULL);
	sc_release_tables();
}
"""
for invalid in ("->i_state", "folio->private", "I_CACHE_LEVEL", "f.file"):
    if invalid in s:
        raise ValueError(invalid)
p.write_text(s)
