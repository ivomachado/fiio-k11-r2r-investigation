import Foundation
import IOKit.hid
import CryptoKit

// macOS IOHID implementation of the FiiO K11 R2R M79 updater protocol.
// --query is read-only; --flash accepts only the specifically authorized image below.
let base: UInt32 = 0x08008000
let size = 194172
let expectedImageHash = "db94c39396d192dd102b6cd4126d18d38368cd7e139980b30e999575aee5866f"

final class Inbox {
    var reports: [[UInt8]] = []
}
let inbox = Inbox()
let callback: IOHIDReportCallback = { context, result, _, _, reportID, report, length in
    guard result == kIOReturnSuccess, reportID == 2, let context = context else { return }
    let box = Unmanaged<Inbox>.fromOpaque(context).takeUnretainedValue()
    var bytes = Array(UnsafeBufferPointer(start: report, count: length))
    // IOHID may include the report ID in the buffer in addition to reportID.
    if bytes.count == 17 && bytes.first == 2 { bytes.removeFirst() }
    box.reports.append(bytes)
}

func fail(_ text: String) -> Never {
    fputs("ERRO: \(text)\n", stderr)
    exit(1)
}

func property(_ device: IOHIDDevice, _ key: String) -> Int? {
    (IOHIDDeviceGetProperty(device, key as CFString) as? NSNumber)?.intValue
}

func waitReport(_ seconds: TimeInterval) -> [UInt8] {
    let until = Date().addingTimeInterval(seconds)
    while Date() < until {
        if !inbox.reports.isEmpty { return inbox.reports.removeFirst() }
        CFRunLoopRunInMode(CFRunLoopMode.defaultMode, 0.02, false)
    }
    fail("sem resposta do bootloader; não suponha que o comando falhou. Mantenha energia e UPDATE.")
}

func send(_ device: IOHIDDevice, _ command: UInt8, _ payload: [UInt8] = []) {
    guard payload.count <= 62 else { fail("payload excessivo") }
    var frame = [UInt8](repeating: 0, count: 64)
    frame[0] = 1; frame[1] = command
    frame.replaceSubrange(2..<(2 + payload.count), with: payload)
    let result = frame.withUnsafeBufferPointer {
        IOHIDDeviceSetReport(device, kIOHIDReportTypeOutput, 1, $0.baseAddress!, frame.count)
    }
    guard result == kIOReturnSuccess else { fail(String(format: "IOHIDSetReport: 0x%08x", result)) }
}

func le32(_ n: UInt32) -> [UInt8] {
    (0..<4).map { UInt8(truncatingIfNeeded: n >> (8 * $0)) }
}

let args = CommandLine.arguments
guard args.count == 2 || args.count == 3 else { fail("uso: fiio-iap --query | --flash imagem.bin") }
guard args[1] == "--query" || (args[1] == "--flash" && args.count == 3) else { fail("argumentos inválidos") }
var image: [UInt8] = []
if args[1] == "--flash" {
    guard let data = try? Data(contentsOf: URL(fileURLWithPath: args[2])) else { fail("imagem inacessível") }
    let hash = SHA256.hash(data: data).map { String(format: "%02x", $0) }.joined()
    guard data.count == size && hash == expectedImageHash else { fail("tamanho ou SHA-256 da imagem binária inesperado") }
    image = Array(data)
}

let manager = IOHIDManagerCreate(kCFAllocatorDefault, IOOptionBits(kIOHIDOptionsTypeNone))
IOHIDManagerSetDeviceMatching(manager, [
    kIOHIDVendorIDKey: 0x28e9, kIOHIDProductIDKey: 0x028b
] as CFDictionary)
guard IOHIDManagerOpen(manager, IOOptionBits(kIOHIDOptionsTypeNone)) == kIOReturnSuccess,
      let set = IOHIDManagerCopyDevices(manager) as? Set<IOHIDDevice>, set.count == 1,
      let device = set.first else { fail("esperado exatamente um GD32 28e9:028b") }
guard property(device, kIOHIDMaxOutputReportSizeKey) == 64,
      property(device, kIOHIDMaxInputReportSizeKey) == 17 else {
    fail("tamanhos dos relatórios não conferem")
}
guard IOHIDDeviceOpen(device, IOOptionBits(kIOHIDOptionsTypeNone)) == kIOReturnSuccess else { fail("não foi possível abrir HID") }
let buffer = UnsafeMutablePointer<UInt8>.allocate(capacity: 64)
defer {
    IOHIDDeviceUnscheduleFromRunLoop(device, CFRunLoopGetCurrent(), CFRunLoopMode.defaultMode.rawValue)
    IOHIDDeviceClose(device, IOOptionBits(kIOHIDOptionsTypeNone))
    IOHIDManagerClose(manager, IOOptionBits(kIOHIDOptionsTypeNone))
    buffer.deallocate()
}
IOHIDDeviceRegisterInputReportCallback(device, buffer, 64, callback, Unmanaged.passUnretained(inbox).toOpaque())
IOHIDDeviceScheduleWithRunLoop(device, CFRunLoopGetCurrent(), CFRunLoopMode.defaultMode.rawValue)
send(device, 5)
let address = waitReport(5)
guard address.count >= 4, Array(address.prefix(4)) == le32(base) else {
    fail("endereço mínimo inesperado: \(address)")
}
print("GD32 28e9:028b; endereço mínimo 0x08008000; relatórios 64/17.")
fflush(stdout)
if args[1] == "--query" { exit(0) }

let pages = (size + 2047) / 2048
guard pages == 95 else { fail("contagem de páginas inesperada") }
print("Apagando 95 páginas em 0x08008000; não desconecte.")
fflush(stdout)
send(device, 2, le32(base) + [UInt8(pages)] + le32(UInt32(size)))
let erased = waitReport(30)
guard erased.first == 1 else { fail("ACK de apagamento inesperado: \(erased)") }
print("ACK 02 01; enviando \(size) bytes.")
fflush(stdout)
var offset = 0
while offset < image.count {
    let end = min(offset + 62, image.count)
    send(device, 3, Array(image[offset..<end]))
    offset = end
    // Pump the run loop so a fast final response is buffered, not lost.
    CFRunLoopRunInMode(CFRunLoopMode.defaultMode, 0, false)
    if offset % (62 * 256) == 0 { print("\(offset)/\(size)"); fflush(stdout) }
}
let status = waitReport(30)
guard status.first == 2 else { fail("status final inesperado: \(status)") }
print("ACK 02 02 recebido; flash não foi lida de volta. Saia por RETURN.")
