#!/usr/bin/env python3
"""v2_pack.py - assemble CEVA-XC4500 source into a DJI Goggles V2 block-container image.

Produces the 32-byte header container format parsed by v2_dis.py and the XC4500 #1
0x12C00000 self-loader:
  <mem_type u32, byte_size u32, dsp_addr u32, 5*u32 zero> + payload, zero-terminated.

usage:
  python3 v2_pack.py SOURCE.s -o OUT.bin [--base 0x0] [--layout line|pack] [--chunk 4096]
  python3 v2_pack.py SOURCE.s -o OUT.bin --raw-packets 0x1000:kernel.packets --data 0x72000:table.le32
"""
import argparse
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cevax
from cevax.codec import NOP


def pack_blocks(segments, chunk_size=4096):
    """Pack [(mem_type, base_addr, bytes), ...] into a V2 block-container byte string."""
    if chunk_size <= 0 or chunk_size % 16 != 0:
        raise ValueError("chunk_size must be a positive multiple of 16")
    out = bytearray()
    for mem_type, base_addr, payload in segments:
        off = 0
        n = len(payload)
        while off < n:
            part = payload[off : off + chunk_size]
            out.extend(struct.pack("<8I", mem_type, len(part), base_addr + off, 0, 0, 0, 0, 0))
            out.extend(part)
            off += len(part)
    out.extend(struct.pack("<8I", 0, 0, 0, 0, 0, 0, 0, 0))
    return bytes(out)


def assemble_to_bytes(source_text, layout="line", base=0, allow_loop_tail=False):
    prog = cevax.assemble(source_text, layout=layout, base=base)
    if prog.loop_problems and not allow_loop_tail:
        raise ValueError("loop tail rule violated: %s" % (prog.loop_problems,))
    cells = cevax.image(prog)
    return struct.pack("<%dH" % len(cells), *cells), prog


def logical_packets_to_mem_bytes(raw_be_bytes):
    """Convert big-endian execution-order 16-bit cells into 16-byte line-reversed LE memory bytes."""
    if len(raw_be_bytes) % 2 != 0:
        raise ValueError("raw packets byte length must be even, got %d" % len(raw_be_bytes))
    logical_cells = list(struct.unpack(">%dH" % (len(raw_be_bytes) // 2), raw_be_bytes))
    padded_bytes = (len(raw_be_bytes) + 15) & ~0xF
    mem = [NOP] * (padded_bytes // 2)
    for i, cell in enumerate(logical_cells):
        mem[cevax.lmap(i * 2) // 2] = cell
    return struct.pack("<%dH" % len(mem), *mem)


def _parse_addr_file(spec, flag_name):
    if ":" not in spec:
        raise ValueError("%s expects ADDR:FILE, got %r" % (flag_name, spec))
    addr_s, path = spec.split(":", 1)
    return int(addr_s, 0), path


def main(argv=None):
    ap = argparse.ArgumentParser(description="Pack CEVA-XC4500 assembly into a DJI V2 block image")
    ap.add_argument("source", help="Assembly source file (.s)")
    ap.add_argument("-o", "--output", required=True, help="Output V2 container image path")
    ap.add_argument("--base", default="0", help="Program load address (default 0)")
    ap.add_argument("--layout", choices=["line", "pack"], default="line", help="Assembler layout")
    ap.add_argument("--chunk", type=int, default=4096, help="Max payload bytes per block (default 4096)")
    ap.add_argument("--allow-loop-tail", action="store_true", help="Allow non-NOP hardware loop tail")
    ap.add_argument(
        "--raw-packets",
        action="append",
        default=[],
        metavar="ADDR:FILE",
        help="Optional pre-assembled BE execution-order .packets blob (mem_type=1, 16-byte aligned ADDR)",
    )
    ap.add_argument(
        "--data",
        action="append",
        default=[],
        metavar="ADDR:FILE",
        help="Optional data block (mem_type=2) to append (repeatable)",
    )
    args = ap.parse_args(argv)

    base = int(args.base, 0)
    src = open(args.source, "r", encoding="utf-8").read()
    code_bytes, _ = assemble_to_bytes(src, layout=args.layout, base=base, allow_loop_tail=args.allow_loop_tail)

    segments = [(1, base, code_bytes)]
    for spec in args.raw_packets:
        try:
            addr, path = _parse_addr_file(spec, "--raw-packets")
        except ValueError as e:
            ap.error(str(e))
        if addr % 16 != 0:
            ap.error("--raw-packets ADDR must be 16-byte aligned, got 0x%x" % addr)
        mem_bytes = logical_packets_to_mem_bytes(open(path, "rb").read())
        segments.append((1, addr, mem_bytes))

    for spec in args.data:
        try:
            addr, path = _parse_addr_file(spec, "--data")
        except ValueError as e:
            ap.error(str(e))
        segments.append((2, addr, open(path, "rb").read()))

    blob = pack_blocks(segments, chunk_size=args.chunk)
    open(args.output, "wb").write(blob)
    print(
        "wrote %d bytes to %s (prog 0x%08X: %d B, %d raw-packet block(s), %d data block(s))"
        % (len(blob), args.output, base, len(code_bytes), len(args.raw_packets), len(args.data))
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
