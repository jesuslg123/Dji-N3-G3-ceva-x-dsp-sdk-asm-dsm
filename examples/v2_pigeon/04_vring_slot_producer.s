// V2 Pigeon (XC4500 #1) 1 ms Watch /4 slot producer -> video_ring_t (0x0B6E0000).
//
// Implements the full lock-free single-producer ABI of video_ring.h:
//   0x0B6E0000 (+0x0000, 40 B): video_ring_hdr_t
//     +0x00 magic      = 0x5652494E ("VRIN")
//     +0x04 version    = 1
//     +0x08 fs_hz      = 7680000 (0x00753000)
//     +0x0C data_bytes = 4194304 (0x00400000, mask 0x003FFFFF)
//     +0x10 write_pos  = monotonic int8 sample count (+64 per chunk, +7680 per 1 ms slot)
//     +0x14 heartbeat  = incremented once per completed 1 ms slot (120 chunks)
//     +0x18 stop_req   = polled from DDR; non-zero triggers clean stop (state = 2)
//     +0x1C state      = 1 (running) -> 2 (stopped)
//     +0x20 ddc_shift  = 0
//     +0x24 invert     = 0
//   0x0B6E1000 (+0x1000, 4 MiB): int8_t data[4194304]
//
// DTCM map (all inside XC4500 #1's 512 KiB DTCM):
//   0x70000 (1024 B): IQ input chunk (256 complex int16 pairs, Data DMA IN from 0xFAD76780)
//   0x70E00 (  64 B): producer shadow of video_ring_hdr_t (Data DMA OUT to 0x0B6E0000)
//   0x70E40 (  64 B): host-polled shadow of video_ring_hdr_t (Data DMA IN from 0x0B6E0000)
//   0x70E80 (  32 B): scalar loop state (iq_off, write_pos, heartbeat, chunk_rem)
//   0x71000 ( 864 B): FM workspace (96 B entry + 512 B inter + 256 B scratch)
//   0x71400 ( 128 B): FM output (64 B FIR history + 64 B packed int8 FM at 0x71440)
//   0x71500 ( 160 B): previous postprocessor state
//   0x71600 ( 160 B): next postprocessor state (copied back to 0x71500 each chunk)
//   0x71700 ( 128 B): Q14 FM output buffer
//   0x72000 (1632 B): selector + literal table (joined.le32, loaded via v2_pack.py --data)
//   0x7EFFC         : local DTCM stack pointer
//
// Build with:
//   python3 v2_pack.py examples/v2_pigeon/04_vring_slot_producer.s \
//       --raw-packets 0x1000:/path/to/joined.packets \
//       --data 0x72000:/path/to/joined.le32 \
//       -o /tmp/v2_vring_producer.bin
//
// Status: assembled and disasm-checked on host; NOT yet run on V2 goggles hardware.

// 1. Scalar & vector prologue (verified byte-for-byte in V2 cp_X451a.bin).
S.mov #0x1B,modg
SC.lbf #0x1,vux
SC.lbf #0x0C,stride0
SC.lbf #0x0,stride1
VB.vlbf #0x0F,vsatmod
VB.vlbf #0x0,vrndx
VB.vlbf #0x0,vrndv

S.mov #0x7EFFC,a0
SC.mov a0,sp

// 2. Initialize 96 B entry vectors at 0x71000:
//    0x71000..0x7101F = 8 x int32(1) ("ones" vector)
//    0x71020..0x7105F = 16 x int32(0) (initial prev IQ + FIR carry)
SC.mov #0x71000,r5
S.mov #0x1,a0
S.mov #0x7,a2
nop
nop
SQ.mov a2,lci0
nop
nop
nop
nop
nop
SQ.bkrep lci0,init_ones_end
nop
nop
init_ones_end:
LS0.st{dw} a0,(r5)+
nop
nop

S.mov #0x0,a0
S.mov #0xF,a2
nop
nop
SQ.mov a2,lci0
nop
nop
nop
nop
nop
SQ.bkrep lci0,init_hist_end
nop
nop
init_hist_end:
LS0.st{dw} a0,(r5)+
nop
nop

// Zero previous postprocessor state (160 B = 40 words at 0x71500).
SC.mov #0x71500,r5
S.mov #0x0,a0
S.mov #0x27,a2
nop
nop
SQ.mov a2,lci0
nop
nop
nop
nop
nop
SQ.bkrep lci0,init_state_end
nop
nop
init_state_end:
LS0.st{dw} a0,(r5)+
nop
nop

