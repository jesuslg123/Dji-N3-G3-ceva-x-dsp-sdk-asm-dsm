# DJI Goggles V2 (Pigeon P1 SoC) — XC4500 notes

Notes for adapting this CEVA-X toolkit to the **CEVA-XC4500** DSP cores inside the Pigeon (P1) SoC of the
**DJI Goggles V2**. No DJI binaries, firmware dumps, or disassembly listings are included.

Claim tags: **[C]** confirmed (hardware or binary check), **[I]** inferred, **[S]** assumed, **[?]** unknown.

## 1. DSP cores in Pigeon (P1)

Pigeon (P1) contains three CEVA DSP cores alongside the Linux Cortex-A7 and the radio RTOS (`rta7`):

| Core | Role | DTCM (physical) | Size | ISA compatibility | Runtime activity (V2 silent RX) |
|---|---|---|---|---|---|
| X1643 | RF / AGC control [I] | `0xF8000000` | 64 KiB | **Different encoding** — not supported by this toolkit [C, binary] | Lightly active [C, hardware] |
| XC4500 #0 | Sync, FFT, demod [I] | `0xF8800000` | 512 KiB | **Same CEVA-XC4500 ISA** as N3/G3 [C, binary] | Busy in both normal and silent RX modes [C, hardware] |
| XC4500 #1 | Secondary baseband [I] | `0xF9000000` | 512 KiB | **Same CEVA-XC4500 ISA** as N3/G3 [C, binary] | Only one DTCM word (`0xF900CE2C`, 1 kHz ms tick) changes in silent RX [C, hardware] |

**Target candidate [I]:** XC4500 #1 is the primary offload candidate for user DSP workloads when the digital
link is inactive.

## 2. ISA & CPM DMA verification on V2

Disassembling V2's XC4500 #1 image (`cp_X451a.bin`, decrypted offline) with `cevadis.py` confirmed **[C, binary]**:

- **Byte order & line reversal:** identical 16-byte fetch-line reversal (8 × 16-bit cells executing from highest
  to lowest address within each line).
- **Vector table at P `0x000`:** reset branch at `0x000` (`SQ.brr{t,ext}` into DDR code `0x11E0371E`), secondary
  entry at `0x008` (`0x2D0`), handlers at `0x040`, `0x060`, `0x080`, `0x140`, `0x180`, `0x200`, `0x240`, `0x280`.
- **Program DMA (`cpm 0x08 / 0x0C / 0x10`) — identical to N3/G3 (`docs/CORE.md`):**
  - `cpm 0x08`: external source address (DDR)
  - `cpm 0x0C`: internal PTCM destination address
  - `cpm 0x10`: transfer size (starts copy); bit 29 (`#0x1D`) polled as busy (`SC.tsts{bit} g1,#0x1D,prs0`)
  - Verified in the `0x12C00000` overlay/loader stub (`0x12C002A4..0x12C002DE`).
- **Data DMA (`cpm 0x1C / 0x20 / 0x24`) — identical to N3/G3 (`docs/CORE.md`):**
  - `cpm 0x1C`: external address (DDR / radio SRAM)
  - `cpm 0x20`: internal DTCM address
  - `cpm 0x24`: control | size (starts transfer); bit 29 (`#0x1D`) polled as busy
  - Verified in the `0x11E00000` DDR code region (`0x11E036BA..0x11E0371C`).
- **Additional `cpm` offsets observed in PTCM [C, binary]:** `0x00`, `0x10`, `0x80`, `0x214`, `0x7F0` (exact
  functions on Pigeon P1 not yet mapped **[?]**).

## 3. Memory map (Pigeon P1)

| Region | Physical / DSP address | Notes |
|---|---|---|
| XC4500 #1 PTCM | `0x00000000..0x00016D80` (DSP view) / `0xF9200000` (R7 MMU view) | **DO NOT read from Linux A7** (reboots goggles) [C, hardware] |
| XC4500 #0 PTCM | `0xF8A00000` (R7 MMU view) | Treat as unsafe to read from Linux A7 [I] |
| XC4500 #1 DTCM | `0x00000000..0x0007FFFF` (DSP view) / `0xF9000000` (A7/R7) | 512 KiB; safe to read from A7 via `/dev/fmem` [C, hardware] |
| XC4500 #1 DDR code | `0x11E00000..0x11E048C0` | Executed over the external bus (init/reset/Data DMA helpers) [C, binary] |
| XC4500 #1 boot/overlay stub | `0x12C00000..0x12C003A0` | Reads 32-byte section headers at `0x12C04000`, copies to PTCM via Program DMA, jumps to `0x2D0` [C, binary / I] |
| Radio IQ ring (SRAM) | `0xFAD76780` | DSPs see SRAM and DDR at physical addresses [C, binary]; **do not read at or past `0xFAF00000` from Linux** [C, hardware] |
| Candidate Non-Secure DDR window | `0x0B6DA000` (5 MiB) | Readable from Linux [C, hardware]; runtime ownership by RTOS/DSP still **[?]** |

## 4. Safety & code-loading status on V2

- **Safe addresses:** Reading `0x10420000` (TZASC), radio SRAM `>= 0xFAF00000`, or PTCM (`0xF9200000`, `0xF8A00000`)
  from Linux immediately reboots the goggles [C, hardware].
- **PTCM writes via R7 `DATA_WRITE_REQ`:** A test write to `0xF92066B0` (patched and restored within ~2 s) caused
  a delayed reboot ~20 s later [C, hardware]. Do not repeat direct PTCM writes without a new validated plan.
- **Loading/execution:** Still open **[?]**. Because V2's XC4500 #1 uses the same `cpm` Program DMA and executes
  from DDR, clean code loading via the radio RTOS (`rta7`) reset/boot path or DDR-to-PTCM Program DMA is the
  preferred direction to investigate [I].
- **Interrupt controller / cycle counters / exact vector latencies on V2:** Not yet measured on V2 silicon **[?]**.
  Treat N3/G3 timings in `docs/PITFALLS.md` and `docs/VECTOR.md` as starting assumptions until verified on V2.

## 5. V2 container image format (`v2_dis.py`)

Decrypted V2 DSP images (`cp_X450*.bin`, `cp_X451*.bin`, `dsp_X45*.bin`) are sequences of blocks, each with a
32-byte little-endian header followed by `byte_size` payload bytes, terminated by a zero header:

```
struct v2_dsp_block_hdr {
    uint32_t mem_type;   // 1 = program, 2 = data
    uint32_t byte_size;  // payload bytes following header
    uint32_t dsp_addr;   // target DSP byte address
    uint32_t reserved[5]; // zeros
};
```

Use `v2_dis.py` to list regions or disassemble any program region directly from a decrypted V2 image:

```sh
python3 v2_dis.py path/to/cp_X451a.bin --list
python3 v2_dis.py path/to/cp_X451a.bin --addr 0x12c00000 --length 0x120
python3 v2_dis.py path/to/cp_X451a.bin --addr 0x0 --length 0x100
python3 v2_dis.py path/to/cp_X451a.bin --stats
```
