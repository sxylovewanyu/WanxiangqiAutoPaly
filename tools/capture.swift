// Screen-grab helper for wanxiangqi_reader.py.
//
// `screencapture` costs 0.3–1.3 s per call on this Mac (the first call is fast,
// every later one waits ~1.3 s), and roughly half of that is paid *after* every
// click, which is the largest chunk of the delay between two actions.  A
// ScreenCaptureKit stream, on the other hand, delivers frames continuously at
// the requested rate: the helper keeps the newest frame in memory and a "shot"
// request only has to wait for a frame that is new enough and encode it.
//
// Protocol, one tab-separated command per stdin line:
//
//     shot\t<output path>\t<after seconds>[\t<left>\t<top>\t<width>\t<height>]
//     quit
//
// <after> is a ``time.monotonic()`` value from the Python side (both processes
// read the same macOS clock): the helper answers with the first frame captured
// at or after it, so a shot taken right after a click can never show the
// pre-click screen.  0 means "whatever is current".  The optional rect (screen
// pixels, y from the top, same as ``screencapture``) limits what is encoded:
// the bot only ever reads the game view, and encoding 2792×1568 instead of the
// whole 2940×1912 display saves decoding time on the Python side too.  Answers:
//
//     ready\t<window owner>\t<width>x<height>
//     ok\t<frame monotonic seconds>\t<age milliseconds>
//     err\t<reason>
//
// Build with:
//
//     swiftc -O tools/capture.swift -o .cache/capture

import AppKit
import CoreMedia
import Foundation
import ScreenCaptureKit
import VideoToolbox

func fail(_ reason: String) -> Never {
    print("err\t\(reason)")
    fflush(stdout)
    exit(1)
}

func reply(_ line: String) {
    print(line)
    fflush(stdout)
}

/// ``CLOCK_MONOTONIC`` on both sides: Python's ``time.monotonic()`` is not the
/// same clock on this Mac (it counts from process start), so the helper and the
/// bot agree on this one explicitly.
func monotonicNow() -> Double {
    var value = timespec()
    clock_gettime(CLOCK_MONOTONIC, &value)
    return Double(value.tv_sec) + Double(value.tv_nsec) / 1e9
}

/// Keep the newest frame and let a request wait for one captured late enough.
final class FrameStore: NSObject, SCStreamOutput, SCStreamDelegate {
    private let condition = NSCondition()
    private var frame: CVPixelBuffer?
    private var capturedAt: Double = 0
    private var stopped: String?

    func stream(
        _ stream: SCStream,
        didOutputSampleBuffer sampleBuffer: CMSampleBuffer,
        of type: SCStreamOutputType
    ) {
        guard type == .screen, sampleBuffer.isValid,
              let buffer = sampleBuffer.imageBuffer
        else { return }
        condition.lock()
        frame = buffer
        capturedAt = monotonicNow()
        condition.broadcast()
        condition.unlock()
    }

    func stream(_ stream: SCStream, didStopWithError error: Error) {
        condition.lock()
        stopped = "\(error)"
        condition.broadcast()
        condition.unlock()
        // A dead stream never delivers another frame: exit so Python's next
        // shot falls back to screencapture and a fresh helper can start.
        exit(1)
    }

    /// Producer polling must never hold up a pending small action crop.
    func latest(after: Double) -> (CVPixelBuffer, Double)? {
        condition.lock()
        defer { condition.unlock() }
        guard let frame, stopped == nil, capturedAt >= after else { return nil }
        return (frame, capturedAt)
    }

    /// Newest frame captured at or after `after`; nil when the stream stops.
    func wait(after: Double, timeout: Double) -> (CVPixelBuffer, Double)? {
        let deadline = Date(timeIntervalSinceNow: timeout)
        condition.lock()
        defer { condition.unlock() }
        while true {
            if let frame, capturedAt >= after {
                return (frame, capturedAt)
            }
            if stopped != nil { return nil }
            if !condition.wait(until: deadline) { return nil }
        }
    }

