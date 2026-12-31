// SPDX-License-Identifier: GPL-2.0-only
/*
 * Read-only Malachite subset of the Mi memory reporting interface.
 * ABI reference: MiCode/MTK_kernel_device_modules at
 * 36e0d9261ece65534f2ee18509b43f0bbfda0ab5, drivers/misc/xiaomi/mi_memory.
 * No vendor commands, raw serials, debugfs, polling or exported host pointer.
 */
#include <linux/device.h>
#include <linux/module.h>
#include <linux/of.h>
#include <linux/platform_device.h>
#include <linux/of_platform.h>
#include <linux/proc_fs.h>
#include <linux/seq_file.h>
#include <linux/unaligned.h>
#include <scsi/scsi_device.h>
#include <scsi/scsi_host.h>
#include "ufshcd-priv.h"
#include "mi_format.h"

static struct class *mi_class;
static struct device *mi_dev;
static struct proc_dir_entry *mv;

static int dram_type = -ENODATA;
static int dram_size = -ENODATA;
static int dram_id = -ENODATA;

static void __init read_dram(void)
{
	struct device_node *np = of_find_node_by_path("/soc/dramc@10230000");
	u32 count, value, ranks[8];

	if (!np)
		return;
	if (!of_property_read_u32(np, "dram_type", &value) && value <= INT_MAX)
		dram_type = value;
	if (!of_property_read_u32(np, "rk_cnt", &count) && count && count <= ARRAY_SIZE(ranks) &&
	    of_property_count_u32_elems(np, "rk_size") == count &&
	    !of_property_read_u32_array(np, "rk_size", ranks, count))
		dram_size = mi_ranks(ranks, count);
	if (!of_property_read_u32(np, "mr_cnt", &count) && count && count <= 256 &&
	    of_property_count_u32_elems(np, "mr") == 2 * count &&
	    !of_property_read_u32_index(np, "mr", 1, &value))
		dram_id = value & 0xff;
	of_node_put(np);
}

static ssize_t ddr_size_show(struct device *dev, struct device_attribute *a, char *buf)
{
	return dram_size < 0 ? dram_size : sysfs_emit(buf, "%d\n", dram_size);
}
static DEVICE_ATTR_RO(ddr_size);

static ssize_t ddr_type_show(struct device *dev, struct device_attribute *a, char *buf)
{
	return dram_type < 0 ? dram_type : sysfs_emit(buf, "0x%x\n", dram_type);
}
static DEVICE_ATTR_RO(ddr_type);

static ssize_t ddr_id_show(struct device *dev, struct device_attribute *a, char *buf)
{
	return dram_id < 0 ? dram_id : sysfs_emit(buf, "0x%02x\n", dram_id);
}
static DEVICE_ATTR_RO(ddr_id);

static ssize_t ddr_vendor_show(struct device *dev, struct device_attribute *a, char *buf)
{
	return dram_id < 0 ? dram_id : sysfs_emit(buf, "%s\n", mi_vendor(dram_id));
}
static DEVICE_ATTR_RO(ddr_vendor);

struct mi_snapshot {
	u8 data[QUERY_DESC_MAX_SIZE];
	char model[128], rev[128];
	int gib;
	u16 id;
	u32 caps, version, state, saved_err, saved_uic_err;
	int nutrs, nutmrs;
};

enum mi_request { MI_HEALTH, MI_DEVICE, MI_SUMMARY, MI_HOST };

static int read_desc(struct ufs_hba *hba, enum desc_idn kind, u8 index,
		     u8 *buf, int minimum)
{
	int len = QUERY_DESC_MAX_SIZE;
	int ret;

	memset(buf, 0, len);
	ret = ufshcd_query_descriptor_retry(hba, UPIU_QUERY_OPCODE_READ_DESC,
					    kind, index, 0, buf, &len);
	if (ret)
		return ret < 0 ? ret : -EIO;
	return mi_header(buf, len, kind, minimum);
}

static int summary_string(struct ufs_hba *hba, u8 index, u8 *buf, char *out, size_t size)
{
	int ret;

	if (!index)
		return -ENODATA;
	ret = read_desc(hba, QUERY_DESC_IDN_STRING, index, buf, 4);
	if (ret)
		return ret;
	return mi_string(buf, buf[0], QUERY_DESC_IDN_STRING, out, size);
}

