/* SPDX-License-Identifier: GPL-2.0-only */
#ifndef MALACHITE_MI_FORMAT_H
#define MALACHITE_MI_FORMAT_H

/* Shared bounded decoders for the driver and the offline tests. */
static int mi_header(const u8 *d, int received, u8 kind, int need)
{
	if (received < 2 || received > 255 || d[1] != kind ||
	    d[0] < need || d[0] > received)
		return -EPROTO;
	return 0;
}

/* Read an unsigned descriptor field without alignment assumptions. */
static int mi_field(const u8 *data, int len, int offset, int width, u32 *value)
{
	int i;
	u32 v = 0;

	if (offset < 0 || (width != 1 && width != 2 && width != 4))
		return -EINVAL;
	if (len < width || offset > len - width)
		return -ENODATA;
	for (i = 0; i < width; i++)
		v = (v << 8) | data[offset + i];
	*value = v;
	return 0;
}

static int mi_string(const u8 *d, int received, u8 kind, char *dst, size_t size)
{
	int i, n;

	if (mi_header(d, received, kind, 4) || (d[0] & 1))
		return -EPROTO;
	n = (d[0] - 2) / 2;
	if (n >= size)
		return -EOVERFLOW;
	for (i = 0; i < n; i++) {
		u8 high = d[2 + 2*i], low = d[3 + 2*i];

		dst[i] = high || low < 32 || low > 126 ? '?' : low;
	}
	while (n && dst[n-1] == ' ')
		n--;
	dst[n] = 0;
	return n ? 0 : -ENODATA;
}

static int mi_capacity(u64 sectors)
{
	/* One GiB has 2^21 512-byte sectors. Avoid overflowing a byte count. */
	int gib;

	if (!sectors)
		return -ENODATA;
	for (gib = 8; gib <= 4096; gib *= 2)
		if (sectors <= ((u64)gib << 21))
			return gib;
	return -ERANGE;
}

static int mi_ranks(const u32 *ranks, int count)
{
	u64 units = 0;
	int i;

	if (count < 1 || count > 8)
		return -EINVAL;
	for (i = 0; i < count; i++) {
		if (!ranks[i] || ranks[i] > 1024)
			return -ERANGE;
		units += ranks[i];
	}
	if (units % 8)
		return -ERANGE;
	return units / 8;
}

static const char *mi_vendor(u8 id)
{
	switch (id) {
	case 0x01: return "SAMSUNG";
	case 0x03: return "ELPIDA";
	case 0x05: return "NANYA";
	case 0x06: return "SKHYNIX";
	case 0x0e: return "INTEL";
	case 0x13: return "CXMT";
	case 0xff: return "MICRON";
	default: return "UNKNOWN";
	}
}
#endif
