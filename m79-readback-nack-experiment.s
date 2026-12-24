// OFFLINE EXPERIMENT. Handles only the expected AERR/NACK during an armed
// status transmission; all other I2C1 errors go to the unmodified fatal IRQ.
// NVIC timing, physical W0C behavior, STOP ordering, and recovery are untested.
.equ RB_ACTIVE, 0x2000b413
.equ RB_I2C,    0x40005800

.global readback_error_experiment
.thumb_func
readback_error_experiment:
    push.w {r0-r4, lr}
    mrs r4, primask
    cpsid i
    ldr r0, =RB_I2C
    ldr r1, [r0, #0x14]       // STAT0
    ldr r2, =0x0000df00       // all documented error bits
    ands r2, r1
    cbz r2, rb_error_empty
    cmp r2, #0x400            // AERR alone; preserve every other error
    bne rb_error_fatal
    ldr r2, =RB_ACTIVE
    ldrb r3, [r2]
    cmp r3, #0xa6
    bne rb_error_fatal
    ldr r3, =RB_ADDR_COUNT
    ldrb r0, [r3, #1]         // actual driver mode
    cmp r0, #0                // transmitter only
    bne rb_error_fatal
    ldrb r0, [r3, #3]         // at least one byte was loaded
    cmp r0, #1
    blo rb_error_fatal
    cmp r0, #10               // bounded eight-byte response + prefetch
    bhi rb_error_fatal

    movs r0, #0
    strb r0, [r3]             // reset address count
    strb r0, [r3, #3]         // reset transmit count
    movs r0, #0xa7
    strb r0, [r2]             // expect optional trailing STOP
    movs r0, #2
    strb r0, [r3, #1]         // idle
    ldr r0, =RB_I2C
    tst r1, #0x10             // STOP already detected?
    beq rb_error_no_stop
    ldr r1, [r0, #0x14]       // original STOP-clear sequence
    ldr r1, [r0]
    str r1, [r0]
    ldr r1, =RB_ACTIVE
    movs r2, #0
    strb r2, [r1]
rb_error_no_stop:
    ldr r1, =0xfffffbff       // write zero only to AERR (W0C)
    str r1, [r0, #0x14]
    msr primask, r4
    pop.w {r0-r4, pc}         // exception return

rb_error_empty:
    // A separate error IRQ may already be pending when the event handler
    // consumed the expected AERR. Never suppress a present error bit.
    ldr r2, =RB_ACTIVE
    ldrb r3, [r2]
    cmp r3, #0xa7
.ifdef READBACK_LATE_IRQ_EXPERIMENT
    beq rb_error_empty_return
    cmp r3, #0xa8             // event IRQ observed pending error after STOP
    bne rb_error_fatal
    movs r3, #0
    strb r3, [r2]             // consume the one-shot marker
.else
    bne rb_error_fatal
.endif
rb_error_empty_return:
    msr primask, r4
    pop.w {r0-r4, pc}

rb_error_fatal:
    msr primask, r4
    pop.w {r0-r4, lr}
    ldr r12, =0x0800d805
    bx r12                    // full original fatal handler, unchanged
