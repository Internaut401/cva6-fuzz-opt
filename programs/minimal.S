# Minimal bare-metal test program for the CVA6 Verilator testharness.
# Sums a small array (loads, adds, a loop), stores the result, then ends
# the simulation by writing 1 to `tohost` (the testharness checks bit 0).

.section .text.init
.globl _start
_start:
    la    t0, data          # array base
    li    t1, 64            # number of elements
    li    a0, 0             # sum
loop:
    ld    t2, 0(t0)
    add   a0, a0, t2
    addi  t0, t0, 8
    addi  t1, t1, -1
    bnez  t1, loop
    la    t0, result
    sd    a0, 0(t0)

    li    t3, 1             # exit code 0 -> tohost = (0 << 1) | 1
    la    t4, tohost
    sd    t3, 0(t4)
end:
    j     end

.section .tohost, "aw", @progbits
.align 6
.globl tohost
tohost: .dword 0

.section .data
.align 3
data:
    .rept 64
    .dword 0x0123456789abcdef
    .endr
result: .dword 0
