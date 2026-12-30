#!/bin/bash
# SPDX-License-Identifier: GPL-2.0-only
# Test request accounting and scope with a simulated reclaim provider.
set -euo pipefail
cd "$(dirname "$0")"
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
cat > "$work/test.c" <<'C'
#include <assert.h>
#include <errno.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
typedef uint64_t u64;
typedef uint32_t u32;
struct mem_cgroup { int id; };
enum scan_balance { SCAN_EQUAL, SCAN_FRACT, SCAN_ANON, SCAN_FILE };
static int owner, other, *current=&owner, *scan_owner;
static int reclaim_scan_type;
static struct mem_cgroup *active_group;
static bool stop_group, admin=true, stopping;
static unsigned calls, budget, limit;
#define READ_ONCE(x) (x)
#define WRITE_ONCE(x,y) ((x)=(y))
#define capable(x) admin
#define totalram_pages() 2000000UL
#define MEMCG_RECLAIM_MAY_SWAP 2
#define GFP_KERNEL 0
#define mutex_lock(x)
#define mutex_unlock(x)
#define kthread_should_stop() stopping
#define cond_resched()
static unsigned long try_to_free_mem_cgroup_pages(struct mem_cgroup *, unsigned long,
                                                  int, int, int *);
C
source_file=board-compat/perf_helper.c
sed -n '/^#define PERF_RECLAIM_TYPE_BASE/p; /^#define PERF_RECLAIM_RETRIES/p; /^static void perf_tune_scan_type/,/^static int global_reclaim_thread/{ /^static int global_reclaim_thread/!p; }' "$source_file" >> "$work/test.c"
cat >> "$work/test.c" <<'C'
static unsigned long try_to_free_mem_cgroup_pages(struct mem_cgroup *group,
        unsigned long requested, int mask, int options, int *swappiness)
{
	enum scan_balance scan=SCAN_FRACT;
	assert(!swappiness && group==active_group);
	assert(options==(group ? 0 : MEMCG_RECLAIM_MAY_SWAP));
	current=&other;
	perf_tune_scan_type(NULL,&scan);
	assert(scan==SCAN_FRACT);
	current=&owner;
	perf_tune_scan_type(NULL,&scan);
	assert((int)scan==(reclaim_scan_type ? reclaim_scan_type : SCAN_FRACT));
	if (++calls==limit) stop_group=true;
	return requested < budget ? requested : budget;
}
int main(void)
{
	struct mem_cgroup group={};
	enum scan_balance after=SCAN_EQUAL;
	admin=false;
	assert(validate_request(1)==-EPERM);
	admin=true;
	assert(validate_request(UINT64_MAX)==-ERANGE);
	assert(validate_request(2000001)==-ERANGE);
	assert(!validate_request(30000005));
	budget=2;
	assert(reclaim_pages_for_request(NULL,30000005)==5 && calls==3);
	assert(!scan_owner && !active_group);
	perf_tune_scan_type(NULL,&after);
	assert(after==SCAN_EQUAL);
	calls=0;limit=1;
	assert(reclaim_pages_for_request(&group,20000005)==2 && calls==1);
	assert(!scan_owner && !active_group);
	calls=0;limit=0;budget=0;
	assert(!reclaim_pages_for_request(NULL,2000) && calls==1);
	calls=0;budget=1;
	assert(reclaim_pages_for_request(NULL,1000)==PERF_RECLAIM_RETRIES);
	calls=0;stopping=true;
	assert(!reclaim_pages_for_request(NULL,20) && !calls);
	puts("Verified reclaim scope, bounds, stop, no progress, retries and accounting");
}
C
gcc -std=gnu11 -O1 -g -no-pie -fsanitize=address,undefined -fno-sanitize-recover=all "$work/test.c" -o "$work/test"
"$work/test"