static int collect(struct ufs_hba *hba, enum mi_request what, struct mi_snapshot *s)
{
	u8 *buf = s->data;
	u8 model, rev;
	int ret;

	if (what == MI_HEALTH)
		return read_desc(hba, QUERY_DESC_IDN_HEALTH, 0, buf,
				 HEALTH_DESC_PARAM_LIFE_TIME_EST_B + 1);
	ret = read_desc(hba, QUERY_DESC_IDN_DEVICE, 0, buf, DEVICE_DESC_PARAM_MANF_ID + 2);
	if (ret)
		return ret;
	s->id = get_unaligned_be16(buf + DEVICE_DESC_PARAM_MANF_ID);
	if (what == MI_DEVICE)
		return 0;
	if (buf[0] <= DEVICE_DESC_PARAM_PRDCT_REV)
		return -ENODATA;
	model = buf[DEVICE_DESC_PARAM_PRDCT_NAME];
	rev = buf[DEVICE_DESC_PARAM_PRDCT_REV];
	ret = summary_string(hba, model, buf, s->model, sizeof(s->model));
	if (ret)
		return ret;
	ret = summary_string(hba, rev, buf, s->rev, sizeof(s->rev));
	if (ret)
		return ret;
	ret = read_desc(hba, QUERY_DESC_IDN_GEOMETRY, 0, buf, GEOMETRY_DESC_PARAM_DEV_CAP + 8);
	if (ret)
		return ret;
	s->gib = mi_capacity(get_unaligned_be64(buf + GEOMETRY_DESC_PARAM_DEV_CAP));
	return s->gib < 0 ? s->gib : 0;
}

/* No wait for a later probe. Pin the live binding and WLUN for one read. */
static int snapshot(enum mi_request what, struct mi_snapshot *s)
{
	struct device_node *np;
	struct platform_device *pdev;
	struct ufs_hba *hba;
	struct device *dev, *wlun = NULL;
	unsigned long flags;
	int ret = -EAGAIN;

	np = of_find_node_by_path("/soc/ufshci@112b0000");
	if (!np)
		return -ENODEV;
	pdev = of_find_device_by_node(np);
	of_node_put(np);
	if (!pdev)
		return -EAGAIN;
	dev = &pdev->dev;
	if (!device_trylock(dev))
		goto put;
	if (!device_is_bound(dev) || !dev->driver || strcmp(dev->driver->name, "ufshcd-mtk"))
		goto unlock;
	hba = dev_get_drvdata(dev);
	if (!hba || hba->dev != dev || down_trylock(&hba->host_sem))
		goto unlock;
	if (!ufshcd_is_user_access_allowed(hba))
		goto release;
	spin_lock_irqsave(hba->host->host_lock, flags);
	if (what == MI_HOST) {
		s->caps = hba->capabilities;
		s->version = hba->ufs_version;
		s->nutrs = hba->nutrs;
		s->nutmrs = hba->nutmrs;
		s->state = hba->ufshcd_state;
		s->saved_err = hba->saved_err;
		s->saved_uic_err = hba->saved_uic_err;
		ret = 0;
	} else if (hba->ufshcd_state == UFSHCD_STATE_OPERATIONAL &&
	       !IS_ERR_OR_NULL(hba->ufs_device_wlun)) {
		wlun = get_device(&hba->ufs_device_wlun->sdev_gendev);
	}
	spin_unlock_irqrestore(hba->host->host_lock, flags);
	if (wlun) {
		/* Never wake an idle storage device just to report statistics. */
		if (pm_runtime_get_if_active(wlun) > 0) {
			ret = collect(hba, what, s);
			pm_runtime_put(wlun);
		}
		put_device(wlun);
	}
release:
	up(&hba->host_sem);
unlock:
	device_unlock(dev);
put:
	put_device(dev);
	return ret;
}

