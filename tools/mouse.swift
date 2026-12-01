// Mouse helper for wanxiangqi_actions.py.
//
// macOS only.  Posts CoreGraphics mouse events, which is what a real click and
// a press-drag-release look like to any window.  Every command takes global
// screen points (top-left origin), the same units AppleScript uses.
//
//     mouse trusted                   # prints "trusted" or "untrusted"
//     mouse window <owner>            # prints "x y width height" of the window
//     mouse windowid <owner>          # prints the CGWindowID of the window
//     mouse windowat <x> <y>          # prints the owner of the topmost window there
//     mouse scale                     # prints the main display backing scale
//     mouse screen                    # prints "width height" in points
//     mouse frontmost                 # prints the frontmost app's name
//     mouse activate <owner>          # brings that app to the front
//     mouse move <x> <y>
//     mouse click <x> <y>
//     mouse drag <x1> <y1> <x2> <y2> <seconds>
//     mouse dragpath <x1> <y1> <x2> <y2> <x3> <y3> <seconds> <hold>
//     mouse key <keycode>            # press and release a key by virtual keycode
//     mouse keychar <char>           # press and release a key by character (a-z, 0-9, space, etc.)
//
// dragpath holds the button down across every point: press at the first,
// drag through the middle ones, hover ``hold`` seconds at each middle point
// (so a game menu opened by hovering has time to appear), then release at the
// last point.
//
// Synthetic events need the Accessibility permission; "untrusted" means the
// calling terminal has not been granted it in System Settings.
// Build with:
//
//     swiftc -O tools/mouse.swift -o .cache/mouse

import AppKit
import ApplicationServices
import CoreGraphics
import Foundation

func fail(_ message: String) -> Never {
    FileHandle.standardError.write((message + "\n").data(using: .utf8)!)
    exit(2)
}

func point(_ x: Double, _ y: Double) -> CGPoint {
    CGPoint(x: x, y: y)
}

func post(_ type: CGEventType, _ location: CGPoint, button: CGMouseButton = .left) {
    guard let event = CGEvent(
        mouseEventSource: nil, mouseType: type, mouseCursorPosition: location, mouseButton: button
    ) else {
        fail("无法创建鼠标事件")
    }
    event.post(tap: .cghidEventTap)
}

func moveTo(_ location: CGPoint) {
    // A move event both warps the cursor and reports the new position, which
    // keeps games that poll the cursor (rather than the event stream) honest.
    post(.mouseMoved, location)
    CGWarpMouseCursorPosition(location)
}

func click(_ location: CGPoint) {
    moveTo(location)
    usleep(40_000)
    post(.leftMouseDown, location)
    usleep(60_000)
    post(.leftMouseUp, location)
}

func drag(from start: CGPoint, to end: CGPoint, seconds: Double) {
    moveTo(start)
    usleep(60_000)
    post(.leftMouseDown, start)
    // A short hold after pressing tells the game this is a drag, not a tap.
    usleep(40_000)
    // Step at ~120 Hz so the game sees a smooth path even for a short drag;
    // 60 Hz made a 0.28 s drag only 17 events, which reads as stutter.
    let steps = max(10, Int(seconds * 120))
    for step in 1...steps {
        let progress = Double(step) / Double(steps)
        // 2026-11-30 用户要求“拖拽加速”：原来是 smoothstep（前段慢、中段快、
        // 后段慢）。改成 ease-out（起步快、末尾才缓），整体拖得更快，仍保持
        // 平滑不卡顿。游戏要的是“卡跟得上光标”，不是精确缓动。
        let eased = 1 - (1 - progress) * (1 - progress)
        let location = point(
            start.x + (end.x - start.x) * eased,
            start.y + (end.y - start.y) * eased
        )
        post(.leftMouseDragged, location)
        usleep(useconds_t(seconds * 1_000_000 / Double(steps)))
    }
    // Hover over the drop target before releasing, so the game's own
    // drop-target highlight has a frame to settle.
    usleep(90_000)
    post(.leftMouseUp, end)
}

func dragPath(_ waypoints: [CGPoint], seconds: Double, hold: Double) {
    guard waypoints.count >= 2 else { fail("dragpath 至少需要两个点") }
    moveTo(waypoints[0])
    usleep(60_000)
    post(.leftMouseDown, waypoints[0])
    let legSeconds = max(0.12, seconds / Double(waypoints.count - 1))
    for index in 1..<waypoints.count {
        let start = waypoints[index - 1]
        let end = waypoints[index]
        let steps = max(8, Int(legSeconds * 120))
        for step in 1...steps {
            let progress = Double(step) / Double(steps)
            // 2026-11-30 拖拽加速：同 drag，用 ease-out 替代 smoothstep。
            let eased = 1 - (1 - progress) * (1 - progress)
            let location = point(
                start.x + (end.x - start.x) * eased,
                start.y + (end.y - start.y) * eased
            )
            post(.leftMouseDragged, location)
            usleep(useconds_t(legSeconds * 1_000_000 / Double(steps)))
        }
        // Middle waypoints are hovers: the game opens its radial menu while
        // the card is held over the hero, so give it a frame to appear.
        if index < waypoints.count - 1 {
            usleep(useconds_t(max(0.0, hold) * 1_000_000))
        }
    }
    usleep(90_000)
    post(.leftMouseUp, waypoints[waypoints.count - 1])
}

