# N3 G3 DSP SDK: assembler, disassembler and notes for the DSP in DJI Goggles N3

An unofficial, community toolkit for the CEVA-X family DSP core inside the S2 radio chip of the DJI Goggles N3
(the same core, memory map, and CPM DMA interface are also present and verified on DJI Goggles 3).
It contains:

* **`cevasm.py`**, an assembler: source text to a program image (raw binary, hex, or a listing).
* **`cevadis.py`**, a disassembler: a program image back to source text.
* **`cevax/`**, the Python package both tools use. It has an encoder and decoder for single instructions, the
  program-memory layout rules, and a timing-checked simulator for scalar code.
* **`examples/`**: 35 small programs, each with the result it produced on real hardware.
* **`docs/`**: the instruction set, the pitfalls, the vector units and the core's registers, as far as they are known.

Everything here was worked out independently, by running small programs on the core and checking the results.
No CEVA or DJI code, documentation or firmware is included.

## Requirements

Python 3.8 or newer, standard library only.

## Quick start

```sh
python cevasm.py examples/03_loop.s --list            # assemble and print a listing
python cevasm.py examples/03_loop.s -o loop.bin       # write the image (16-bit little-endian cells, memory order)
python cevadis.py loop.bin                            # disassemble it again
python cevasm.py -e "SC.mov #0x40,r5; S.mov #0x7,a1; LS0.st{dw} a1,(r5)+; halt" --list
python tests/test_sdk.py                              # self-test: assemble every example, disassemble, compare
```

Listing output: the address in execution order, the cells in execution order, then the text.

```
00000008  F800 0000 B3B4 0805  SC.mov #0x40,r5
00000018  F800 0000 8DEC 1100  S.mov #0x0,a1
0000004E  3CA0                 nop
0000006C  9E80 089F            SQ.mov a2,lci0
```

From Python:

```python
import cevax
cevax.encode("M0.add a1,a3,a1")                 # [0x89E6, 0x4131]  (cells in execution order)
cevax.decode([0x89E6, 0x4131])                  # ('M0.add a1,a3,a1', 2)
prog = cevax.assemble(open("examples/10_sum.s").read(), layout="line")
image = cevax.image(prog)                       # memory-order cells
for addr, cells, text in cevax.disassemble(image): print(hex(addr), text)
```

## The two things to know first

1. **Line reversal.** Program memory is read in 16-byte lines of 8 cells. Each line executes from its
   **highest-address cell down**. The tools handle this for you. When you read a raw memory dump, though, an
   instruction's opcode cell sits above its operand cells. See [docs/ISA.md](docs/ISA.md).
2. **No interlocks.** Reading a result too early silently returns the **old** value. Give results time with NOPs:
   see the latency tables in [docs/PITFALLS.md](docs/PITFALLS.md). `cevax/sim.py` checks scalar code for this.

## Documentation

| file | contents |
|---|---|
| [docs/ISA.md](docs/ISA.md) | execution model, registers, instruction reference with encodings |
| [docs/PITFALLS.md](docs/PITFALLS.md) | store saturation, latencies, hardware-loop rules, packets: what goes wrong and why |
| [docs/VECTOR.md](docs/VECTOR.md) | the two vector units: loads, stores, arithmetic, complex multiply, latencies |
| [docs/CORE.md](docs/CORE.md) | memories, the DMA engines, interrupts, core registers |
| [docs/ASSEMBLER.md](docs/ASSEMBLER.md) | source syntax, layouts, the tools' options, what the encoder covers, the simulator |
| [docs/PIGEON_V2.md](docs/PIGEON_V2.md) | **V2 fork:** DJI Goggles V2 (Pigeon P1) XC4500 memory map, verified CPM DMA registers, safety notes |

## DJI Goggles V2 (Pigeon P1) fork additions

This fork adapts the toolkit for the two **CEVA-XC4500** cores inside the DJI Goggles V2 Pigeon (P1) SoC
(the third DSP, X1643, uses a different encoding and is out of scope):

* **`docs/PIGEON_V2.md`**: Pigeon P1 DSP memory map, verified Program/Data DMA `cpm` registers (`0x08..0x24`),
  vector prologue, boot/self-loader flow, and V2 hardware safety notes.
* **`v2_dis.py`**: inspects and disassembles decrypted V2 DSP block-container images (`cp_X450*.bin`,
  `cp_X451*.bin`, `dsp_X45*.bin`) directly without manual extraction.
* **`v2_pack.py`** and **`examples/v2_pigeon/`**: assemble `.s` programs into V2's 32-byte block-container format:

```sh
python3 v2_dis.py path/to/cp_X451a.bin --list
python3 v2_dis.py path/to/cp_X451a.bin --addr 0x0 --length 0x100
python3 v2_pack.py examples/v2_pigeon/01_dma_marker.s -o /tmp/v2_marker.bin
python3 tests/test_v2_dis.py
```

## Status and limits

* The encoder covers the scalar instructions in [docs/ASSEMBLER.md](docs/ASSEMBLER.md), the main vector loads, stores
  and ALU operations, and a set of exact vector encodings that ran on the hardware. For anything else, write cells
  directly with `.cells` (execution order) or `.mem` (memory order).
* The disassembler prints `.cells XXXX` for cells it does not know.
* Getting code onto the DSP is outside the scope of this SDK. You need your own way to load a program into the core's
  program memory and to start it.
* Results in the docs are marked as checked on the device or not. Anything unmarked is a best reading of the
  evidence. Corrections are welcome.

## License

GNU Affero General Public License v3.0: see [LICENSE](LICENSE).

## Disclaimer

This is an independent project. It is not affiliated with, endorsed by or supported by CEVA, Inc. or SZ DJI
Technology Co., Ltd. CEVA, CEVA-X and DJI are trademarks of their respective owners and are used here only to
describe what the tools are for. Running your own code on your device may void its warranty and may damage it; you
do so at your own risk. The software is provided as is, without warranty of any kind.