// 3. Initialize scalar loop state at 0x70E80: iq_off=0, write_pos=0, heartbeat=0.
SC.mov #0x70E80,r5
S.mov #0x0,a0
LS0.st{dw} a0,(r5)+             // 0x70E80: iq_off
LS0.st{dw} a0,(r5)+             // 0x70E84: write_pos
LS0.st{dw} a0,(r5)+             // 0x70E88: heartbeat

// 4. Initialize video_ring_hdr_t shadow at 0x70E00 and publish to 0x0B6E0000.
SC.mov #0x70E00,r5
S.mov #0x5652494E,a0            // magic = "VRIN"
LS0.st{dw} a0,(r5)+
S.mov #0x1,a0                   // version = 1
LS0.st{dw} a0,(r5)+
S.mov #0x00753000,a0            // fs_hz = 7,680,000
LS0.st{dw} a0,(r5)+
S.mov #0x00400000,a0            // data_bytes = 4,194,304
LS0.st{dw} a0,(r5)+
S.mov #0x0,a0                   // write_pos = 0
LS0.st{dw} a0,(r5)+
LS0.st{dw} a0,(r5)+             // heartbeat = 0
LS0.st{dw} a0,(r5)+             // stop_req = 0
S.mov #0x1,a0                   // state = 1 (running)
LS0.st{dw} a0,(r5)+
S.mov #0x0,a0                   // ddc_shift_hz = 0
LS0.st{dw} a0,(r5)+
LS0.st{dw} a0,(r5)+             // invert = 0

// Publish initial header (40 B = 0x28) via Data DMA OUT -> 0x0B6E0000.
SC.mov #0x1C,r1
SC.mov #0x0B6E0000,g1
SC.out{dw,cpm} g1,(r1)
SC.mov #0x20,r1
SC.mov #0x70E00,g1
SC.out{dw,cpm} g1,(r1)
SC.mov #0x24,r1
SC.mov #0x5C000028,g1
SC.out{dw,cpm} g1,(r1)
hdr_init_wait:
SC.in{dw,cpm} (r1),g1
SC.tsts{bit} g1,#0x1D,prs0
SQ.br{nt} hdr_init_wait,?prs0

// =========================================================================
// 5. Main 1 ms slot loop (120 chunks x 256 IQ pairs = 30,720 IQ -> 7,680 FM)
// =========================================================================
slot_loop:
SC.mov #0x70E8C,r5
S.mov #0x78,a0                  // 120 chunks per 1 ms slot
LS0.st{dw} a0,(r5)

chunk_loop:
// 5a. Compute IQ source address = 0xFAD76780 + iq_off (wrap at 0x49800).
SC.mov #0x70E80,r5
LS0.ld{dw} (r5),a1              // a1 = iq_off
S.mov #0xFAD76780,a2
M0.add a1,a2,a0                 // a0 = ext IQ src addr
SC.mov a0,g1

// Data DMA IN: IQ chunk (1024 B = 0x400) -> DTCM 0x70000.
SC.mov #0x1C,r1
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

// Advance iq_off += 1024; if iq_off == 0x49800 (294 * 1024 = 301,056), wrap to 0.
SC.mov #0x70E80,r5
LS0.ld{dw} (r5),a1
S.mov #0x400,a2
M0.add a1,a2,a1
S.mov #0x49800,a2
M0.sub a1,a2,a3
S.cmp{eq} a3,#0x0,pr0
SQ.br{nt} iq_no_wrap,?pr0
S.mov #0x0,a1
iq_no_wrap:
LS0.st{dw} a1,(r5)

// 5b. Bind r0..r7 cursors and invoke Watch /4 FM kernel at P 0x1000.
SC.mov #0x70000,r0              // IQ input (1024 B)
SC.mov #0x72000,r1              // selector + literal table (1632 B)
SC.mov #0x71060,r2              // workspace + 96 B
SC.mov #0x71000,r3              // workspace base
SC.mov #0x71400,r4              // 64 B FIR history + 64 B packed FM at 0x71440
SC.mov #0x71500,r5              // previous post state (160 B)
SC.mov #0x71600,r6              // next post state (160 B)
SC.mov #0x71700,r7              // Q14 output (128 B)
SQ.call{t} 0x1000

// 5c. Carry FIR history (64 B: 0x71400 -> 0x71020) and post state (160 B: 0x71600 -> 0x71500).
SC.mov #0x71400,r4
SC.mov #0x71020,r5
S.mov #0xF,a2                   // 16 words = 64 B
nop
nop
SQ.mov a2,lci0
nop
nop
nop
nop
nop
SQ.bkrep lci0,carry_hist_end
LS0.ld{dw} (r4)+,a0
carry_hist_end:
LS0.st{dw} a0,(r5)+
nop
nop

