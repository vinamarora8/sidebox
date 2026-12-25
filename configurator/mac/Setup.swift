import Foundation
import IOKit
import IOKit.serial

/// What the page has to know to walk the user through setting up a new board. Which step that makes
/// is up to the page (setup.js).
struct Setup: Equatable {
    /// No sidebox has ever connected to this Mac.
    var isFirst = false
    /// The firmware is on the board, but it hasn't connected since.
    var isInstalled = false
    var devices = Devices()
    var installing: Progress?
    var failure: Failure?
    /// macOS doesn't let the helper run until the user allows it.
    var helperOff = false

    struct Progress: Equatable {
        var percent: Int?  // nil while the board is being checked
    }

    struct Failure: Equatable {
        let port: String
        let event: Firmware.Event
    }

    /// The board's firmware and the helper both work, so there's nothing left to set up.
    mutating func finish() {
        isFirst = false
        isInstalled = false
    }

    var forPage: [String: Any] {
        var shown: [String: Any] = [
            "first": isFirst, "installed": isInstalled, "boards": devices.boards,
            "sidebox": devices.sidebox, "helperOff": helperOff,
        ]
        if let installing {
            shown["installing"] = ["percent": installing.percent as Any? ?? NSNull()]
        }
        if let failure {
            let event = failure.event
            shown["failure"] = [
                "port": failure.port, "reason": event.reason ?? "failed",
                "found": event.found ?? "", "error": event.error ?? "",
                "details": event.details ?? "",
            ]
        }
        return shown
    }
}

/// What's plugged in. macOS knows that by itself: opening a port would restart the board behind it.
struct Devices: Equatable {
    /// Ports with the USB chip of the board's USB TO UART. Other devices can have the same one.
    var boards: [String] = []
    /// Firmware that's ours has this name over USB OTG.
    var sidebox = false

    // The same as in flash.py and link.py, in host/sidebox_host/
    private static let bridge = (vendor: 0x1A86, product: 0x55D3)
    private static let name = "sidebox"

    static func current() -> Devices {
        var devices = Devices()
        var ports: io_iterator_t = 0
        let serial = IOServiceMatching(kIOSerialBSDServiceValue)
        guard IOServiceGetMatchingServices(kIOMainPortDefault, serial, &ports) == KERN_SUCCESS
        else { return devices }
        defer { IOObjectRelease(ports) }
        while case let port = IOIteratorNext(ports), port != 0 {
            defer { IOObjectRelease(port) }
            // From the port itself, or from the USB device that it belongs to
            func property(_ name: String) -> Any? {
                IORegistryEntrySearchCFProperty(
                    port, kIOServicePlane, name as CFString, nil,
                    IOOptionBits(kIORegistryIterateRecursively | kIORegistryIterateParents))
            }
            if property("USB Product Name") as? String == name { devices.sidebox = true }
            if property("idVendor") as? Int == bridge.vendor,
                property("idProduct") as? Int == bridge.product,
                let path = property(kIOCalloutDeviceKey) as? String
            {
                devices.boards.append(path)
            }
        }
        devices.boards.sort()
        return devices
    }
}
