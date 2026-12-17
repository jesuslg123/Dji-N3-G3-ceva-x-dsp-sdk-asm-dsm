#!/usr/bin/env python3
"""Self-tests for v2_dis.py, v2_pack.py, and V2 Pigeon examples."""
import os
import struct
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import cevax
import v2_dis
import v2_pack


def test_roundtrip_pack_and_dis():
    src = "\n".join([
        "SC.mov #0x40,r5",
        "S.mov #0x7,a1",
        "LS0.st{dw} a1,(r5)+",
        "SQ.ret",
    ])
    code_bytes, _ = v2_pack.assemble_to_bytes(src, layout="line", base=0x12C00000)
    container = v2_pack.pack_blocks(
        [(1, 0x12C00000, code_bytes), (2, 0x00000000, b"\x00" * 32)],
        chunk_size=32,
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


def test_v2_dma_marker_example():
    path = os.path.join(ROOT, "examples", "v2_pigeon", "01_dma_marker.s")
    src = open(path, "r", encoding="utf-8").read()
    code_bytes, prog = v2_pack.assemble_to_bytes(src, layout="line", base=0x0)
    assert not prog.loop_problems
    container = v2_pack.pack_blocks([(1, 0x0, code_bytes)])
    regions = v2_dis.merge_regions(container)
    assert len(regions) == 1 and regions[0][0] == 1 and regions[0][1] == 0x0

    dis = v2_dis.disassemble_region(0x0, regions[0][2], addr=0x0, length=len(code_bytes))
    texts = [t for _, _, t in dis]
    assert "S.mov #0x1B,modg" in texts, texts
    assert "SC.mov #0xB6DA000,g1" in texts or "SC.mov #0x0B6DA000,g1" in texts, texts
    assert "SC.out{dw,cpm} g1,(r1)" in texts, texts
    assert "SC.in{dw,cpm} (r1),g1" in texts, texts
    assert "SC.tsts{bit} g1,#0x1D,prs0" in texts, texts
    assert not any(t.startswith(".cells") for t in texts), texts


if __name__ == "__main__":
    test_roundtrip_pack_and_dis()
    test_v2_dma_marker_example()
    print("v2_dis + v2_pack + examples OK")
