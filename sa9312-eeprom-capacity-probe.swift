import Foundation
import IOKit.hid
import CryptoKit

// Read-only EEPROM command at fixed target 0xA0. This probes five 16-byte
// addresses above the 32 KiB dump; it does not establish physical capacity.
// No data-write, erase, update, arbitrary address, or automatic retry.
let args = CommandLine.arguments
guard args.count == 2, args[1] == "--read-fixed-offsets" else {
    fputs("Uso: sa9312-eeprom-capacity-probe --read-fixed-offsets\n", stderr); exit(1)
}
let expectedHash = "71c0fd882d40cafd5435a0c08438bd420f09264c81c37fb82660c799dacb4605"
let here = URL(fileURLWithPath: FileManager.default.currentDirectoryPath)
guard let backup = try? Data(contentsOf: here.appendingPathComponent("sa9312-k11-eeprom-read1.bin")),
      backup.count == 0x8000,
      SHA256.hash(data: backup).map({ String(format: "%02x", $0) }).joined() == expectedHash else {
    fputs("Backup de referência inesperado; nenhum comando enviado.\n", stderr); exit(1)
}
let manager = IOHIDManagerCreate(kCFAllocatorDefault, 0)
IOHIDManagerSetDeviceMatching(manager, [
    kIOHIDVendorIDKey: 0x2972, kIOHIDProductIDKey: 0x0099
] as CFDictionary)
guard IOHIDManagerOpen(manager, 0) == kIOReturnSuccess,
      let devices = IOHIDManagerCopyDevices(manager) as? Set<IOHIDDevice>,
      devices.count == 1, let device = devices.first else {
    fputs("Esperado exatamente um K11 em modo normal; nenhum comando enviado.\n", stderr); exit(1)
}
let expected = "050c0901a1018501150026ff000900750195018102090075019501810209007501950181020900750195018102090075019501810209007501950181020900750195018102090075019501810209007508951e810226ff0009007508950f9102c00600ff0901a1018502150026ff00750895400901b101c0"
guard let descriptor = IOHIDDeviceGetProperty(device, kIOHIDReportDescriptorKey as CFString) as? Data,
      descriptor.map({ String(format: "%02x", $0) }).joined() == expected,
      (IOHIDDeviceGetProperty(device, kIOHIDMaxOutputReportSizeKey as CFString) as? NSNumber)?.intValue == 16,
      IOHIDDeviceOpen(device, 0) == kIOReturnSuccess else {
    fputs("Descritor inesperado ou HID inacessível; nenhum comando enviado.\n", stderr); exit(1)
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
var sequence: UInt8 = 1
func readFixed(_ address: Int) throws -> [UInt8] {
    let allowed = [0x0000, 0x1000, 0x2500, 0x4000, 0x7ff0,
                   0x8000, 0x9000, 0xa500, 0xc000, 0xfff0]
    guard allowed.contains(address) else { throw NSError(domain: "not-fixed-address", code: address) }
    CFRunLoopRunInMode(.defaultMode, 0.005, false)
    inbox.reports.removeAll()
    let seq = sequence
    sequence += 1
    let report: [UInt8] = [1, seq, 0x12, 0xe4, 0xa0, UInt8(address >> 8),
                           UInt8(address & 0xff), 16, 0, 0, 0, 0, 0, 0, 0, 0]
    let result = report.withUnsafeBufferPointer {
        IOHIDDeviceSetReport(device, kIOHIDReportTypeOutput, 1, $0.baseAddress!, report.count)
    }
    guard result == kIOReturnSuccess else { throw NSError(domain: "set-report", code: Int(result)) }
    let deadline = Date().addingTimeInterval(3)
    while Date() < deadline {
        while !inbox.reports.isEmpty {
            let (id, raw) = inbox.reports.removeFirst()
            guard id == 1, raw.count == 32, raw[0] == 1 else {
                throw NSError(domain: "unexpected-report", code: Int(id))
            }
            if raw[7] != seq { continue }
            guard raw[8] == 16 else { throw NSError(domain: "length-mismatch", code: Int(raw[8])) }
            return Array(raw[9..<25])
        }
        CFRunLoopRunInMode(.defaultMode, 0.05, true)
    }
    throw NSError(domain: "timeout", code: address)
}
do {
    for low in [0x0000, 0x1000, 0x2500, 0x4000, 0x7ff0] {
        let observed = try readFixed(low)
        guard observed == Array(backup[low..<(low + 16)]) else {
            throw NSError(domain: "reference-mismatch", code: low)
        }
        let high = low + 0x8000
        let comparison = try readFixed(high)
        let hash = SHA256.hash(data: Data(comparison)).map { String(format: "%02x", $0) }.joined()
        print(String(format: "%04X vs %04X:", high, low),
              comparison == observed ? "igual" : "diferente", "SHA-256", hash)
        fflush(stdout)
    }
    print("Conclusão limitada: igualdade ou espelhamento não prova capacidade física.")
} catch {
    fputs("Abortado sem repetição: \(error)\n", stderr); exit(1)
}