    /// Coarse luminance signature (24×6 grid) used for change detection.
    /// 2026-11-30 时延优化：从 48×12 降到 24×6，计算量减少 4 倍，
    /// 每次签名只采样 144 个点（原来是 576 个）。
    private func signature(_ buffer: CVPixelBuffer) -> [UInt8] {
        CVPixelBufferLockBaseAddress(buffer, .readOnly)
        defer { CVPixelBufferUnlockBaseAddress(buffer, .readOnly) }
        guard let base = CVPixelBufferGetBaseAddress(buffer) else { return [] }
        let width = CVPixelBufferGetWidth(buffer)
        let height = CVPixelBufferGetHeight(buffer)
        let bytesPerRow = CVPixelBufferGetBytesPerRow(buffer)
        let bytes = base.assumingMemoryBound(to: UInt8.self)
        var out = [UInt8]()
        out.reserveCapacity(24 * 6)
        for row in 0..<6 {
            let y = min(height - 1, row * max(1, height / 6) + max(1, height / 12))
            for col in 0..<24 {
                let x = min(width - 1, col * max(1, width / 24) + max(1, width / 48))
                let offset = y * bytesPerRow + x * 4
                // BGRA
                let b = Int(bytes[offset])
                let g = Int(bytes[offset + 1])
                let r = Int(bytes[offset + 2])
                out.append(UInt8((b + g + r) / 3))
            }
        }
        return out
    }

    /// First frame that (a) is new enough and (b) differs from the frame that
    /// was current when the request arrived (the pre-click scene) — i.e. the
    /// action's effect has rendered — or the first frame at `afterMax` when
    /// nothing visibly changed.  This replaces the fixed "sleep so many
    /// seconds after the click" wait: animations that finish early return
    /// early (2026-11-29 时延分析的 B5).
    func waitChange(
        afterMin: Double, afterMax: Double, timeout: Double
    ) -> (CVPixelBuffer, Double)? {
        let deadline = Date(timeIntervalSinceNow: timeout)
        condition.lock()
        defer { condition.unlock() }
        let reference = frame.map { signature($0) } ?? []
        while true {
            if let frame, capturedAt >= afterMin {
                if capturedAt >= afterMax {
                    return (frame, capturedAt)
                }
                if !reference.isEmpty {
                    let now = signature(frame)
                    if now.count == reference.count {
                        var difference = 0
                        for index in 0..<now.count {
                            difference += abs(Int(now[index]) - Int(reference[index]))
                        }
                        // 2026-11-30 时延优化：阈值从 4 降到 2，更敏感，
                        // 只要画面有轻微变化就认为动作生效了，立即返回。
                        if difference / now.count >= 2 {
                            return (frame, capturedAt)
                        }
                    }
                }
            }
            if stopped != nil { return nil }
            if !condition.wait(until: deadline) { return nil }
        }
    }
}

func pixelSize(of screen: NSScreen) -> (width: Int, height: Int) {
    let scale = screen.backingScaleFactor
    return (
        Int((screen.frame.width * scale).rounded()),
        Int((screen.frame.height * scale).rounded())
    )
}

