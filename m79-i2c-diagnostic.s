// Eight bytes added to M79's startup zero-fill region, above the initial MSP.
.equ DIAGNOSTIC,       0x2000B410
.equ VOLUME_COUNT,    4
.equ DISPLAY_DIVIDER, 5
.equ DELAY,           0x0801F745
.equ DISPLAY_BUSY,    0x2000038C

// The I2C ISR put (payload length + 1) in byte zero. Preserve its caller's
// original buffer pointer and length. Publish the count and first pair in
// one aligned store so the display task cannot read a torn I2C snapshot.
.global record_i2c_write
.thumb_func
record_i2c_write:
    mov r4, r0
    ldrb r6, [r4]
    cmp r6, #2
    blo 2f
    ldr r1, =DIAGNOSTIC
    ldrb r2, [r1]
    adds r2, #1
    cmp r2, #100
    it eq
    moveq r2, #0
    ldrb r3, [r4, #1]
    orr r2, r2, r3, lsl #8
    cmp r6, #3
    blo 1f
    ldrb r3, [r4, #2]
    orr r2, r2, r3, lsl #16
1:
    str r2, [r1]
2:
    bx lr

.global record_left_volume
.thumb_func
record_left_volume:
    ldrb r1, [r0, #7]
    strb r1, [r0, #9]
    b count_volume

.global record_right_volume
.thumb_func
record_right_volume:
    ldrb r1, [r0, #9]
    strb r1, [r0, #7]
count_volume:
    ldr r2, =DIAGNOSTIC
    ldrb r3, [r2, #VOLUME_COUNT]
    adds r3, #1
    cmp r3, #10
    it eq
    moveq r3, #0
    strb r3, [r2, #VOLUME_COUNT]
    bx lr

// Called by the display task before its normal delay. Draw at most once
// per 25 passes and only on the normal volume/playback screens.
.global display_diagnostic_then_delay
.thumb_func
display_diagnostic_then_delay:
    ldr r1, =DIAGNOSTIC
    ldrb r2, [r1, #DISPLAY_DIVIDER]
    adds r2, #1
    cmp r2, #25
    it eq
    moveq r2, #0
    strb r2, [r1, #DISPLAY_DIVIDER]
    cbnz r2, delay
    ldr r2, =DISPLAY_BUSY
    ldrb r2, [r2]
    cbnz r2, delay
    ldr r2, =UI_MENU
    ldrb r3, [r2]
    cbnz r3, delay
    ldrb r2, [r2, #1]
    subs r2, #1
    cmp r2, #1
    bhi delay

    push {r0, lr}
    sub sp, #8
    ldr r2, [r1]
    ldrb r3, [r1, #VOLUME_COUNT]
    adds r3, #'0'
    strb r3, [sp, #2]

    // RRVHHHH: receive count (decimal), volume count, first two bytes (hex).
    uxtb r3, r2
    movs r1, #10
    udiv r0, r3, r1
    mls r3, r0, r1, r3
    adds r0, #'0'
    adds r3, #'0'
    strb r0, [sp, #0]
    strb r3, [sp, #1]

    adr r1, hex_digits
    movs r3, #3
hex_pair:
    ubfx r0, r2, #12, #4
    ldrb r0, [r1, r0]
    strb r0, [sp, r3]
    adds r3, #1
    ubfx r0, r2, #8, #4
    ldrb r0, [r1, r0]
    strb r0, [sp, r3]
    adds r3, #1
    lsrs r2, #8
    cmp r3, #7
    blo hex_pair
    movs r0, #0
    strb r0, [sp, #7]

    ldr r1, =UI_STATE
    ldr r1, [r1, #0x48]
    mov r0, sp
    blx r1
    add sp, #8
    pop.w {r0, lr}
delay:
    ldr r12, =DELAY
    bx r12

.balign 4
hex_digits:
    .ascii "0123456789ABCDEF"
.ltorg
