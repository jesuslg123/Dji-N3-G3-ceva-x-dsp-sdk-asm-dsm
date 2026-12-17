#!/usr/bin/env python3
"""Self-test for v2_dis.py using synthetic V2 block-container images."""
import os
import struct
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import cevax
import v2_dis


def make_block(mem_type, addr, payload):
    hdr = struct.pack("<8I", mem_type, len(payload), addr, 0, 0, 0, 0, 0)
    return hdr + payload


def test_roundtrip():
    src = "\n".join([
        "SC.mov #0x40,r5",
        "S.mov #0x7,a1",
        "LS0.st{dw} a1,(r5)+",
        "SQ.ret",
    ])
    prog = cevax.assemble(src, layout="line", base=0x12C00000)
    cells = cevax.image(prog)
    code_bytes = struct.pack("<%dH" % len(cells), *cells)
    half = (len(code_bytes) // 2) & ~0xF
    assert half > 0

    # Split program across two contiguous blocks plus a data block and zero terminator.
    container = (
        make_block(1, 0x12C00000, code_bytes[:half])
        + make_block(1, 0x12C00000 + half, code_bytes[half:])
        + make_block(2, 0x00000000, b"\x00" * 32)
        + struct.pack("<8I", 0, 0, 0, 0, 0, 0, 0, 0)
    )

    regions = v2_dis.merge_regions(container)
    assert len(regions) == 2, regions
    assert regions[0][0] == 1 and regions[0][1] == 0x12C00000 and len(regions[0][2]) == len(code_bytes)
    assert regions[1][0] == 2 and regions[1][1] == 0x0 and len(regions[1][2]) == 32

    dis = v2_dis.disassemble_region(regions[0][1], regions[0][2], addr=0x12C00000, length=len(code_bytes))
    texts = [t for _, _, t in dis]
    assert "SC.mov #0x40,r5" in texts, texts
    assert "S.mov #0x7,a1" in texts, texts
    assert "LS0.st{dw} a1,(r5)+" in texts, texts
    assert "SQ.ret" in texts, texts
    print("v2_dis roundtrip OK")


if __name__ == "__main__":
    test_roundtrip()