/// Render the window frame onto a display-sized canvas so the result has the
/// same pixel coordinates as `screencapture -m` and the existing crops keep
/// working unchanged.  ``crop`` (screen pixels, y from the top) limits the
/// output to that rect; the canvas geometry still comes from the whole screen.
func compose(
    window: CGImage,
    origin: CGPoint,
    canvas: (width: Int, height: Int),
    crop: (left: Double, top: Double, width: Double, height: Double)? = nil
) -> CGImage? {
    let screen = CGRect(x: 0, y: 0, width: canvas.width, height: canvas.height)
    var region = screen
    if let crop, crop.width >= 1, crop.height >= 1 {
        // Crop rects come in like screencapture's: y counted from the top.
        let wanted = CGRect(
            x: crop.left,
            y: Double(canvas.height) - crop.top - crop.height,
            width: crop.width,
            height: crop.height
        )
        region = wanted.intersection(screen)
    }
    guard region.width >= 1, region.height >= 1 else { return nil }
    guard let colorSpace = CGColorSpace(name: CGColorSpace.sRGB),
          let context = CGContext(
            data: nil,
            width: Int(region.width),
            height: Int(region.height),
            bitsPerComponent: 8,
            bytesPerRow: 0,
            space: colorSpace,
            bitmapInfo: CGImageAlphaInfo.premultipliedFirst.rawValue
                | CGBitmapInfo.byteOrder32Little.rawValue
          )
    else { return nil }
    // screencapture counts y from the top, the bitmap context from the bottom.
    context.draw(
        window,
        in: CGRect(
            x: origin.x - region.minX,
            y: CGFloat(canvas.height) - origin.y - CGFloat(window.height)
                - region.minY,
            width: CGFloat(window.width), height: CGFloat(window.height)
        )
    )
    return context.makeImage()
}

// Transport composed sRGB pixels without PNG compression. The bitmap layout
// is the same little-endian premultiplied BGRA used by compose().
func saveRaw(_ image: CGImage, to path: String) -> String? {
    guard image.bitsPerPixel == 32, image.bitsPerComponent == 8,
          image.bitmapInfo.contains(.byteOrder32Little),
          let bytes = image.dataProvider?.data
    else { return "raw bitmap layout unsupported" }
    let count = image.bytesPerRow * image.height
    guard CFDataGetLength(bytes) == count, let base = CFDataGetBytePtr(bytes) else {
        return "raw bitmap size mismatch"
    }
    var header = [UInt32(image.width).littleEndian, UInt32(image.height).littleEndian,
                  UInt32(image.bytesPerRow).littleEndian]
    var blob = header.withUnsafeMutableBytes { Data($0) }
    blob.append(base, count: count)
    do {
        try blob.write(to: URL(fileURLWithPath: path))
    } catch {
        return "raw write failed: \(error)"
    }
    return nil
}

func save(_ image: CGImage, to path: String) -> String? {
    let rep = NSBitmapImageRep(cgImage: image)
    let type: NSBitmapImageRep.FileType =
        path.lowercased().hasSuffix(".jpg") || path.lowercased().hasSuffix(".jpeg")
        ? .jpeg : .png
    let properties: [NSBitmapImageRep.PropertyKey: Any] =
        type == .jpeg ? [.compressionFactor: 0.9] : [:]
    guard let data = rep.representation(using: type, properties: properties) else {
        return "encode failed"
    }
    do {
        try data.write(to: URL(fileURLWithPath: path))
    } catch {
        return "write failed: \(error)"
    }
    return nil
}

let owner = CommandLine.arguments.count > 1 ? CommandLine.arguments[1] : "BlueStacks"
let strictWindow = CommandLine.arguments.contains("--strict-window")
let app = NSApplication.shared
_ = app

// --- pick the window and start the stream (SCK is async) --------------------
var ready = false
var streamError: String?
let store = FrameStore()
// The stream must stay alive: a local one is deallocated as soon as the task
// ends, after which frames silently stop arriving.
var screenStream: SCStream?
var windowOrigin = CGPoint.zero
var canvas = (width: 0, height: 0)
var initialWindowID: CGWindowID?
var initialWindowBounds = CGRect.zero
var initialScale: CGFloat = 0

func windowStillMatches() -> Bool {
    guard let id = initialWindowID,
          let windows = CGWindowListCopyWindowInfo([.optionOnScreenOnly, .excludeDesktopElements], kCGNullWindowID)
              as? [[String: Any]],
          let entry = windows.first(where: { ($0[kCGWindowNumber as String] as? NSNumber)?.uint32Value == id }),
          let raw = entry[kCGWindowBounds as String] as? [String: Any],
          let bounds = CGRect(dictionaryRepresentation: raw as CFDictionary)
    else { return false }
    return abs(bounds.minX - initialWindowBounds.minX) < 0.1 &&
           abs(bounds.minY - initialWindowBounds.minY) < 0.1 &&
           abs(bounds.width - initialWindowBounds.width) < 0.1 &&
           abs(bounds.height - initialWindowBounds.height) < 0.1
}

