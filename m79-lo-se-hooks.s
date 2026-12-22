.syntax unified
.thumb
.section .text

.equ UI_STATE,     0x20000398
.equ UI_MENU,      0x20000408
.equ KNOB_QUEUE,   0x20000390
.equ QUEUE_SEND,   0x08020329
.equ KNOB_HANDLE,  0x08009DB1

.ifdef ABSOLUTE_VOLUME
.include "m79-absolute-hooks.s"
.else
.ifdef I2C_DIAGNOSTIC
.include "m79-i2c-diagnostic.s"
.else
// Called in task context from the four 0x20/0x21 handlers. r0 is the
// USB volume state and r1 is the new attenuation (larger = quieter).
.global on_pc_volume
.thumb_func
on_pc_volume:
    push {r0-r4, lr}
.ifdef TRACE_VOLUME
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
    cmp r3, #1                 // Only act when USB is the selected input.
    bhi save_volume
    ldrb r2, [r2, #7]
    ands r2, r2, #3
    cmp r2, #2                 // Adjustable line out (LO SE)
    bne save_volume

    ldrb r2, [r0, #7]
    cmp r1, r2
    beq save_volume            // Identical updates on L/R count once.
    ite hi
    movhi r4, #0x8c            // Remote knob down
    movls r4, #0x8d            // Remote knob up

    ldr r0, =KNOB_QUEUE
    ldr r0, [r0]
    cbz r0, leave_volume       // Don't touch an uninitialized queue.
    sub sp, #8                 // One queue item, with call alignment preserved.
    strb r4, [sp]
    mov r1, sp
    movs r2, #0
    movs r3, #0
    ldr r4, =QUEUE_SEND
    blx r4
    add sp, #8
    cbz r0, leave_volume       // On a full queue keep the old value for a retry.
.ifdef TRACE_VOLUME
    ldr r2, =0x2000B410
    ldrb r3, [r2, #1]
    adds r3, #1
    cmp r3, #10
    it eq
    moveq r3, #0
    strb r3, [r2, #1]
.endif

save_volume:
    ldrd r0, r1, [sp]
    strb r1, [r0, #7]
    strb r1, [r0, #9]
leave_volume:
    pop {r0-r4, pc}

// Keep remote events distinct until the UI consumes them: a menu could
// have opened, or the user could have changed output while they queued.
.global handle_knob_event
.thumb_func
handle_knob_event:
    cmp r0, #0x8c
    beq remote_event
    cmp r0, #0x8d
    bne dispatch_event
remote_event:
.ifdef TRACE_VOLUME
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
    ldr r1, =UI_MENU
    ldrb r2, [r1]
.ifdef TRACE_VOLUME
    cbz r2, 1f
    movs r3, #1
    b trace_discard
1:
.else
    cbnz r2, discard_event
.endif
    ldrb r2, [r1, #1]
    subs r2, #1
    cmp r2, #1                 // Normal volume or playback screen.
.ifdef TRACE_VOLUME
    bls 2f
    movs r3, #2
    b trace_discard
2:
.else
    bhi discard_event
.endif
    ldr r1, =UI_STATE
    ldrb r2, [r1, #6]
    subs r2, #1
    cmp r2, #1
.ifdef TRACE_VOLUME
    bls 3f
    movs r3, #3
    b trace_discard
3:
.else
    bhi discard_event
.endif
    ldrb r2, [r1, #7]
    ands r2, r2, #3
    cmp r2, #2
.ifdef TRACE_VOLUME
    beq 4f
    movs r3, #4
    b trace_discard
4:
    ldr r1, =0x2000B410
    movs r3, #5
    strb r3, [r1, #3]
    ldr r1, =UI_STATE
.else
    bne discard_event
.endif
    movs r2, #1
    strb r2, [r1, #0x13]       // Don't consume the step just to wake the LCD.
    subs r0, #0x80
    b dispatch_event
.ifdef TRACE_VOLUME
trace_discard:
    ldr r1, =0x2000B410
    strb r3, [r1, #3]
.endif
discard_event:
    movs r0, #0
dispatch_event:
    ldr r12, =KNOB_HANDLE
    bx r12

// Replaces the two original instructions loading the PC volume
// arguments. LO SE uses the knob level only; leave the mute argument alone.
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
    ands r0, r0, #3
    cmp r0, #2
    bne 1f
    movs r6, #0
    mov.w r10, #0
1:
    bx lr

.ltorg
.ifdef TRACE_VOLUME
.include "m79-volume-trace.s"
.endif
.endif
.endif

// A unit may already have fixed LO saved from the stock firmware.
// Keep the other flags and migrate that saved mode to adjustable LO SE.
.global restore_output_without_fixed_lo
.thumb_func
restore_output_without_fixed_lo:
    bic r1, r0, #0x10
    cmp r1, #1
    it eq
    addeq r0, #1
    ldr r1, =UI_STATE
    strb r0, [r1, #7]
    bx lr

.ifdef REMOTE_OUTPUT
.include "m79-remote-output.s"
.endif

.ifdef READBACK_PROTOTYPE
.include "m79-readback-prototype.s"
.endif

.ifdef READBACK_DIRECTION_EXPERIMENT
.include "m79-readback-direction-experiment.s"
.endif

.ifdef READBACK_NACK_EXPERIMENT
.include "m79-readback-nack-experiment.s"
.endif

.ltorg
