import AppKit

final class FrogPanel: NSPanel {
    static let side: CGFloat = 152

    init(in area: NSRect, assets: URL) throws {
        let rect = NSRect(x: area.maxX - Self.side - 28, y: area.minY + 24,
                          width: Self.side, height: Self.side)
        let frog = try FrogView(frame: NSRect(origin: .zero, size: rect.size), assets: assets)
        super.init(contentRect: rect, styleMask: [.borderless, .nonactivatingPanel],
                   backing: .buffered, defer: false)
        isOpaque = false
        backgroundColor = .clear
        hasShadow = false
        hidesOnDeactivate = false
        isReleasedWhenClosed = false
        level = .floating
        collectionBehavior = [.canJoinAllSpaces, .fullScreenAuxiliary]
        isMovableByWindowBackground = false
        title = "奶蛙桌宠"
        contentView = frog
        setFrameOrigin(rect.origin)
    }
}

final class FrogView: NSView {
    private let idle, wave: [NSImage]
    private(set) var waving = false
    private(set) var frameIndex = 0
    private var waveTick = 0
    private var timer: Timer?
    private var press: (point: NSPoint, origin: NSPoint)?
    private var dragged = false

    init(frame: NSRect, assets: URL) throws {
        func frames(_ action: String) throws -> [NSImage] {
            try (0..<8).map {
                let url = assets.appendingPathComponent(String(format: "%@-%02d.png", action, $0))
                guard let image = NSImage(contentsOf: url), image.isValid else {
                    throw NSError(domain: "MilkFrog", code: 1, userInfo: [NSLocalizedDescriptionKey: "无法读取动作图片 " + url.lastPathComponent])
                }
                return image
            }
        }
        idle = try frames("idle")
        wave = try frames("wave")
        super.init(frame: frame)
        setAccessibilityElement(true)
        setAccessibilityRole(.button)
        setAccessibilityLabel("奶蛙，按下挥手")
        toolTip = "点击挥手 · 拖动移动 · 右键退出"
        scheduleBlink()
    }
    required init?(coder: NSCoder) { nil }

    override func draw(_ dirtyRect: NSRect) {
        NSColor.clear.setFill()
        bounds.fill(using: .copy)
        NSGraphicsContext.current?.imageInterpolation = .high
        (waving ? wave : idle)[frameIndex].draw(in: bounds)
    }

    private func after(_ seconds: TimeInterval, _ action: @escaping (FrogView) -> Void) {
        timer?.invalidate()
        let next = Timer(timeInterval: seconds, repeats: false) { [weak self] _ in
            if let self = self { action(self) }
        }
        timer = next
        RunLoop.main.add(next, forMode: .common)
    }

    private func scheduleBlink() {
        after(4.0) { $0.blinkFrame() }
    }
    private func blinkFrame() {
        frameIndex = (frameIndex + 1) % idle.count
        needsDisplay = true
        if frameIndex == 0 { scheduleBlink() }
        else { after(0.09) { $0.blinkFrame() } }
    }
    private func startWave() {
        waving = true
        waveTick = 0
        frameIndex = 0
        needsDisplay = true
        after(0.10) { $0.advanceWave() }
    }
    private func advanceWave() {
        waveTick += 1
        if waveTick == wave.count * 2 {
            waving = false
            frameIndex = 0
            scheduleBlink()
        } else {
            frameIndex = waveTick % wave.count
            after(0.10) { $0.advanceWave() }
        }
        needsDisplay = true
    }
    override func accessibilityPerformPress() -> Bool { startWave(); return true }
    override func acceptsFirstMouse(for event: NSEvent?) -> Bool { true }

    override func mouseDown(with event: NSEvent) {
        guard let window = window else { return }
        press = (window.convertPoint(toScreen: event.locationInWindow), window.frame.origin)
        dragged = false
    }
    private func moveIfDragged(_ event: NSEvent) {
        guard let window = window, let press = press else { return }
        let point = window.convertPoint(toScreen: event.locationInWindow)
        let dx = point.x - press.point.x, dy = point.y - press.point.y
        if !dragged && hypot(dx, dy) < 4 { return }
        dragged = true
        var origin = NSPoint(x: press.origin.x + dx, y: press.origin.y + dy)
        if let area = (NSScreen.screens.first { $0.frame.contains(point) } ?? window.screen)?.visibleFrame {
            origin.x = min(max(origin.x, area.minX), area.maxX - bounds.width)
            origin.y = min(max(origin.y, area.minY), area.maxY - bounds.height)
        }
        window.setFrameOrigin(origin)
    }
    override func mouseDragged(with event: NSEvent) { moveIfDragged(event) }
    override func mouseUp(with event: NSEvent) {
        guard press != nil else { return }
        moveIfDragged(event)
        press = nil
        if !dragged { startWave() }
    }
    override func rightMouseDown(with event: NSEvent) {
        let menu = NSMenu()
        let quit = menu.addItem(withTitle: "退出奶蛙", action: #selector(NSApplication.terminate(_:)), keyEquivalent: "")
        quit.target = NSApp
        NSMenu.popUpContextMenu(menu, with: event, for: self)
    }
}
