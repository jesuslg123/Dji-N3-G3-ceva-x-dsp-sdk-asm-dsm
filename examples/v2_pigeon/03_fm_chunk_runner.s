// V2 Pigeon (XC4500 #1) single-chunk FM kernel runner (calling 0x1000).
//
// Wires the DTCM buffer map and r0..r7 cursor contract expected by an external
// single-return Watch /4 FM chunk kernel linked at P 0x1000 (via v2_pack.py
// --raw-packets 0x1000:joined.packets --data 0x72000:joined.le32):
//
//   r0 = 0x70000 : IQ input buffer (1024 B = 256 complex int16 pairs, DMA IN)
//   r1 = 0x72000 : selector + literal vector table (1632 B, loaded in DTCM)
//   r2 = 0x71060 : intermediate/scratch writer cursor (workspace + 96 B)
//   r3 = 0x71000 : workspace base (96 B entry + 512 B inter + 256 B scratch)
//   r4 = 0x71400 : output buffer (64 B FIR history + 64 B packed int8 FM at 0x71440)
//   r5 = 0x71500 : previous postprocessor state (160 B)
//   r6 = 0x71600 : next postprocessor state (160 B)
//   r7 = 0x71700 : Q14 FM output buffer (128 B)
//
// After the kernel returns, Data DMA pushes the 64 B packed int8 FM output
// (DTCM 0x71440) to the shared Non-Secure DDR window (0x0B6DA040).
//
// Build with:
//   python3 v2_pack.py examples/v2_pigeon/03_fm_chunk_runner.s \
//       --raw-packets 0x1000:/path/to/joined.packets \
//       --data 0x72000:/path/to/joined.le32 \
//       -o /tmp/v2_fm_chunk.bin
//
// Status: assembled and disasm-checked on host; NOT yet run on V2 goggles hardware.
// Note: caller-side entry state initialization (96 B at 0x71000) and multi-chunk
// state carry / ring-pointer tracking remain to be added once silicon execution works.

// 1. Scalar & vector prologue (verified byte-for-byte in V2 cp_X451a.bin).
S.mov #0x1B,modg
SC.lbf #0x1,vux
SC.lbf #0x0C,stride0
SC.lbf #0x0,stride1
VB.vlbf #0x0F,vsatmod
VB.vlbf #0x0,vrndx
VB.vlbf #0x0,vrndv

// Local DTCM stack (VECTOR.md: keep sp in 0x00000..0x7FFFF).
S.mov #0x7EFFC,a0
SC.mov a0,sp

// 2. Data DMA IN: radio IQ ring 0xFAD76780 -> DTCM 0x70000 (1024 B).
SC.mov #0x1C,r1
SC.mov #0xFAD76780,g1
SC.out{dw,cpm} g1,(r1)

SC.mov #0x20,r1
SC.mov #0x70000,g1
SC.out{dw,cpm} g1,(r1)

SC.mov #0x24,r1
SC.mov #0x1C000400,g1
SC.out{dw,cpm} g1,(r1)

dma_in_wait:
SC.in{dw,cpm} (r1),g1
SC.tsts{bit} g1,#0x1D,prs0
SQ.br{nt} dma_in_wait,?prs0

// 3. Bind r0..r7 cursors and invoke the FM chunk kernel at P 0x1000.
SC.mov #0x70000,r0              // IQ input (1024 B)
SC.mov #0x72000,r1              // selector + literal table (1632 B)
SC.mov #0x71060,r2              // workspace + 96 B (intermediate writer)
SC.mov #0x71000,r3              // workspace base (entry + inter + scratch)
SC.mov #0x71400,r4              // FIR history (64 B) + packed FM (64 B at +0x40)
SC.mov #0x71500,r5              // previous post state (160 B)
SC.mov #0x71600,r6              // next post state (160 B)
SC.mov #0x71700,r7              // Q14 FM output (128 B)
SQ.call{t} 0x1000

// 4. Data DMA OUT: packed int8 FM (DTCM 0x71440, 64 B) -> DDR 0x0B6E1000.
SC.mov #0x1C,r1
SC.mov #0x0B6E1000,g1
SC.out{dw,cpm} g1,(r1)

SC.mov #0x20,r1
SC.mov #0x71440,g1
SC.out{dw,cpm} g1,(r1)

SC.mov #0x24,r1
SC.mov #0x5C000040,g1
SC.out{dw,cpm} g1,(r1)

dma_out_wait:
SC.in{dw,cpm} (r1),g1
SC.tsts{bit} g1,#0x1D,prs0
SQ.br{nt} dma_out_wait,?prs0

// 5. Heartbeat marker in DTCM 0x70F00 ("V2FM").
SC.mov #0x70F00,r5
S.mov #0x5632464D,a0
LS0.st{dw} a0,(r5)

halt
