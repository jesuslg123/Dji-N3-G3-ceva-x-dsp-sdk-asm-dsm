// V2 Pigeon (XC4500 #1) IQ-ring -> DTCM -> DDR Data DMA runner skeleton.
//
// Demonstrates the V2-verified vector prologue (0x12C00256 in cp_X451a.bin),
// local DTCM stack setup, Data DMA pull from the radio IQ ring (0xFAD76780)
// into DTCM (0x70000), a processing hook, and Data DMA push from DTCM
// (0x71000) to the shared Non-Secure DDR window (0x0B6DA040).
//
// Assemble & pack with:
//   python3 cevasm.py examples/v2_pigeon/02_iq_dma_loop.s --layout line --list
//   python3 v2_pack.py examples/v2_pigeon/02_iq_dma_loop.s -o /tmp/v2_iq_loop.bin
//
// Status: assembled and disasm-checked on host; NOT yet run on V2 goggles hardware.

// 1. Scalar & vector unit prologue (verified byte-for-byte in V2 cp_X451a.bin).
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

// 2. Data DMA IN: radio IQ ring 0xFAD76780 -> DTCM 0x70000 (1024 B = 256 IQ pairs).
// Control 0x1C000000 = external -> internal; 0x400 = 1024 bytes.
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

// 3. Processing hook (placeholder: copy first 4 words from IQ buf to out buf).
// Replace with SQ.call{t} 0x1000 when linking a pre-assembled FM kernel via
// v2_pack.py --raw-packets 0x1000:kernel.packets --data 0x72000:table.le32.
SC.mov #0x70000,r4
SC.mov #0x71000,r5
LS0.ld{dw} (r4)+,a0
LS0.ld{dw} (r4)+,a1
LS0.ld{dw} (r4)+,a2
LS0.ld{dw} (r4)+,a3
LS0.st{dw} a0,(r5)+
LS0.st{dw} a1,(r5)+
LS0.st{dw} a2,(r5)+
LS0.st{dw} a3,(r5)+

// 4. Data DMA OUT: DTCM 0x71000 -> DDR 0x0B6E1000 (64 B = 64 int8 FM samples).
// Control 0x5C000000 = internal -> external; 0x40 = 64 bytes.
SC.mov #0x1C,r1
SC.mov #0x0B6E1000,g1
SC.out{dw,cpm} g1,(r1)

SC.mov #0x20,r1
SC.mov #0x71000,g1
SC.out{dw,cpm} g1,(r1)

SC.mov #0x24,r1
SC.mov #0x5C000040,g1
SC.out{dw,cpm} g1,(r1)

dma_out_wait:
SC.in{dw,cpm} (r1),g1
SC.tsts{bit} g1,#0x1D,prs0
SQ.br{nt} dma_out_wait,?prs0

// 5. Heartbeat marker in DTCM 0x70F00 ("V2IQ").
SC.mov #0x70F00,r5
S.mov #0x56324951,a0
LS0.st{dw} a0,(r5)

halt