Task { @MainActor in
    do {
        let content = try await SCShareableContent.excludingDesktopWindows(
            false, onScreenWindowsOnly: true
        )
        // 2026-12-04：同一款游戏有三套名字——窗口标题/所有者“王者万象棋”、
        // 应用宝宿主“腾讯应用宝-移动应用引擎”、CGWindow 截断名“...应用引”。
        // ScreenCaptureKit 报哪一个都可能，按别名都接受。
        let ownerAliases = Set([
            owner,
            "王者万象棋",
            "腾讯应用宝-移动应用引擎",
            "腾讯应用宝-移动应用引",
        ])
        let candidates = content.windows.filter { window in
            guard let appName = window.owningApplication?.applicationName else {
                return false
            }
            return ownerAliases.contains(appName)
                && window.windowLayer == 0
                && window.frame.width > 200
        }
        guard let window = candidates.max(by: {
            $0.frame.width * $0.frame.height < $1.frame.width * $1.frame.height
        }) else {
            streamError = "no window for \(owner)"
            ready = true
            return
        }
        let screen = NSScreen.screens.first {
            $0.frame.contains(CGPoint(x: window.frame.midX, y: window.frame.midY))
        } ?? NSScreen.main
        guard let screen else {
            streamError = "no screen"
            ready = true
            return
        }
        let scale = screen.backingScaleFactor
        if strictWindow {
            // Absolute crop offsets are only calibrated against the primary
            // screen canvas. Refuse a second screen or a partly off-screen window.
            let main = CGDisplayBounds(CGMainDisplayID())
            guard main.contains(window.frame), screen.frame.origin == .zero else {
                streamError = "game window must fit on the primary display"
                ready = true
                return
            }
        }
        initialWindowID = window.windowID
        initialWindowBounds = window.frame
        initialScale = scale
        canvas = pixelSize(of: screen)
        windowOrigin = CGPoint(
            x: window.frame.minX * scale, y: window.frame.minY * scale
        )
        let filter = SCContentFilter(desktopIndependentWindow: window)
        let config = SCStreamConfiguration()
        config.width = Int((window.frame.width * scale).rounded())
        config.height = Int((window.frame.height * scale).rounded())
        config.minimumFrameInterval = CMTime(value: 1, timescale: 20)
        config.showsCursor = false
        config.queueDepth = 3
        // 固定 BGRA：变化检测按 4 字节/像素采样，不猜像素格式。
        config.pixelFormat = kCVPixelFormatType_32BGRA
        let stream = SCStream(filter: filter, configuration: config, delegate: store)
        try stream.addStreamOutput(
            store, type: .screen, sampleHandlerQueue: DispatchQueue(label: "capture")
        )
        try await stream.startCapture()
        screenStream = stream
    } catch {
        streamError = "\(error)"
    }
    ready = true
}

let startupDeadline = Date(timeIntervalSinceNow: 10)
while !ready {
    if Date() > startupDeadline {
        // Several helpers streaming the same window at once can stall the
        // first frame; better to fail and let Python use screencapture.
        fail("capture stream did not start")
    }
    RunLoop.current.run(mode: .default, before: Date(timeIntervalSinceNow: 0.02))
}
if let error = streamError {
    fail(error)
}
let bounds = initialWindowBounds
reply("ready\t\(owner)\t\(canvas.width)x\(canvas.height)\t\(bounds.minX)\t\(bounds.minY)\t\(bounds.width)\t\(bounds.height)\t\(initialScale)")