// MARK: - Keyboard support

/// Map a character to a CGKeyCode (macOS virtual keycodes).
/// Covers the shortcuts needed by the game: space, d, q, w, g and common keys.
func keyCode(for character: Character) -> CGKeyCode? {
    let map: [Character: CGKeyCode] = [
        "a": 0, "s": 1, "d": 2, "f": 3, "h": 4, "g": 5, "z": 6, "x": 7,
        "c": 8, "v": 9, "b": 11, "q": 12, "w": 13, "e": 14, "r": 15,
        "y": 16, "t": 17, "o": 31, "u": 32, "i": 34, "p": 35, "l": 37,
        "j": 38, "k": 40, "n": 45, "m": 46,
        " ": 49,  // space
        "1": 18, "2": 19, "3": 20, "4": 21, "5": 23, "6": 22, "7": 26,
        "8": 28, "9": 25, "0": 29,
    ]
    // Special characters not in the simple map
    let special: [Character: CGKeyCode] = [
        Character("\u{001B}"): 53,  // Escape
        Character("\u{000D}"): 36,  // Return/Enter
        Character("\u{0009}"): 48,  // Tab
        Character("\u{000A}"): 36,  // Enter (same as Return)
    ]
    if let code = special[character] { return code }
    return map[character.lowercased().first ?? character]
}

func pressKey(_ keycode: CGKeyCode) {
    guard let down = CGEvent(keyboardEventSource: nil, virtualKey: keycode, keyDown: true),
          let up = CGEvent(keyboardEventSource: nil, virtualKey: keycode, keyDown: false)
    else { fail("无法创建键盘事件") }
    down.post(tap: .cghidEventTap)
    usleep(50_000)
    up.post(tap: .cghidEventTap)
}

func windowInfo(owner: String) -> (CGWindowID, CGRect)? {
    for options: CGWindowListOption in [.optionOnScreenOnly, .optionAll] {
        guard let windows = CGWindowListCopyWindowInfo(options, kCGNullWindowID) as? [[String: Any]]
        else { continue }
        var best: (CGWindowID, CGRect)?
        for window in windows {
            guard let name = window[kCGWindowOwnerName as String] as? String, name == owner,
                  let bounds = window[kCGWindowBounds as String] as? [String: CGFloat]
            else { continue }
            let layer = window[kCGWindowLayer as String] as? Int ?? 0
            guard layer == 0 else { continue }
            let rect = CGRect(
                x: bounds["X"] ?? 0, y: bounds["Y"] ?? 0,
                width: bounds["Width"] ?? 0, height: bounds["Height"] ?? 0
            )
            let number = window[kCGWindowNumber as String] as? CGWindowID ?? 0
            // The emulator window has several layer-0 helper windows; the
            // game is rendered in the largest one.
            if best == nil || rect.width * rect.height > best!.1.width * best!.1.height {
                best = (number, rect)
            }
        }
        if let best = best { return best }
    }
    return nil
}

func windowBounds(owner: String) -> CGRect? {
    windowInfo(owner: owner)?.1
}

/// Owner of the frontmost on-screen window covering `location`, or nil when
/// the point falls on the desktop.  `CGWindowListCopyWindowInfo` is ordered
/// front to back, so the first layer-0 window containing the point is the one
/// a click would land in.
func windowOwner(at location: CGPoint) -> String? {
    guard let windows = CGWindowListCopyWindowInfo(.optionOnScreenOnly, kCGNullWindowID)
        as? [[String: Any]] else { return nil }
    for window in windows {
        let layer = window[kCGWindowLayer as String] as? Int ?? 0
        guard layer == 0,
              let bounds = window[kCGWindowBounds as String] as? [String: CGFloat]
        else { continue }
        let rect = CGRect(
            x: bounds["X"] ?? 0, y: bounds["Y"] ?? 0,
            width: bounds["Width"] ?? 0, height: bounds["Height"] ?? 0
        )
        if rect.contains(location) {
            return window[kCGWindowOwnerName as String] as? String ?? ""
        }
    }
    return nil
}

let arguments = CommandLine.arguments.dropFirst()
guard let command = arguments.first else {
    fail("用法: mouse trusted|window|move|click|drag ...")
}

func numbers(_ values: ArraySlice<String>, count: Int) -> [Double] {
    let parsed = values.prefix(count).compactMap { Double($0) }
    guard parsed.count == count else { fail("坐标参数应为 \(count) 个数字") }
    return parsed
}

