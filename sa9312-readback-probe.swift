import Foundation
import IOKit.hid

// Experimental: only for the separately authorized readback candidate.
// The first read can disturb the GD32 I²C state if the bus events differ
// from the offline hypothesis. Never retry automatically.
let args = CommandLine.arguments
guard (args.count == 2 || (args.count == 3 && (args[2] == "--active-only" || args[2] == "--state-only" || args[2] == "--state-only-10"))),
      (args[1] == "--installed-readback-nack-candidate" || args[1] == "--installed-exact-volume-candidate") else {
    fputs("Uso: sa9312-readback-probe --installed-readback-nack-candidate|--installed-exact-volume-candidate [--active-only|--state-only|--state-only-10]\n", stderr)
    exit(1)
}
let activeOnly = args.count == 3 && args[2] == "--active-only"
// For separating GD32 readback from EEPROM preflight during diagnosis only.
// The normal descriptor check remains, but there is no positive I²C control.
let stateOnly = args.count == 3 && (args[2] == "--state-only" || args[2] == "--state-only-10")
let count = args.count == 3 && args[2] == "--state-only-10" ? 10 : 1
let check: [UInt8] = [1, 0x71, 0x12, 0xe4, 0xa0, 0, 0, 8, 0, 0, 0, 0, 0, 0, 0, 0]
let request: [UInt8] = [1, 0x72, 0x12, 0xe4, 0xd6, 0xc3, 0x3c, 8, 0, 0, 0, 0, 0, 0, 0, 0]
func hex(_ data: [UInt8]) -> String { data.map { String(format: "%02X", $0) }.joined(separator: " ") }

let manager = IOHIDManagerCreate(kCFAllocatorDefault, 0)
IOHIDManagerSetDeviceMatching(manager, [
    kIOHIDVendorIDKey: 0x2972, kIOHIDProductIDKey: 0x0099
] as CFDictionary)
guard IOHIDManagerOpen(manager, 0) == kIOReturnSuccess,
      let devices = IOHIDManagerCopyDevices(manager) as? Set<IOHIDDevice>,
      devices.count == 1, let device = devices.first else {
    fputs("Esperado exatamente um K11 em modo normal; nenhum relatório enviado.\n", stderr); exit(1)
}
let expected = "050c0901a1018501150026ff000900750195018102090075019501810209007501950181020900750195018102090075019501810209007501950181020900750195018102090075019501810209007508951e810226ff0009007508950f9102c00600ff0901a1018502150026ff00750895400901b101c0"
guard let descriptor = IOHIDDeviceGetProperty(device, kIOHIDReportDescriptorKey as CFString) as? Data,
      descriptor.map({ String(format: "%02x", $0) }).joined() == expected,
      (IOHIDDeviceGetProperty(device, kIOHIDMaxOutputReportSizeKey as CFString) as? NSNumber)?.intValue == 16,
      IOHIDDeviceOpen(device, 0) == kIOReturnSuccess else {
    fputs("Descritor inesperado ou HID inacessível; nenhum relatório enviado.\n", stderr); exit(1)
}
final class Inbox { var reports: [(UInt32, [UInt8])] = [] }
let inbox = Inbox()
let buffer = UnsafeMutablePointer<UInt8>.allocate(capacity: 256)
let callback: IOHIDReportCallback = { ctx, result, _, _, id, bytes, length in
    guard result == kIOReturnSuccess, let ctx = ctx else { return }
    Unmanaged<Inbox>.fromOpaque(ctx).takeUnretainedValue().reports.append(
        (id, Array(UnsafeBufferPointer(start: bytes, count: length))))
}
IOHIDDeviceRegisterInputReportCallback(device, buffer, 256, callback, Unmanaged.passUnretained(inbox).toOpaque())
IOHIDDeviceScheduleWithRunLoop(device, CFRunLoopGetCurrent(), CFRunLoopMode.defaultMode.rawValue)
defer {
    IOHIDDeviceUnscheduleFromRunLoop(device, CFRunLoopGetCurrent(), CFRunLoopMode.defaultMode.rawValue)
    IOHIDDeviceClose(device, 0); IOHIDManagerClose(manager, 0); buffer.deallocate()
}
func exchange(_ report: [UInt8], seq: UInt8) throws -> [UInt8] {
    CFRunLoopRunInMode(.defaultMode, 0.01, false)
    inbox.reports.removeAll()
    let status = report.withUnsafeBufferPointer {
        IOHIDDeviceSetReport(device, kIOHIDReportTypeOutput, 1, $0.baseAddress!, report.count)
    }
    guard status == kIOReturnSuccess else { throw NSError(domain: "set-report", code: Int(status)) }
    if !activeOnly { print("Enviado:", hex(report)); fflush(stdout) }
    let deadline = Date().addingTimeInterval(3)
    while Date() < deadline {
        while !inbox.reports.isEmpty {
            let (id, raw) = inbox.reports.removeFirst()
            guard id == 1, raw.count == 32, raw[0] == 1 else {
                throw NSError(domain: "unexpected-report", code: Int(id))
            }
            if raw[7] != seq { continue }
            if !activeOnly { print("Resposta:", hex(raw)) }
            guard raw[8] == 8 else { throw NSError(domain: "response-length", code: Int(raw[8])) }
            return Array(raw[9..<17])
        }
        CFRunLoopRunInMode(.defaultMode, 0.05, true)
    }
    throw NSError(domain: "response-timeout", code: Int(seq))
}
do {
    if !stateOnly {
        let control = try exchange(check, seq: 0x71)
        guard Array(control.prefix(3)) == [0x57, 0x54, 0x43] else {
            throw NSError(domain: "wrong-eeprom-header", code: 1)
        }
    }
    for i in 0..<count {
        if i > 0 { Thread.sleep(forTimeInterval: 2) }
        let seq = UInt8(0x72 + i)
        var currentRequest = request
        currentRequest[1] = seq
        let state = try exchange(currentRequest, seq: seq)
        guard Array(state.prefix(3)) == [0x4b, 0x31, 0x01], state.reduce(0, ^) == 0,
              state[4] <= 99, state[5] <= 99, state[3] & 3 == 0 || state[3] & 3 == 2 else {
            throw NSError(domain: "invalid-status-frame", code: 1,
                          userInfo: [NSLocalizedDescriptionKey: hex(state)])
        }
        let output = state[3] & 3 == 0 ? "PO" : "LO SE"
        if activeOnly {
            let volume = output == "PO" ? state[4] : state[5]
            print("Saída: \(output); volume: \(volume)")
        } else {
            print("Leitura \(i + 1)/\(count): saída \(output); PO \(state[4]); LO SE \(state[5]); entrada \(state[6]); flags \(String(format: "%02X", state[3]))")
            fflush(stdout)
        }
    }
} catch {
    fputs("Abortado sem repetição: \(error)\n", stderr); exit(1)
}