SC.mov #0x71600,r4
SC.mov #0x71500,r5
S.mov #0x27,a2                  // 40 words = 160 B
nop
nop
SQ.mov a2,lci0
nop
nop
nop
nop
nop
SQ.bkrep lci0,carry_state_end
LS0.ld{dw} (r4)+,a0
carry_state_end:
LS0.st{dw} a0,(r5)+
nop
nop

// 5d. Compute DDR destination = 0x0B6E1000 + (write_pos & 0x3FFFFF), DMA OUT 64 B.
SC.mov #0x70E84,r5
LS0.ld{dw} (r5),a1              // a1 = write_pos
S.mov #0x003FFFFF,a2
S.mov a1,a3
S.and a2,a3                     // a3 = write_pos & VRING_DATA_MASK
S.mov #0x0B6E1000,a2
M0.add a3,a2,a0                 // a0 = DDR dst addr
SC.mov a0,g1

SC.mov #0x1C,r1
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

// Advance write_pos += 64.
S.mov #0x40,a2
M0.add a1,a2,a1
LS0.st{dw} a1,(r5)

// Decrement chunk_rem; repeat chunk_loop if non-zero.
SC.mov #0x70E8C,r5
LS0.ld{dw} (r5),a1
S.mov #0x1,a2
M0.sub a1,a2,a1
LS0.st{dw} a1,(r5)
S.cmp{eq} a1,#0x0,pr0
SQ.br{nt} chunk_loop,?pr0

// =========================================================================
// 6. Commit slot: update write_pos & heartbeat in 0x0B6E0000, poll stop_req
// =========================================================================
SC.mov #0x70E84,r4
LS0.ld{dw} (r4)+,a1             // write_pos
LS0.ld{dw} (r4),a2              // heartbeat
M0.add a2,#0x1,a2
LS0.st{dw} a2,(r4)

SC.mov #0x70E10,r5
LS0.st{dw} a1,(r5)+             // hdr.write_pos
LS0.st{dw} a2,(r5)              // hdr.heartbeat

// Publish updated header (40 B) -> 0x0B6E0000.
SC.mov #0x1C,r1
SC.mov #0x0B6E0000,g1
SC.out{dw,cpm} g1,(r1)
SC.mov #0x20,r1
SC.mov #0x70E00,g1
SC.out{dw,cpm} g1,(r1)
SC.mov #0x24,r1
SC.mov #0x5C000028,g1
SC.out{dw,cpm} g1,(r1)
hdr_pub_wait:
SC.in{dw,cpm} (r1),g1
SC.tsts{bit} g1,#0x1D,prs0
SQ.br{nt} hdr_pub_wait,?prs0

// Poll stop_req from DDR 0x0B6E0000 -> DTCM 0x70E40 (40 B).
SC.mov #0x1C,r1
SC.mov #0x0B6E0000,g1
SC.out{dw,cpm} g1,(r1)
SC.mov #0x20,r1
SC.mov #0x70E40,g1
SC.out{dw,cpm} g1,(r1)
SC.mov #0x24,r1
SC.mov #0x1C000028,g1
SC.out{dw,cpm} g1,(r1)
hdr_poll_wait:
SC.in{dw,cpm} (r1),g1
SC.tsts{bit} g1,#0x1D,prs0
SQ.br{nt} hdr_poll_wait,?prs0

SC.mov #0x70E58,r5              // 0x70E40 + 0x18 = stop_req
LS0.ld{dw} (r5),a0
S.cmp{eq} a0,#0x0,pr0
SQ.br{t} slot_loop,?pr0

// Clean stop: set state = 2 (stopped), publish header, halt.
SC.mov #0x70E1C,r5              // 0x70E00 + 0x1C = state
S.mov #0x2,a0
LS0.st{dw} a0,(r5)

SC.mov #0x1C,r1
SC.mov #0x0B6E0000,g1
SC.out{dw,cpm} g1,(r1)
SC.mov #0x20,r1
SC.mov #0x70E00,g1
SC.out{dw,cpm} g1,(r1)
SC.mov #0x24,r1
SC.mov #0x5C000028,g1
SC.out{dw,cpm} g1,(r1)
hdr_stop_wait:
SC.in{dw,cpm} (r1),g1
SC.tsts{bit} g1,#0x1D,prs0
SQ.br{nt} hdr_stop_wait,?prs0

halt
