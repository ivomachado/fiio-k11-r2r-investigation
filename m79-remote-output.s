// Experimental GD32-only extension. Not tested on hardware.
// Exact I2C message: 7f a1 selects PO; 7f a2 selects LO SE.
// Other messages retain the original parser behavior.
.equ REMOTE_RX_BUFFER, 0x20000d98
.equ SWITCH_SIGNAL,    0x2000033c
.equ SWITCH_QUEUE,     0x200005e8
.equ SWITCH_TIMER,     0x200005ec

.global parse_remote_output
.thumb_func
parse_remote_output:
    push {r0-r3, r5, lr}
    ldr r1, =REMOTE_RX_BUFFER
    cmp r4, #1
    bne remote_parse_done
    ldrb r0, [r1]
    cmp r0, #3                 // length includes the parser's length byte
    bne remote_parse_done
    ldrb r0, [r1, #1]
    cmp r0, #0x7f
    bne remote_parse_done
    ldrb r5, [r1, #2]
.ifdef REMOTE_ABSOLUTE_EXACT
    cmp r5, #99
    bls remote_parse_exact
.endif
    cmp r5, #0xa1
    beq remote_parse_po
    cmp r5, #0xa2
.ifdef REMOTE_TOGGLE
    beq remote_parse_lo
    cmp r5, #0xa3
.ifdef REMOTE_STEPS
    beq remote_parse_toggle
    cmp r5, #0xa4
    beq remote_parse_up
    cmp r5, #0xa5
    bne remote_parse_done
    movs r5, #0xec
    b remote_parse_queue
remote_parse_up:
    movs r5, #0xeb
    b remote_parse_queue
remote_parse_toggle:
.else
    bne remote_parse_done
.endif
    movs r5, #0xea
    b remote_parse_queue
remote_parse_lo:
.else
    bne remote_parse_done
.endif
    movs r5, #0xe9
    b remote_parse_queue
remote_parse_po:
    movs r5, #0xe8
.ifdef REMOTE_ABSOLUTE_EXACT
    b remote_parse_queue
remote_parse_exact:
    // Keep the originating output encoded in the existing absolute event;
    // the UI hook drops it if the output changes before dispatch.
    ldr r2, =UI_STATE
    ldrb r3, [r2, #7]
    and r3, r3, #3
    cmp r3, #0
    beq remote_exact_po
    cmp r3, #2
    bne remote_exact_reject
    adds r5, #0x20
    b remote_parse_queue
remote_exact_po:
    adds r5, #0x84
    b remote_parse_queue
remote_exact_reject:
    movs r0, #0
    strb r0, [r1, #1]
    strb r0, [r1, #2]
    adds r4, #1
    b remote_parse_done
.endif
remote_parse_queue:
    // Consume the argument even if the queue is absent/full; never turn a
    // failed remote command into another parser command.
    movs r0, #0
    strb r0, [r1, #1]
    strb r0, [r1, #2]
    adds r4, #1
    ldr r0, =KNOB_QUEUE
    ldr r0, [r0]
    cbz r0, remote_parse_done
    sub sp, #8
    strb r5, [sp]
    mov r1, sp
    movs r2, #0
    movs r3, #0
    ldr r5, =QUEUE_SEND
    blx r5
    add sp, #8
remote_parse_done:
    pop {r0-r3, r5, lr}
    // Replay the overwritten original instructions; r4 may have advanced.
    movs r0, #0
    ldr r1, =REMOTE_RX_BUFFER
    strb r0, [r1, r4]
    bx lr

// Reproduce the side effects of the existing physical double-click path.
// Explicit selections are idempotent; optional 0xea toggles every time.
.thumb_func
handle_remote_output:
    push {r4-r7, r12, lr}
    mov r4, r0
    ldr r5, =UI_MENU
    ldrb r0, [r5]
    cbnz r0, remote_output_done
    ldrb r0, [r5, #1]
    cmp r0, #2
    bhi remote_output_done
    ldr r5, =UI_STATE
    ldrb r6, [r5, #7]
    and r0, r6, #3
    cmp r0, #0
    beq remote_current_po
    cmp r0, #2
    bne remote_output_done
    cmp r4, #0xe9
    beq remote_output_done
    movs r7, #4
    b remote_output_change
remote_current_po:
    cmp r4, #0xe8
    beq remote_output_done
    movs r7, #2
remote_output_change:
    and r6, r6, #0x10
    orrs r6, r7
    strb r6, [r5, #7]
    ldr r7, =0x080150b9
    blx r7
    ldr r0, =SWITCH_SIGNAL
    ldr r0, [r0]
    ldr r7, =0x0802061d
    blx r7
    sub sp, #8
    movs r0, #0
    str r0, [sp]
    mov r1, sp
    movs r2, #0
    movs r3, #0
    ldr r0, =SWITCH_QUEUE
    ldr r0, [r0]
    ldr r7, =QUEUE_SEND
    blx r7
    add sp, #8
    ldr r0, =SWITCH_TIMER
    ldr r0, [r0]
    ldr r7, =0x0801f8b1
    blx r7
remote_output_done:
    pop.w {r4-r7, r12, lr}
    movs r0, #0
    b ordinary_knob_event

.ifdef REMOTE_STEPS
// Convert dedicated remote events into the original physical knob events.
// Reject menus and invalid outputs; preserve normal physical step semantics.
.thumb_func
handle_remote_step:
    ldr r1, =UI_MENU
    ldrb r2, [r1]
    cbnz r2, remote_step_drop
    ldrb r2, [r1, #1]
    cmp r2, #2
    bhi remote_step_drop
    ldr r3, =UI_STATE
    ldrb r2, [r3, #7]
    and r2, r2, #3
    cmp r2, #0
    beq remote_step_valid
    cmp r2, #2
    bne remote_step_drop
remote_step_valid:
    movs r2, #1
    strb r2, [r3, #0x13]
    ldrb r3, [r1, #1]
    cmp r3, #0
    it eq
    strbeq r2, [r1, #1]
    cmp r0, #0xeb
    ite eq
    moveq r0, #0x0d
    movne r0, #0x0c
    b ordinary_knob_event
remote_step_drop:
    movs r0, #0
    b ordinary_knob_event
.endif