// --- serve shot requests on a background queue ------------------------------
DispatchQueue(label: "stdin").async {
    while let line = readLine() {
        let parts = line.split(separator: "\t", omittingEmptySubsequences: false)
        let command = parts.first.map(String.init) ?? ""
        if command == "quit" { exit(0) }
        // shot\t<path>\t<after>[\t<left>\t<top>\t<width>\t<height>]
        // shotc\t<path>\t<afterMin>\t<afterMax>[\t<left>\t<top>\t<width>\t<height>]
        //   shotc = 等画面变化（动作效果一渲染出来就截），到 afterMax 兜底。
        guard command == "shot" || command == "shotc" || command == "shotraw",
              parts.count >= (command == "shotc" ? 4 : 3)
        else {
            reply("err\tbad command")
            continue
        }
        let path = String(parts[1])
        let after = Double(parts[2]) ?? 0
        let afterMax = command == "shotc" ? (Double(parts[3]) ?? 0) : after
        // Optional "only this part of the screen" rect: left, top, width, height.
        let cropOffset = command == "shotc" ? 4 : 3
        var crop: (left: Double, top: Double, width: Double, height: Double)?
        if parts.count >= cropOffset + 4 {
            crop = (
                left: Double(parts[cropOffset]) ?? 0,
                top: Double(parts[cropOffset + 1]) ?? 0,
                width: Double(parts[cropOffset + 2]) ?? 0,
                height: Double(parts[cropOffset + 3]) ?? 0
            )
        }
        // The window image shows the game even when another app covers it, but
        // a click would land in the covering app.  Frame activates the game
        // before asking for a shot; if it did not come to the front (a system
        // alert is on top), say so and let Python grab the real screen instead.
        // 2026-12-04：游戏窗口所有者是“王者万象棋”，但 AppleScript/激活
        // 之后前台可能是应用宝宿主“腾讯应用宝-移动应用引擎”。它们都是
        // 同一款游戏，截图抓的是窗口自己的画面，不应因为宿主名而拒绝。
        let front = NSWorkspace.shared.frontmostApplication?.localizedName ?? ""
        let frontAllowed: Set<String> = [
            owner,
            "王者万象棋",
            "腾讯应用宝-移动应用引擎",
            "腾讯应用宝-移动应用引",
        ]
        guard frontAllowed.contains(front) else {
            reply("err\tfrontmost is \(front)")
            continue
        }
        if strictWindow && !windowStillMatches() {
            reply("err\twindow geometry changed or window is not on screen")
            continue
        }
        // Frames arrive every 100 ms; a slow frame budget of 1.5 s covers a
        // stutter without ever hanging the bot. 2026-11-30 时延优化：从 2s 降到 1.5s。
        let waited: (CVPixelBuffer, Double)?
        if command == "shotc" {
            waited = store.waitChange(afterMin: after, afterMax: afterMax, timeout: 1.5)
        } else if command == "shotraw" {
            waited = store.latest(after: after)
        } else {
            waited = store.wait(after: after, timeout: 1.5)
        }
        guard let (buffer, capturedAt) = waited else {
            reply(command == "shotraw" ? "pending" : "err\tno fresh frame")
            continue
        }
        var image: CGImage?
        VTCreateCGImageFromCVPixelBuffer(buffer, options: nil as CFDictionary?, imageOut: &image)
        guard let windowImage = image,
              let composed = compose(
                window: windowImage, origin: windowOrigin, canvas: canvas,
                crop: crop
              )
        else {
            reply("err\tcompose failed")
            continue
        }
        if strictWindow && !windowStillMatches() {
            reply("err\twindow geometry changed while capturing")
            continue
        }
        if strictWindow && !frontAllowed.contains(NSWorkspace.shared.frontmostApplication?.localizedName ?? "") {
            reply("err\tfrontmost changed while capturing")
            continue
        }
        if let error = command == "shotraw" ? saveRaw(composed, to: path) : save(composed, to: path) {
            reply("err\t\(error)")
            continue
        }
        let age = (monotonicNow() - capturedAt) * 1000
        reply("ok\t\(String(format: "%.6f", capturedAt))\t\(String(format: "%.0f", age))")
    }
    exit(0)
}

RunLoop.current.run()
