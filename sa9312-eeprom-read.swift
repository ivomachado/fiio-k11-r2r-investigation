import Foundation
import IOKit.hid
import CryptoKit

// K11 R2R: EEPROM read operations only, fixed address 0xa0, no EEPROM
// data-write or alternate device addresses. --dump reads 0000..7fff;
// --dump-upper reads 8000..ffff. Random reads include address-pointer traffic.
// Mismatched sequence reports are ignored; bad size or timeout aborts.
let args = CommandLine.arguments
guard args.count == 2 && args[1] == "--check" ||
      args.count == 3 && (args[1] == "--dump" || args[1] == "--dump-upper") else {
    fputs("Uso: sa9312-eeprom-read --check | --dump novo-arquivo.bin | --dump-upper novo-arquivo.bin\n", stderr); exit(1)
}
let manager = IOHIDManagerCreate(kCFAllocatorDefault, 0)
IOHIDManagerSetDeviceMatching(manager, [
    kIOHIDVendorIDKey: 0x2972, kIOHIDProductIDKey: 0x0099
] as CFDictionary)
guard IOHIDManagerOpen(manager, 0) == kIOReturnSuccess,
      let devices = IOHIDManagerCopyDevices(manager) as? Set<IOHIDDevice>,
      devices.count == 1, let device = devices.first else {
    fputs("Esperado exatamente um K11 em modo normal.\n", stderr); exit(1)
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
func readEEPROM(_ address: Int, _ length: Int) throws -> [UInt8] {
    guard (0..<0x10000).contains(address), (1...16).contains(length),
          address + length <= 0x10000 else { throw NSError(domain: "invalid-address", code: 1) }
    // Pump pending unsolicited input before each request; do not confuse it with an answer.
    CFRunLoopRunInMode(CFRunLoopMode.defaultMode, 0.001, false)
    inbox.reports.removeAll()
    let seq = sequence
    sequence = sequence >= 0xfb ? 1 : sequence + 1
    let report: [UInt8] = [1, seq, 0x12, 0xe4, 0xa0,
                           UInt8((address >> 8) & 0xff), UInt8(address & 0xff),
                           UInt8(length), 0, 0, 0, 0, 0, 0, 0, 0]
    let status = report.withUnsafeBufferPointer {
        IOHIDDeviceSetReport(device, kIOHIDReportTypeOutput, 1, $0.baseAddress!, report.count)
    }
    guard status == kIOReturnSuccess else { throw NSError(domain: "set-report", code: Int(status)) }
    let until = Date().addingTimeInterval(3)
    while Date() < until {
        while !inbox.reports.isEmpty {
            let (id, raw) = inbox.reports.removeFirst()
            guard id == 1, raw.count == 32, raw[0] == 1 else {
                throw NSError(domain: "unexpected-report", code: address)
            }
            if raw[7] != seq {
                print(String(format: "Ignorando relatório de sequência %02X (esperada %02X)", raw[7], seq))
                continue
            }
            guard raw[8] == UInt8(length), 9 + length <= raw.count else {
                throw NSError(domain: "response-mismatch", code: address)
            }
            return Array(raw[9..<(9 + length)])
        }
        CFRunLoopRunInMode(CFRunLoopMode.defaultMode, 0.05, true)
    }
    throw NSError(domain: "timeout", code: address)
}
do {
    if args[1] == "--check" {
        for address in [0, 16, 0x7ff0] {
            let b = try readEEPROM(address, 16)
            print(String(format: "%04X", address), "length=\(b.count)",
                  "sha256=" + SHA256.hash(data: Data(b)).map { String(format:"%02x", $0) }.joined())
        }
    } else {
        let url = URL(fileURLWithPath: args[2])
        guard !FileManager.default.fileExists(atPath: url.path) else { throw NSError(domain: "output-exists", code: 1) }
        var data = Data()
        let start = args[1] == "--dump-upper" ? 0x8000 : 0
        let end = start + 0x8000
        for address in stride(from: start, to: end, by: 16) {
            data.append(contentsOf: try readEEPROM(address, 16))
            if address % 4096 == 0 { print(String(format:"Lido 0x%04X–0x%04X", start, address + 15)); fflush(stdout) }
        }
        guard data.count == 0x8000 else { throw NSError(domain: "short-dump", code: data.count) }
        try data.write(to: url, options: [.withoutOverwriting])
        print("SHA-256:", SHA256.hash(data: data).map { String(format:"%02x", $0) }.joined())
        print("Salvo:", url.path)
    }
} catch {
    fputs("Leitura abortada: \(error)\n", stderr)
    exit(1)
}
