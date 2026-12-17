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


def test_raw_packets_embed():
    # Big-endian execution-order cells: LS0.push lr (5C90), LS0.pop lr (5C10), SQ.ret (3C1F)
    raw = bytes.fromhex("5C905C103C1F")
    mem_bytes = v2_pack.logical_packets_to_mem_bytes(raw)
    assert len(mem_bytes) == 16
    container = v2_pack.pack_blocks([(1, 0x1000, mem_bytes)])
    regions = v2_dis.merge_regions(container)
    assert len(regions) == 1 and regions[0][1] == 0x1000
    dis = v2_dis.disassemble_region(0x1000, regions[0][2], addr=0x1000, length=16)
    texts = [t for _, _, t in dis]
    assert texts == ["LS0.push lr", "LS0.pop lr", "SQ.ret"], texts


def test_v2_examples():
    for fname, must_have in [
        (
            "01_dma_marker.s",
            ["S.mov #0x1B,modg", "SC.out{dw,cpm} g1,(r1)", "SC.in{dw,cpm} (r1),g1", "SC.tsts{bit} g1,#0x1D,prs0"],
        ),
        (
            "02_iq_dma_loop.s",
            [
                "SC.lbf #0x1,vux",
                "SC.lbf #0x0C,stride0",
                "SC.lbf #0x0,stride1",
                "VB.vlbf #0xF,vsatmod",
                "SC.out{dw,cpm} g1,(r1)",
                "SC.in{dw,cpm} (r1),g1",
            ],
        ),
        (
            "03_fm_chunk_runner.s",
            [
                "SC.lbf #0x1,vux",
                "SC.mov #0x70000,r0",
                "SC.mov #0x72000,r1",
                "SC.mov #0x71060,r2",
                "SC.mov #0x71000,r3",
                "SC.mov #0x71400,r4",
                "SC.mov #0x71500,r5",
                "SC.mov #0x71600,r6",
                "SC.mov #0x71700,r7",
                "SQ.call{t} 0x1000",
            ],
        ),
        (
            "04_vring_slot_producer.s",
            [
                "S.mov #0x1B,modg",
                "SC.lbf #0x1,vux",
                "S.mov #0x5652494E,a0",
                "S.mov #0x753000,a0",
                "SQ.call{t} 0x1000",
                "SC.out{dw,cpm} g1,(r1)",
                "SC.in{dw,cpm} (r1),g1",
            ],
        ),
    ]:
        path = os.path.join(ROOT, "examples", "v2_pigeon", fname)
        src = open(path, "r", encoding="utf-8").read()
        code_bytes, prog = v2_pack.assemble_to_bytes(src, layout="line", base=0x0)
        assert not prog.loop_problems, (fname, prog.loop_problems)
        container = v2_pack.pack_blocks([(1, 0x0, code_bytes)])
        regions = v2_dis.merge_regions(container)
        dis = v2_dis.disassemble_region(0x0, regions[0][2], addr=0x0, length=len(code_bytes))
        texts = [t for _, _, t in dis]
        for expected in must_have:
            assert expected in texts, (fname, expected, texts)
        assert not any(t.startswith(".cells") for t in texts), (fname, texts)
        if fname in ("03_fm_chunk_runner.s", "04_vring_slot_producer.s"):
            assert len(code_bytes) <= 0x1000, (fname, hex(len(code_bytes)))


def test_04_init_sim_latencies():
    from cevax.sim import X

    path = os.path.join(ROOT, "examples", "v2_pigeon", "04_vring_slot_producer.s")
    lines = open(path, "r", encoding="utf-8").read().splitlines()
    start = next(i for i, l in enumerate(lines) if "SC.mov #0x71000,r5" in l)
    stop = next(i for i, l in enumerate(lines) if "// Publish initial header" in l)
    init_lines = ["S.mov #0x1B,modg"] + lines[start:stop] + ["halt"]

    mem = {}
    # Pre-fill target areas with sentinel to prove loops actually write every word.
    for addr in range(0x71000, 0x71060, 4):
        mem[addr] = 0xDEADBEEF
    for addr in range(0x71500, 0x715A0, 4):
        mem[addr] = 0xDEADBEEF

    X(mem).run(init_lines, layout="line")

    assert all(mem[0x71000 + 4 * i] == 1 for i in range(8)), [mem[0x71000 + 4 * i] for i in range(8)]
    assert all(mem[0x71020 + 4 * i] == 0 for i in range(16))
    assert all(mem[0x71500 + 4 * i] == 0 for i in range(40))
    assert mem[0x70E00] == 0x5652494E  # magic "VRIN"
    assert mem[0x70E04] == 1           # version
    assert mem[0x70E08] == 7680000     # fs_hz
    assert mem[0x70E0C] == 0x00400000  # data_bytes
    assert mem[0x70E10] == 0           # write_pos
    assert mem[0x70E14] == 0           # heartbeat
    assert mem[0x70E18] == 0           # stop_req
    assert mem[0x70E1C] == 1           # state = running


if __name__ == "__main__":
    test_roundtrip_pack_and_dis()
    test_raw_packets_embed()
    test_v2_examples()
    test_04_init_sim_latencies()
    print("v2_dis + v2_pack + raw_packets + examples + sim OK")