static ssize_t dump_health_desc_show(struct device *dev, struct device_attribute *a, char *buf)
{
	static const char * const labels[] = {
		"bLength", "bDescriptorType", "bPreEOLInfo",
		"bDeviceLifeTimeEstA", "bDeviceLifeTimeEstB"
	};
	struct mi_snapshot s;
	int i, n = 0, ret = snapshot(MI_HEALTH, &s);

	if (ret)
		return ret;
	for (i = 0; i < ARRAY_SIZE(labels); i++)
		n += sysfs_emit_at(buf, n, "Device Descriptor[Byte offset 0x%x]: %s = 0x%x\n",
				   i, labels[i], s.data[i]);
	return n;
}
static DEVICE_ATTR_RO(dump_health_desc);

/* The serial field is an index only. Never request the serial string. */
static const struct {
	u8 offset;
	u8 width;
	const char *label;
} device_fields[] = {
	{ DEVICE_DESC_PARAM_LEN, 1, "bLength" },
	{ DEVICE_DESC_PARAM_TYPE, 1, "bDescriptorType" },
	{ DEVICE_DESC_PARAM_DEVICE_TYPE, 1, "bDevice" },
	{ DEVICE_DESC_PARAM_DEVICE_CLASS, 1, "bDeviceClass" },
	{ DEVICE_DESC_PARAM_DEVICE_SUB_CLASS, 1, "bDeviceSubClass" },
	{ DEVICE_DESC_PARAM_PRTCL, 1, "bProtocol" },
	{ DEVICE_DESC_PARAM_NUM_LU, 1, "bNumberLU" },
	{ DEVICE_DESC_PARAM_NUM_WLU, 1, "bNumberWLU" },
	{ DEVICE_DESC_PARAM_BOOT_ENBL, 1, "bBootEnable" },
	{ DEVICE_DESC_PARAM_DESC_ACCSS_ENBL, 1, "bDescrAccessEn" },
	{ DEVICE_DESC_PARAM_INIT_PWR_MODE, 1, "bInitPowerMode" },
	{ DEVICE_DESC_PARAM_HIGH_PR_LUN, 1, "bHighPriorityLUN" },
	{ DEVICE_DESC_PARAM_SEC_RMV_TYPE, 1, "bSecureRemovalType" },
	{ DEVICE_DESC_PARAM_SEC_LU, 1, "bSecurityLU" },
	{ DEVICE_DESC_PARAM_BKOP_TERM_LT, 1, "Reserved" },
	{ DEVICE_DESC_PARAM_ACTVE_ICC_LVL, 1, "bInitActiveICCLevel" },
	{ DEVICE_DESC_PARAM_SPEC_VER, 2, "wSpecVersion" },
	{ DEVICE_DESC_PARAM_MANF_DATE, 2, "wManufactureDate" },
	{ DEVICE_DESC_PARAM_MANF_NAME, 1, "iManufactureName" },
	{ DEVICE_DESC_PARAM_PRDCT_NAME, 1, "iProductName" },
	{ DEVICE_DESC_PARAM_SN, 1, "iSerialNumber" },
	{ DEVICE_DESC_PARAM_OEM_ID, 1, "iOemID" },
	{ DEVICE_DESC_PARAM_MANF_ID, 2, "wManufactureID" },
	{ DEVICE_DESC_PARAM_UD_OFFSET, 1, "bUD0BaseOffset" },
	{ DEVICE_DESC_PARAM_UD_LEN, 1, "bUDConfigPLength" },
	{ DEVICE_DESC_PARAM_RTT_CAP, 1, "bDeviceRTTCap" },
	{ DEVICE_DESC_PARAM_FRQ_RTC, 2, "wPeriodicRTCUpdate" },
	{ DEVICE_DESC_PARAM_UFS_FEAT, 1, "bUFSFeaturesSupport" },
	{ DEVICE_DESC_PARAM_FFU_TMT, 1, "bFFUTimeout" },
	{ DEVICE_DESC_PARAM_Q_DPTH, 1, "bQueueDepth" },
	{ DEVICE_DESC_PARAM_DEV_VER, 2, "wDeviceVersion" },
	{ DEVICE_DESC_PARAM_NUM_SEC_WPA, 1, "bNumSecureWpArea" },
	{ DEVICE_DESC_PARAM_PSA_MAX_DATA, 4, "dPSAMaxDataSize" },
	{ DEVICE_DESC_PARAM_PSA_TMT, 1, "bPSAStateTimeout" },
	{ DEVICE_DESC_PARAM_PRDCT_REV, 1, "iProductRevisionLevel" },
};