switch command {
case "trusted":
    print(AXIsProcessTrusted() ? "trusted" : "untrusted")
case "window":
    guard let owner = arguments.dropFirst().first else { fail("缺少窗口所有者名称") }
    guard let bounds = windowBounds(owner: owner) else {
        fail("未找到 \(owner) 的窗口")
    }
    print("\(Int(bounds.minX)) \(Int(bounds.minY)) \(Int(bounds.width)) \(Int(bounds.height))")
case "windowat":
    let values = numbers(arguments.dropFirst(), count: 2)
    print(windowOwner(at: point(values[0], values[1])) ?? "")
case "windowid":
    guard let owner = arguments.dropFirst().first else { fail("缺少窗口所有者名称") }
    guard let info = windowInfo(owner: owner) else { fail("未找到 \(owner) 的窗口") }
    print(info.0)
case "windows":
    // 列出某个所有者名下的所有 layer-0 窗口：编号、位置、大小、标题。
    // 游戏启动器和游戏窗口可能同属一个应用，调试时用它区分。
    guard let owner = arguments.dropFirst().first else { fail("缺少窗口所有者名称") }
    guard let windows = CGWindowListCopyWindowInfo(
        .optionAll, kCGNullWindowID
    ) as? [[String: Any]] else { fail("读不到窗口列表") }
    var seen = Set<CGWindowID>()
    for window in windows {
        guard let name = window[kCGWindowOwnerName as String] as? String, name == owner,
              let bounds = window[kCGWindowBounds as String] as? [String: CGFloat]
        else { continue }
        let layer = window[kCGWindowLayer as String] as? Int ?? 0
        guard layer == 0 else { continue }
        let number = window[kCGWindowNumber as String] as? CGWindowID ?? 0
        guard seen.insert(number).inserted else { continue }
        let title = window[kCGWindowName as String] as? String ?? ""
        print("\(number)\t\(Int(bounds["X"] ?? 0))\t\(Int(bounds["Y"] ?? 0))"
              + "\t\(Int(bounds["Width"] ?? 0))\t\(Int(bounds["Height"] ?? 0))\t\(title)")
    }
case "scale":
    print(String(format: "%.1f", NSScreen.main?.backingScaleFactor ?? 1))
case "screen":
    guard let frame = NSScreen.main?.frame else { fail("未找到主显示器") }
    print("\(Int(frame.width)) \(Int(frame.height))")
case "frontmost":
    print(NSWorkspace.shared.frontmostApplication?.localizedName ?? "")
case "activate":
    guard let owner = arguments.dropFirst().first else { fail("缺少应用名称") }
    // 2026-11-30：owner 是 CGWindow 的窗口所有者名（中文名常被截断，如
    // “腾讯应用宝-移动应用引”），和 NSRunningApplication.localizedName
    // （“yyb_mac”）对不上，按 localizedName 找会“未找到应用”。改成先按
    // 窗口所有者名找到窗口的 PID，再激活那个 PID 的应用；退一步才按名匹配。
    var targetApp: NSRunningApplication? = NSWorkspace.shared.runningApplications.filter {
        $0.localizedName == owner
    }.first
    if targetApp == nil {
        // 用 CGWindowList 按 owner 名找到窗口的 PID
        let options: CGWindowListOption = [.optionOnScreenOnly, .excludeDesktopElements]
        if let list = CGWindowListCopyWindowInfo(options, kCGNullWindowID) as? [[String: Any]] {
            for window in list {
                if let name = window[kCGWindowOwnerName as String] as? String, name == owner,
                   let pid = window[kCGWindowOwnerPID as String] as? pid_t {
                    targetApp = NSRunningApplication(processIdentifier: pid)
                    break
                }
            }
        }
    }
    guard let app = targetApp else { fail("未找到应用 \(owner)") }
    app.activate(options: [.activateIgnoringOtherApps])
    usleep(300_000)
case "move":
    let values = numbers(arguments.dropFirst(), count: 2)
    moveTo(point(values[0], values[1]))
case "click":
    let values = numbers(arguments.dropFirst(), count: 2)
    click(point(values[0], values[1]))
case "drag":
    let values = numbers(arguments.dropFirst(), count: 5)
    drag(from: point(values[0], values[1]), to: point(values[2], values[3]), seconds: values[4])
case "dragpath":
    let values = numbers(arguments.dropFirst(), count: 8)
    dragPath(
        [point(values[0], values[1]), point(values[2], values[3]), point(values[4], values[5])],
        seconds: values[6],
        hold: values[7]
    )
case "key":
    guard let keyStr = arguments.dropFirst().first else { fail("缺少按键码") }
    guard let keycode = UInt16(keyStr) else { fail("按键码应为数字: \(keyStr)") }
    pressKey(CGKeyCode(keycode))
    usleep(50_000)
case "keychar":
    guard let charStr = arguments.dropFirst().first else { fail("缺少按键字符") }
    guard let char = charStr.first, let keycode = keyCode(for: char) else {
        fail("未知按键: \(charStr)")
    }
    pressKey(keycode)
    usleep(50_000)
default:
    fail("未知命令: \(command)")
}
