import Foundation
import IOKit.hid

// Passive normal-mode HID input monitor: no output or feature reports.
let manager = IOHIDManagerCreate(kCFAllocatorDefault, 0)
IOHIDManagerSetDeviceMatching(manager, [
    kIOHIDVendorIDKey: 0x2972, kIOHIDProductIDKey: 0x0099
] as CFDictionary)
guard IOHIDManagerOpen(manager, 0) == kIOReturnSuccess,
      let devices = IOHIDManagerCopyDevices(manager) as? Set<IOHIDDevice>,
      devices.count == 1, let device = devices.first,
      IOHIDDeviceOpen(device, 0) == kIOReturnSuccess else {
    fputs("HID normal do K11 não encontrado ou indisponível\n", stderr)
    exit(1)
}
let buffer = UnsafeMutablePointer<UInt8>.allocate(capacity: 256)
let onReport: IOHIDReportCallback = { _, result, _, _, reportID, report, count in
    guard result == kIOReturnSuccess else {
        print("Erro de relatório: \(result)"); fflush(stdout); return
    }
    let bytes = UnsafeBufferPointer(start: report, count: count)
    let hex = bytes.map { String(format: "%02X", $0) }.joined(separator: " ")
    print("INPUT id=\(reportID) tamanho=\(count): \(hex)")
    fflush(stdout)
}
IOHIDDeviceRegisterInputReportCallback(device, buffer, 256, onReport, nil)
IOHIDDeviceScheduleWithRunLoop(device, CFRunLoopGetCurrent(), CFRunLoopMode.defaultMode.rawValue)
print("Escuta HID passiva iniciada por 120 segundos; nenhum comando enviado.")
fflush(stdout)
CFRunLoopRunInMode(CFRunLoopMode.defaultMode, 120, false)
IOHIDDeviceUnscheduleFromRunLoop(device, CFRunLoopGetCurrent(), CFRunLoopMode.defaultMode.rawValue)
IOHIDDeviceClose(device, 0)
IOHIDManagerClose(manager, 0)
buffer.deallocate()
print("Escuta encerrada.")
