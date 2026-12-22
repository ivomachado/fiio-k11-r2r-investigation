import Foundation
import IOKit.hid

// Only after specific authorization and installation of the named candidate.
// The running GD32 firmware cannot be identified. A HID response is not proof
// of execution; the tool never retries a toggle or step.
let args = CommandLine.arguments
let candidate = args.count > 1 ? args[1] : ""
let action = args.count > 2 ? args[2] : ""
let exactLevel = args.count == 4 ? UInt8(args[3]) : nil
let outputActions = ["po", "lo-se"]
let toggleActions = outputActions + ["toggle"]
let stepActions = toggleActions + ["up", "down"]
let stepCandidates = ["--installed-remote-steps-candidate", "--installed-readback-candidate",
                      "--installed-readback-guard-candidate", "--installed-readback-nack-candidate",
                      "--installed-exact-volume-candidate"]
let allowedCommand = args.count == 3 &&
    ((candidate == "--installed-remote-output-candidate" && outputActions.contains(action)) ||
     (candidate == "--installed-remote-toggle-candidate" && toggleActions.contains(action)) ||
     (stepCandidates.contains(candidate) && stepActions.contains(action)))
let allowedExact = candidate == "--installed-exact-volume-candidate" &&
    action == "set" && exactLevel != nil && exactLevel! <= 99
guard allowedCommand || allowedExact else {
    fputs("Uso: sa9312-select-output <candidato-instalado> po|lo-se|toggle|up|down\n     sa9312-select-output --installed-exact-volume-candidate set 0..99\n", stderr)
    exit(1)
}
let values: [String: UInt8] = ["po": 0xa1, "lo-se": 0xa2, "toggle": 0xa3, "up": 0xa4, "down": 0xa5]
let value = allowedExact ? exactLevel! : values[action]!
let check: [UInt8] = [1, 0x71, 0x12, 0xe4, 0xa0, 0, 0, 8, 0, 0, 0, 0, 0, 0, 0, 0]
let request: [UInt8] = [1, 0x72, 0x11, 0x98, 0xd6, 0x7f, 0, 1, value, 0, 0, 0, 0, 0, 0, 0]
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
func exchange(_ report: [UInt8], seq: UInt8, length: UInt8) throws {
    CFRunLoopRunInMode(.defaultMode, 0.01, false)
    inbox.reports.removeAll()
    let status = report.withUnsafeBufferPointer {
        IOHIDDeviceSetReport(device, kIOHIDReportTypeOutput, 1, $0.baseAddress!, report.count)
    }
    guard status == kIOReturnSuccess else { throw NSError(domain: "set-report", code: Int(status)) }
    print("Enviado:", hex(report))
    let deadline = Date().addingTimeInterval(3)
    while Date() < deadline {
        while !inbox.reports.isEmpty {
            let (id, raw) = inbox.reports.removeFirst()
            guard id == 1, raw.count == 32, raw[0] == 1 else {
                throw NSError(domain: "unexpected-report", code: Int(id))
            }
            if raw[7] != seq { continue }
            guard raw[8] == length else { throw NSError(domain: "response-length", code: Int(raw[8])) }
            if seq == 0x71 && Array(raw[9..<12]) != [0x57, 0x54, 0x43] {
                throw NSError(domain: "wrong-eeprom-header", code: 1)
            }
            print("Resposta:", hex(raw))
            return
        }
        CFRunLoopRunInMode(.defaultMode, 0.05, true)
    }
    throw NSError(domain: "response-timeout", code: Int(seq))
}
do {
    try exchange(check, seq: 0x71, length: 8)
    try exchange(request, seq: 0x72, length: 0)
    print("Resposta HID recebida; confirme a saída no visor. Não há leitura de estado.")
} catch {
    fputs("Abortado sem repetição: \(error)\n", stderr); exit(1)
}
