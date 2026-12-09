import AppKit

final class AppDelegate: NSObject, NSApplicationDelegate {
    private var panel: FrogPanel?

    func applicationDidFinishLaunching(_ notification: Notification) {
        guard let area = NSScreen.main?.visibleFrame, let assets = Bundle.main.resourceURL else {
            NSApp.terminate(nil)
            return
        }
        do {
            let panel = try FrogPanel(in: area, assets: assets)
            self.panel = panel
            panel.orderFrontRegardless()
        } catch {
            NSAlert(error: error).runModal()
            NSApp.terminate(nil)
        }
    }
    func applicationShouldHandleReopen(_ sender: NSApplication, hasVisibleWindows flag: Bool) -> Bool {
        panel?.orderFrontRegardless()
        return true
    }
}
let app = NSApplication.shared
let delegate = AppDelegate()
app.setActivationPolicy(.accessory)
app.delegate = delegate
app.run()
