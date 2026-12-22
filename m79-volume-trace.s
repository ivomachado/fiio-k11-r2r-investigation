// Trace bytes above initial MSP, cleared by extended startup zero-fill.
// Display H Q D R I O S: hook calls, successful queue sends, remote dispatches,
// last dispatch result, input, output mode, UI screen (first three modulo 10).
.global display_volume_trace
.thumb_func
display_volume_trace:
    push {r0, r1, r2, r3, r4, lr}
    sub sp, #8
    ldr r4, =0x2000B410
    ldrb r1, [r4, #7]
    adds r1, #1
    cmp r1, #25
    it eq
    moveq r1, #0
    strb r1, [r4, #7]
    cbnz r1, 2f
    ldr r1, =UI_MENU
    ldrb r2, [r1]
    cbnz r2, 2f
    ldrb r2, [r1, #1]
    subs r2, #1
    cmp r2, #1
    bhi 2f
    ldr r1, =0x2000038C
    ldrb r1, [r1]
    cbnz r1, 2f
    movs r2, #0
    adr r3, trace_hex
1:
    ldrb r1, [r4, r2]
    and r1, r1, #15
    ldrb r1, [r3, r1]
    strb r1, [sp, r2]
    adds r2, #1
    cmp r2, #7
    blo 1b
    movs r1, #0
    strb r1, [sp, #7]
    ldr r1, =UI_STATE
    ldr r1, [r1, #0x48]
    mov r0, sp
    blx r1
2:
    add sp, #8
    pop.w {r0, r1, r2, r3, r4, lr}
    ldr r12, =0x0801F745
    bx r12
.balign 4
trace_hex:
    .ascii "0123456789ABCDEF"
.ltorg
