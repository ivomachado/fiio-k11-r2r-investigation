// OFFLINE ONLY. No hardware use has been approved or validated.
// Hypothesis: a single direct read arrives with STAT1.TRS = 1. Replace only
// the ADDSEND clear at 0x08016ff8; preserve its required STAT0/STAT1 reads.
// This experiment responds to *any* direct read, not only the intended probe.
.equ DIR_TX_POINTER, 0x20000a58

.global readback_direction_experiment
.thumb_func
readback_direction_experiment:
    push.w {r0-r7, r12, lr}
    ldr r2, [r0, #0x14]        // STAT0: original ADDSEND clear sequence
    ldr r2, [r0, #0x18]        // STAT1: completes clear and contains TRS
.ifdef READBACK_GUARD_EXPERIMENT
    and r3, r2, #4
    ldr r4, =0x2000b412
    strb r3, [r4]              // latch direction at acknowledged address
.endif
    tst r2, #4
    beq direction_done         // normal master write
    ldr r3, =RB_ADDR_COUNT
    ldrb r2, [r3]
    cmp r2, #1                 // direct read, not a repeated start
    bne direction_done
    ldrb r2, [r3, #1]
    cmp r2, #2                 // idle, or transmit left from startup
    beq direction_mode_ok
    cmp r2, #0
    bne direction_done
direction_mode_ok:
    ldrb r2, [r3, #2]
    cmp r2, #0
    bne direction_done
    ldrb r2, [r3, #3]
    cmp r2, #0
    bne direction_done
    ldr r4, =DIR_TX_POINTER
    ldr r4, [r4]
    cbz r4, direction_done
    movs r1, #0x4b
    strb r1, [r4, #0]
    movs r2, #0x31
    strb r2, [r4, #1]
    eors r1, r2
    movs r2, #1
    strb r2, [r4, #2]
    eors r1, r2
    ldr r5, =UI_STATE
    ldrb r2, [r5, #7]
    strb r2, [r4, #3]
    eors r1, r2
    ldrb r2, [r5, #1]
    strb r2, [r4, #4]
    eors r1, r2
    ldrb r2, [r5, #3]
    strb r2, [r4, #5]
    eors r1, r2
    ldrb r2, [r5, #6]
    strb r2, [r4, #6]
    eors r1, r2
    strb r1, [r4, #7]
.ifdef READBACK_NACK_EXPERIMENT
    ldr r6, =0x2000b413
    movs r2, #0xa6
    strb r2, [r6]              // status transmission is now armed
.endif
    movs r2, #0
    strb r2, [r3, #1]         // let original driver handle transmit + NACK
direction_done:
    pop.w {r0-r7, r12, pc}
