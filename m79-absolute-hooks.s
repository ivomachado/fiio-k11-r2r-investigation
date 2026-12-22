// Experimental absolute mapping: UAC attenuation 0..63 -> PO/LO SE 99..0.
// Events encode their originating output to prevent cross-output updates.

.global on_pc_volume
.thumb_func
on_pc_volume:
    push {r0-r4, lr}
.ifdef HID_ONLY_VOLUME
    // Keep the original UAC bookkeeping, but never enqueue local changes.
    // load_pc_attenuation separately neutralizes UAC gain for USB PO/LO SE.
    b save_pc_volume
.endif
.ifdef TRACE_ABSOLUTE
    ldr r2, =0x2000B410
    ldrb r3, [r2]
    adds r3, #1
    cmp r3, #10
    it eq
    moveq r3, #0
    strb r3, [r2]
.endif
    ldr r2, =UI_STATE
    ldrb r3, [r2, #6]
    subs r3, #1
    cmp r3, #1
    bhi save_pc_volume
    ldrb r3, [r2, #7]
.ifdef FIX_PO
    and r3, r3, #3
.else
    and r3, r3, #0x0f
.endif
    cmp r3, #2
    beq map_volume
.ifdef FIX_PO
    cmp r3, #0
.else
    cmp r3, #4
.endif
    bne save_pc_volume

map_volume:
    // Clip outside the measured USB range; do not interpret 0 as mute.
    cmp r1, #63
    it hi
    movhi r1, #63
    rsb r4, r1, #63
.ifdef MACOS_CURVE
    // Experimental macOS slider curve: round(99 * ((63-attenuation)/63)^2).
    mul r4, r4, r4
    movs r3, #99
    mul r4, r3, r4
    movw r3, #1984
    add r4, r4, r3
    movw r3, #3969
.else
    movs r3, #99
    mul r4, r3, r4
    adds r4, #31
    movs r3, #63
.endif
    udiv r4, r4, r3
    // LO = 0x20..0x83, PO = 0x84..0xe7, disjoint from local events.
    ldrb r3, [r2, #7]
.ifdef FIX_PO
    and r3, r3, #3
.else
    and r3, r3, #0x0f
.endif
    cmp r3, #2
    ite eq
    addeq r4, #0x20
    addne r4, #0x84

    ldr r0, =KNOB_QUEUE
    ldr r0, [r0]
    cbz r0, leave_pc_volume
    sub sp, #8
    strb r4, [sp]
    mov r1, sp
    movs r2, #0
    movs r3, #0
    ldr r4, =QUEUE_SEND
    blx r4
    add sp, #8
    cbz r0, leave_pc_volume
.ifdef TRACE_ABSOLUTE
    ldr r2, =0x2000B410
    ldrb r3, [r2, #1]
    adds r3, #1
    cmp r3, #10
    it eq
    moveq r3, #0
    strb r3, [r2, #1]
.endif
save_pc_volume:
    // Preserve the original parser's raw attenuation/mute behavior.
    ldrd r0, r1, [sp]
    strb r1, [r0, #7]
    strb r1, [r0, #9]
leave_pc_volume:
    pop {r0-r4, pc}

.global handle_knob_event
.thumb_func
handle_knob_event:
.ifdef REMOTE_OUTPUT
    cmp r0, #0xe8
    beq handle_remote_output
    cmp r0, #0xe9
    beq handle_remote_output
.ifdef REMOTE_TOGGLE
    cmp r0, #0xea
    beq handle_remote_output
.endif
.ifdef REMOTE_STEPS
    cmp r0, #0xeb
    beq handle_remote_step
    cmp r0, #0xec
    beq handle_remote_step
.endif
.endif
    cmp r0, #0x20
    blo ordinary_knob_event
.ifdef TRACE_ABSOLUTE
    ldr r1, =0x2000B410
    ldrb r2, [r1, #2]
    adds r2, #1
    cmp r2, #10
    it eq
    moveq r2, #0
    strb r2, [r1, #2]
    ldr r2, =UI_STATE
    ldrb r3, [r2, #6]
    strb r3, [r1, #4]
    ldrb r3, [r2, #7]
    and r3, r3, #0x0f
    strb r3, [r1, #5]
    ldr r2, =UI_MENU
    ldrb r3, [r2, #1]
    strb r3, [r1, #6]
    movs r3, #0
    strb r3, [r1, #3]
.endif
    cmp r0, #0x84
    bhs target_po
    sub.w r2, r0, #0x20
    mov.w r12, #2
    b check_target
target_po:
    sub.w r2, r0, #0x84
.ifdef FIX_PO
    mov.w r12, #0
.else
    mov.w r12, #4
.endif
check_target:
    cmp r2, #99
    bhi drop_absolute
    ldr r1, =UI_MENU
    ldrb r3, [r1]
.ifdef TRACE_ABSOLUTE
    cbz r3, 1f
    movs r3, #1
    b absolute_trace_drop
1:
.else
    cbnz r3, drop_absolute
.endif
    ldrb r3, [r1, #1]
.ifdef FIX_PO
    cmp r3, #2
.else
    subs r3, #1
    cmp r3, #1
.endif
.ifdef TRACE_ABSOLUTE
    bls 2f
    movs r3, #2
    b absolute_trace_drop
2:
.else
    bhi drop_absolute
.endif
    ldr r1, =UI_STATE
    ldrb r3, [r1, #6]
    subs r3, #1
    cmp r3, #1
.ifdef TRACE_ABSOLUTE
    bls 3f
    movs r3, #3
    b absolute_trace_drop
3:
.else
    bhi drop_absolute
.endif
    ldrb r3, [r1, #7]
.ifdef FIX_PO
    and r3, r3, #3
.else
    and r3, r3, #0x0f
.endif
    cmp r3, r12
.ifdef TRACE_ABSOLUTE
    beq 4f
    movs r3, #4
    b absolute_trace_drop
4:
.else
    bne drop_absolute
.endif

    // Update the originating output only in the UI task, then redraw.
    // The surrounding UI task sees the changed local level and updates gain.
    cmp r12, #2
    ite eq
    moveq r12, #3
    movne r12, #1
    ldrb.w r3, [r1, r12]
    cmp r3, r2
.ifdef TRACE_ABSOLUTE
    bne 5f
    movs r3, #6
    b absolute_trace_drop
5:
.else
    beq drop_absolute
.endif
    strb.w r2, [r1, r12]
.ifdef TRACE_ABSOLUTE
    push {r1, r2}
    ldr r1, =0x2000B410
    movs r3, #5
    strb r3, [r1, #3]
    pop {r1, r2}
.endif
    movs r2, #1
    strb r2, [r1, #0x13]
.ifdef FIX_PO
    // Screen 0 is the input display. Switch to the normal volume screen so
    // the original handler does not immediately redraw the input label.
    ldr r3, =UI_MENU
    ldrb r12, [r3, #1]
    cmp r12, #0
    it eq
    strbeq r2, [r3, #1]
.endif
    push {r4, lr}
    ldr r4, =0x080150B9
    blx r4
    pop.w {r4, lr}
.ifdef TRACE_ABSOLUTE
    b drop_absolute
absolute_trace_drop:
    ldr r1, =0x2000B410
    strb r3, [r1, #3]
.endif
drop_absolute:
    movs r0, #0
ordinary_knob_event:
    ldr r12, =KNOB_HANDLE
    bx r12

.global load_pc_attenuation
.thumb_func
load_pc_attenuation:
    mov r6, r3
    ldr.w r10, [sp, #0x190]
    ldr r0, =UI_STATE
    ldrb r12, [r0, #6]
    sub.w r12, r12, #1
    cmp r12, #1
    bhi 1f
    ldrb r0, [r0, #7]
.ifdef FIX_PO
    ands r0, r0, #3
.else
    ands r0, r0, #0x0f
.endif
    cmp r0, #2
    beq 2f
.ifdef FIX_PO
    cmp r0, #0
.else
    cmp r0, #4
.endif
    bne 1f
2:
    movs r6, #0
    mov.w r10, #0
1:
    bx lr
.ltorg
.ifdef TRACE_ABSOLUTE
.include "m79-volume-trace.s"
.endif
