#!/usr/bin/env python3
"""v2_pack.py - assemble CEVA-XC4500 source into a DJI Goggles V2 block-container image.

Produces the 32-byte header container format parsed by v2_dis.py and the XC4500 #1
0x12C00000 self-loader:
  <mem_type u32, byte_size u32, dsp_addr u32, 5*u32 zero> + payload, zero-terminated.

usage:
  python3 v2_pack.py SOURCE.s -o OUT.bin [--base 0x0] [--layout line|pack] [--chunk 4096]
  python3 v2_pack.py SOURCE.s -o OUT.bin --data 0x70000:table.bin
"""
import argparse
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cevax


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


def main(argv=None):
    ap = argparse.ArgumentParser(description="Pack CEVA-XC4500 assembly into a DJI V2 block image")
    ap.add_argument("source", help="Assembly source file (.s)")
    ap.add_argument("-o", "--output", required=True, help="Output V2 container image path")
    ap.add_argument("--base", default="0", help="Program load address (default 0)")
    ap.add_argument("--layout", choices=["line", "pack"], default="line", help="Assembler layout")
    ap.add_argument("--chunk", type=int, default=4096, help="Max payload bytes per block (default 4096)")
    ap.add_argument("--allow-loop-tail", action="store_true", help="Allow non-NOP hardware loop tail")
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
    for spec in args.data:
        if ":" not in spec:
            ap.error("--data expects ADDR:FILE, got %r" % (spec,))
        addr_s, path = spec.split(":", 1)
        segments.append((2, int(addr_s, 0), open(path, "rb").read()))

    blob = pack_blocks(segments, chunk_size=args.chunk)
    open(args.output, "wb").write(blob)
    print(
        "wrote %d bytes to %s (prog 0x%08X: %d B, %d data block(s))"
        % (len(blob), args.output, base, len(code_bytes), len(args.data))
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
