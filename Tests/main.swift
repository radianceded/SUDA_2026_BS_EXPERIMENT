import AppKit
import CoreGraphics

func check(_ condition: @autoclosure () -> Bool, _ description: String) {
    guard condition() else {
        FileHandle.standardError.write(Data(("FAIL " + description + "\n").utf8))
        exit(1)
    }
    print("PASS", description)
}
let app = NSApplication.shared
app.setActivationPolicy(.accessory)
app.finishLaunching()
guard let screen = NSScreen.main else { fatalError("测试需要图形桌面") }
let panel = try FrogPanel(in: screen.visibleFrame, assets: URL(fileURLWithPath: CommandLine.arguments[1]))
panel.orderFrontRegardless()
let frog = panel.contentView as! FrogView
check(panel.isVisible && !panel.isOpaque && panel.level == .floating && !panel.hidesOnDeactivate, "visible transparent floating panel")
check(panel.styleMask.contains(.nonactivatingPanel) && panel.collectionBehavior.contains(.canJoinAllSpaces), "nonactivating panel across Spaces")
let start = panel.frame.origin
let center = NSPoint(x: panel.frame.midX, y: panel.frame.midY)
let windowID = panel.windowNumber
var eventSerial = 0
func send(_ type: NSEvent.EventType, at global: NSPoint) {
    eventSerial += 1
    let e = NSEvent.mouseEvent(with: type, location: panel.convertPoint(fromScreen: global),
        modifierFlags: [], timestamp: ProcessInfo.processInfo.systemUptime, windowNumber: windowID,
        context: nil, eventNumber: eventSerial, clickCount: 1, pressure: 1)!
    panel.sendEvent(e)
}
func settle(_ duration: TimeInterval) { RunLoop.main.run(until: Date(timeIntervalSinceNow: duration)) }
let moved = NSPoint(x: center.x - 55, y: center.y + 36)
send(.leftMouseDown, at: center)
send(.leftMouseDragged, at: moved)
send(.leftMouseUp, at: moved)
check(abs(panel.frame.minX - start.x + 55) < 1 && abs(panel.frame.minY - start.y - 36) < 1, "drag moves panel with pointer")
check(!frog.waving, "release after drag stays idle")
send(.leftMouseDown, at: moved)
let wobble = NSPoint(x: moved.x + 1, y: moved.y + 1)
send(.leftMouseDragged, at: wobble)
send(.leftMouseUp, at: wobble)
check(frog.waving, "click with slight jitter starts wave")
settle(0.24)
check(frog.waving && frog.frameIndex > 0, "animation advances")
send(.leftMouseDown, at: moved)
send(.leftMouseUp, at: moved)
check(frog.waving && frog.frameIndex == 0, "second click restarts wave")
settle(2.0)
check(!frog.waving && frog.frameIndex == 0, "wave returns to idle")
send(.leftMouseDown, at: moved)
send(.leftMouseDragged, at: center)
send(.leftMouseDragged, at: moved)
send(.leftMouseUp, at: moved)
check(!frog.waving, "out-and-back drag is not a click")
panel.orderOut(nil)
