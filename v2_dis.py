#!/usr/bin/env python3
"""v2_dis.py - inspect and disassemble decrypted DJI Goggles V2 (Pigeon P1) CEVA-XC4500 images.

Decrypted V2 DSP images (e.g. cp_X450*.bin, cp_X451*.bin, dsp_X45*.bin) store contiguous blocks
prefixed by a 32-byte little-endian header: <mem_type u32, byte_size u32, dsp_addr u32, 5*u32 zero>.
mem_type 1 = program memory, 2 = data memory; a zero header terminates the image.

usage:
  python3 v2_dis.py IMAGE.bin --list
  python3 v2_dis.py IMAGE.bin --addr 0x0 --length 0x100 [--all]
  python3 v2_dis.py IMAGE.bin --stats
  python3 v2_dis.py IMAGE.bin --find-cpm
"""
import argparse
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cevax


MEM_NAMES = {1: "prog", 2: "data"}


def parse_blocks(buf):
    """Yield (mem_type, dsp_addr, payload_bytes) tuples from a V2 DSP container buffer."""
    off = 0
    n = len(buf)
    while off + 32 <= n:
        mt, size, addr = struct.unpack_from("<3I", buf, off)
        if mt == 0 and size == 0:
            return
        if off + 32 + size > n:
            raise ValueError(
                "truncated block at offset 0x%x (mt=%d addr=0x%x size=%d, file=%d)"
                % (off, mt, addr, size, n)
            )
        yield mt, addr, buf[off + 32 : off + 32 + size]
        off += 32 + size


def merge_regions(buf, mem_type=None):
    """Merge contiguous blocks of the same mem_type into [(mem_type, base_addr, bytes), ...]."""
    merged = []
    for mt, addr, data in parse_blocks(buf):
        if mem_type is not None and mt != mem_type:
            continue
        if merged and merged[-1][0] == mt and merged[-1][1] + len(merged[-1][2]) == addr:
            merged[-1][2].extend(data)
        else:
            merged.append([mt, addr, bytearray(data)])
    return [(mt, base, bytes(data)) for mt, base, data in merged]


def disassemble_region(base, data, addr=None, length=None, show_nops=False):
    """Disassemble a slice of a program region, aligning start down to a 16-byte fetch line."""
    if addr is None:
        addr = base
    if addr < base or addr >= base + len(data):
        raise ValueError("address 0x%x outside region 0x%x..0x%x" % (addr, base, base + len(data)))
    rel = addr - base
    aligned_rel = rel & ~0xF
    slice_bytes = data[aligned_rel:]
    if length is not None:
        end_rel = (rel - aligned_rel) + length
        end_rel = (end_rel + 15) & ~0xF
        slice_bytes = slice_bytes[:end_rel]
    ncells = len(slice_bytes) // 2
    cells = list(struct.unpack("<%dH" % ncells, slice_bytes[: ncells * 2]))
    return cevax.disassemble(cells, base=base + aligned_rel, show_nops=show_nops)


def find_region(regions, addr):
    for mt, base, data in regions:
        if mt == 1 and base <= addr < base + len(data):
            return base, data
    return None


def main(argv=None):
    ap = argparse.ArgumentParser(description="Inspect and disassemble DJI V2 XC4500 block images")
    ap.add_argument("image", help="Path to decrypted V2 DSP image (e.g. cp_X451a.bin)")
    ap.add_argument("--list", action="store_true", help="List merged program and data regions")
    ap.add_argument("--addr", default=None, help="Program address (hex or dec) to disassemble")
    ap.add_argument("--length", default="0x100", help="Number of bytes to disassemble (default 0x100)")
    ap.add_argument("--all", action="store_true", help="Include NOP-only lines")
    ap.add_argument("--stats", action="store_true", help="Print decode coverage per program region")
    ap.add_argument("--find-cpm", action="store_true", help="List all CPM in/out instructions with context")
    args = ap.parse_args(argv)

    buf = open(args.image, "rb").read()
    regions = merge_regions(buf)
    prog_regions = [(b, d) for mt, b, d in regions if mt == 1]

    if args.list or (not args.addr and not args.stats and not args.find_cpm):
        for mt, base, data in regions:
            kind = MEM_NAMES.get(mt, "type%d" % mt)
            print("%-4s  0x%08X..0x%08X  (%7d bytes)" % (kind, base, base + len(data), len(data)))
        if not args.addr and not args.stats and not args.find_cpm:
            return 0

    if args.stats:
        for base, data in prog_regions:
            dis = disassemble_region(base, data, addr=base, length=len(data), show_nops=False)
            total = len(dis)
            known = sum(1 for _, _, txt in dis if not txt.startswith(".cells"))
            pct = (100.0 * known / total) if total else 0.0
            print("0x%08X (%6d B): %5d / %5d decoded (%5.1f%%)" % (base, len(data), known, total, pct))

    if args.find_cpm:
        for base, data in prog_regions:
            dis = disassemble_region(base, data, addr=base, length=len(data), show_nops=False)
            hits = [i for i, (_, _, txt) in enumerate(dis) if "cpm" in txt]
            print("=== region 0x%08X: %d cpm hits ===" % (base, len(hits)))
            for idx in hits:
                lo = max(0, idx - 2)
                hi = min(len(dis), idx + 2)
                for j in range(lo, hi):
                    a, _, t = dis[j]
                    mark = ">>" if j == idx else "  "
                    print("  %s %08X  %s" % (mark, a, t))
                print()

    if args.addr is not None:
        addr = int(args.addr, 0)
        length = int(args.length, 0)
        found = find_region(regions, addr)
        if found is None:
            ap.error("no program region contains address 0x%x" % addr)
        base, data = found
        for a, cs, txt in disassemble_region(base, data, addr=addr, length=length, show_nops=args.all):
            print("%08X  %-20s %s" % (a, " ".join("%04X" % c for c in cs), txt))

    return 0


if __name__ == "__main__":
    sys.exit(main())
