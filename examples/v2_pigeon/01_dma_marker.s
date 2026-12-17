// V2 Pigeon (XC4500 #1) minimal Data DMA marker probe.
//
// Writes a 16-byte marker block into unused DTCM (0x70000) and copies it to
// the static Non-Secure DDR window (0x0B6E0000, avoiding the live 12 KiB
// header at 0x0B6DA000..0x0B6DD000) using the XC4500 Data DMA
// (cpm 0x1C = ext addr, 0x20 = DTCM addr, 0x24 = control | size, bit 29 = busy).
//
// Assemble with:
//   python3 cevasm.py examples/v2_pigeon/01_dma_marker.s --layout line --list
//   python3 v2_pack.py examples/v2_pigeon/01_dma_marker.s -o /tmp/v2_marker.bin
//
// Status: assembled and disasm-checked on host; NOT yet run on V2 goggles hardware.

// Turn off post-reset signed 32-bit store saturation (PITFALLS.md 1).
S.mov #0x1B,modg

// Write 4 marker words into DTCM at 0x70000.
SC.mov #0x70000,r5
S.mov #0x56324453,a0            // "V2DS"
S.mov #0x00000001,a1            // version / sequence
S.mov #0x12345678,a2            // test pattern 0
S.mov #0xCAFEBABE,a3            // test pattern 1
LS0.st{dw} a0,(r5)+
LS0.st{dw} a1,(r5)+
LS0.st{dw} a2,(r5)+
LS0.st{dw} a3,(r5)+

// Program Data DMA: DTCM 0x70000 -> external DDR 0x0B6E0000 (16 bytes).
// Control 0x5C000000 = internal -> external (CORE.md); low bits = byte count.
SC.mov #0x1C,r1
SC.mov #0x0B6E0000,g1
SC.out{dw,cpm} g1,(r1)

SC.mov #0x20,r1
SC.mov #0x70000,g1
SC.out{dw,cpm} g1,(r1)

SC.mov #0x24,r1
SC.mov #0x5C000010,g1
SC.out{dw,cpm} g1,(r1)

// Poll Data DMA busy bit (cpm 0x24 bit 29 = 0x1D) until transfer completes.
dma_wait:
SC.in{dw,cpm} (r1),g1
SC.tsts{bit} g1,#0x1D,prs0
SQ.br{nt} dma_wait,?prs0

halt
