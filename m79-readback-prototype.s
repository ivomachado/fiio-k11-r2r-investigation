// OFFLINE RESEARCH ONLY: assumes I2C peripheral events not yet measured.
// A generated candidate is not authorized for hardware installation.
//
// After the original IRQ enters slave-transmit mode, a preceding I2C dummy
// write C3 3C requests an 8-byte snapshot. Fill the existing TX buffer before
// the next transmit-ready interrupt and discard only this matching dummy write.
// Repeated-start behavior and the SA9312L's operation 0xe4 are unverified.
.equ RB_ADDR_COUNT, 0x20000a68
.equ RB_MODE,       0x20000a69
.equ RB_RX_COUNT,   0x20000a6a
.equ RB_TX_COUNT,   0x20000a6b

.global readback_irq_prototype
.thumb_func
readback_irq_prototype:
    push.w {r4-r7, r12, lr}
    mov r4, r0                 // original TX buffer
    mov r5, r1                 // original RX buffer
    ldr r7, =0x08016fd5
    blx r7                     // preserve original IRQ behavior
.ifdef READBACK_NACK_EXPERIMENT
    // If the original event handler consumed AERR before the separate error
    // IRQ, mark the transition so a possible later STOP can be cleared.
    ldr r0, =RB_ADDR_COUNT
    ldr r3, =0x2000b413
    ldrb r2, [r3]
    cmp r2, #0xa7
    beq rb_wait_for_stop
    cmp r2, #0xa6
    bne rb_active_check_done
    ldrb r1, [r0]
    cbnz r1, rb_active_check_done
    ldrb r1, [r0, #1]
    cmp r1, #2
    bne rb_active_check_done
    movs r2, #0xa7
    strb r2, [r3]
rb_wait_for_stop:
    ldrb r1, [r0]
    cbnz r1, rb_forget_pending_stop
    ldrb r1, [r0, #1]
    cmp r1, #2
    bne rb_forget_pending_stop
    ldr r1, =0x40005800
    ldr r2, [r1, #0x14]        // STAT0 before CTL0 clears pending STOP
    tst r2, #0x10
    beq rb_active_check_done
    ldr r2, [r1]
    str r2, [r1]
.ifdef READBACK_LATE_IRQ_EXPERIMENT
    // Offline only: preserve evidence of an already-pending I2C1_ER after
    // consuming AERR+STOP. A later empty error IRQ may then be recognized.
    ldr r1, =0xe000e204        // NVIC ISPR1, IRQ 34 = bit 2
    ldr r1, [r1]
    tst r1, #4
    beq rb_forget_pending_stop
    ldr r1, =0x2000b413
    movs r2, #0xa8
    strb r2, [r1]
    b rb_active_check_done
.endif
rb_forget_pending_stop:
    movs r2, #0
    strb r2, [r3]
rb_active_check_done:
.endif
    ldr r0, =RB_ADDR_COUNT
    ldrb r1, [r0]
    cmp r1, #2
    bne rb_done
    ldrb r1, [r0, #1]          // mode
    cmp r1, #0                 // slave transmitter
    bne rb_done
    ldrb r1, [r0, #2]          // receive byte count
    cmp r1, #2
    bne rb_done
    ldrb r1, [r0, #3]          // nothing sent yet
    cmp r1, #0
    bne rb_done
    ldrb r1, [r5, #1]
    cmp r1, #0xc3
    bne rb_done
    ldrb r1, [r5, #2]
    cmp r1, #0x3c
    bne rb_done

    movs r1, #0
    strb r1, [r0, #2]          // discard only the matching dummy address
    strb r1, [r5, #1]
    strb r1, [r5, #2]
    movs r1, #0x4b             // signature "K1", protocol version 1
    strb r1, [r4, #0]
    movs r2, #0x31
    strb r2, [r4, #1]
    eors r1, r2
    movs r2, #1
    strb r2, [r4, #2]
    eors r1, r2
    ldr r3, =UI_STATE
    ldrb r2, [r3, #7]          // output flags
    strb r2, [r4, #3]
    eors r1, r2
    ldrb r2, [r3, #1]          // PO volume
    strb r2, [r4, #4]
    eors r1, r2
    ldrb r2, [r3, #3]          // LO SE volume
    strb r2, [r4, #5]
    eors r1, r2
    ldrb r2, [r3, #6]          // input
    strb r2, [r4, #6]
    eors r1, r2
    strb r1, [r4, #7]          // xor of bytes 0..6
.ifdef READBACK_NACK_EXPERIMENT
    ldr r3, =0x2000b413
    movs r2, #0xa6
    strb r2, [r3]              // status transmission is now armed
.endif
rb_done:
.ifdef READBACK_GUARD_EXPERIMENT
    bl readback_guard_experiment
.endif
    pop.w {r4-r7, r12, pc}

.ifdef READBACK_GUARD_EXPERIMENT
// OFFLINE ONLY. After repeated stalled transmitter-ready IRQs, mask only
// buffer IRQs. This may break I2C until restart and does not guarantee
// recovery from clock stretching, errors, or any other failure mode.
.thumb_func
readback_guard_experiment:
    ldr r0, =0x2000b410       // count, tripped, last TRS
    ldrb r1, [r0, #2]
    cmp r1, #4
    bne rb_guard_reset
    ldr r1, =RB_ADDR_COUNT
    ldrb r2, [r1]
    cmp r2, #1
    bne rb_guard_reset
    ldrb r2, [r1, #1]
    cmp r2, #2
    bne rb_guard_reset
    ldr r1, =0x40005814       // STAT0
    ldr r2, [r1]
    tst r2, #0x80             // TBE
    beq rb_guard_reset
    ldrb r1, [r0]
    cmp r1, #16
    bhs rb_guard_mask
    adds r1, #1
    strb r1, [r0]
    cmp r1, #16
    blo rb_guard_return
rb_guard_mask:
    ldr r1, =0x40005804       // CTL1
    ldr r2, [r1]
    bic r2, r2, #0x400        // BUFIE, not event/error interrupt enables
    str r2, [r1]
    movs r1, #1
    strb r1, [r0, #1]
    bx lr
rb_guard_reset:
    movs r1, #0
    strb r1, [r0]
rb_guard_return:
    bx lr
.endif
