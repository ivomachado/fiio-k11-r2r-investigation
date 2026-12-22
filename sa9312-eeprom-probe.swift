import Foundation
import IOKit.hid

// One fixed read-only EEPROM probe derived from the FiiO Q11 updater.
// K11 behavior is unverified: no write, erase, alternate address, or retry.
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
final class ResultBox { var reports = 0 }
let box = ResultBox()
let buffer = UnsafeMutablePointer<UInt8>.allocate(capacity: 256)
let callback: IOHIDReportCallback = { context, result, _, _, reportID, report, count in
    guard result == kIOReturnSuccess, let context = context else { return }
    let box = Unmanaged<ResultBox>.fromOpaque(context).takeUnretainedValue()
    box.reports += 1
    let raw = Array(UnsafeBufferPointer(start: report, count: count))
    print("INPUT id=\(reportID), length=\(count):", raw.map { String(format:"%02X", $0) }.joined(separator:" "))
    fflush(stdout)
}
IOHIDDeviceRegisterInputReportCallback(device, buffer, 256, callback, Unmanaged.passUnretained(box).toOpaque())
IOHIDDeviceScheduleWithRunLoop(device, CFRunLoopGetCurrent(), CFRunLoopMode.defaultMode.rawValue)
// Report ID 1 + 15 payload bytes. Sequence 1, read 0x12/e4, EEPROM 0xa0,
// address zero, length eight; remaining payload bytes zero.
let report: [UInt8] = [1, 1, 0x12, 0xe4, 0xa0, 0, 0, 8, 0, 0, 0, 0, 0, 0, 0, 0]
let result = report.withUnsafeBufferPointer {
    IOHIDDeviceSetReport(device, kIOHIDReportTypeOutput, 1, $0.baseAddress!, report.count)
}
print(String(format: "SET_REPORT status=0x%08x; apenas uma tentativa", result))
fflush(stdout)
if result == kIOReturnSuccess {
    let deadline = Date().addingTimeInterval(3)
    while Date() < deadline && box.reports == 0 {
        CFRunLoopRunInMode(CFRunLoopMode.defaultMode, 0.1, false)
    }
}
print("Relatórios de entrada observados: \(box.reports)")
IOHIDDeviceUnscheduleFromRunLoop(device, CFRunLoopGetCurrent(), CFRunLoopMode.defaultMode.rawValue)
IOHIDDeviceClose(device, 0)
IOHIDManagerClose(manager, 0)
buffer.deallocate()