static ssize_t dump_device_desc_show(struct device *dev, struct device_attribute *a, char *buf)
{
	struct mi_snapshot s;
	int i, n = 0, ret = snapshot(MI_DEVICE, &s);

	if (ret)
		return ret;
	for (i = 0; i < ARRAY_SIZE(device_fields); i++) {
		u32 value;
		int off = device_fields[i].offset;

		ret = mi_field(s.data, s.data[0], off, device_fields[i].width, &value);
		if (ret == -ENODATA)
			break;
		if (ret)
			return ret;
		n += sysfs_emit_at(buf, n, "Device Descriptor[Byte offset 0x%x]: %s = 0x%x\n",
				   off, device_fields[i].label, value);
	}
	return n;
}
static DEVICE_ATTR_RO(dump_device_desc);

static ssize_t show_hba_show(struct device *dev, struct device_attribute *a, char *buf)
{
	struct mi_snapshot s;
	int ret = snapshot(MI_HOST, &s);

	if (ret)
		return ret;
	return sysfs_emit(buf, "hba->capabilities = 0x%x\nhba->nutrs = %d\n"
			  "hba->nutmrs = %d\nhba->ufs_version = 0x%x\n"
			  "hba->ufshcd_state = 0x%x\nhba->saved_err = 0x%x\n"
			  "hba->saved_uic_err = 0x%x\n", s.caps, s.nutrs, s.nutmrs,
			  s.version, s.state, s.saved_err, s.saved_uic_err);
}
static DEVICE_ATTR_RO(show_hba);

static int mv_show(struct seq_file *m, void *v)
{
	struct mi_snapshot s;

	if (dram_id < 0 || dram_size < 0)
		seq_puts(m, "mi memory dram info not ready!\n");
	else
		seq_printf(m, "D: 0x%02x %d\n", dram_id, dram_size);
	if (snapshot(MI_SUMMARY, &s))
		seq_puts(m, "mi memory ufs info not ready!\n");
	else
		seq_printf(m, "U: 0x%04x %d %s %s\n", s.id, s.gib, s.model, s.rev);
	return 0;
}

static struct attribute *ddr_attrs[] = {
	&dev_attr_ddr_size.attr, &dev_attr_ddr_type.attr, &dev_attr_ddr_id.attr,
	&dev_attr_ddr_vendor.attr, NULL
};
static struct attribute *ufs_attrs[] = {
	&dev_attr_dump_health_desc.attr, &dev_attr_dump_device_desc.attr,
	&dev_attr_show_hba.attr, NULL
};
static const struct attribute_group ddr_group = { .name = "ddr", .attrs = ddr_attrs };
static const struct attribute_group ufs_group = { .name = "ufshcd0", .attrs = ufs_attrs };
static const struct attribute_group *groups[] = { &ddr_group, &ufs_group, NULL };

static int __init mi_memory_init(void)
{
	int err;

	read_dram();
	mi_class = class_create("mi_memory");
	if (IS_ERR(mi_class))
		return PTR_ERR(mi_class);
	mi_dev = device_create_with_groups(mi_class, NULL, 0, NULL, groups, "mi_memory_device");
	if (IS_ERR(mi_dev)) {
		err = PTR_ERR(mi_dev);
		goto destroy;
	}
	mv = proc_create_single("mv", 0444, NULL, mv_show);
	if (mv)
		return 0;
	device_unregister(mi_dev);
	err = -ENOMEM;
destroy:
	class_destroy(mi_class);
	return err;
}

static void __exit mi_memory_exit(void)
{
	proc_remove(mv);
	device_unregister(mi_dev);
	class_destroy(mi_class);
}
module_init(mi_memory_init);
module_exit(mi_memory_exit);
MODULE_LICENSE("GPL");
MODULE_DESCRIPTION("Malachite read-only DRAM and standard UFS descriptors");
