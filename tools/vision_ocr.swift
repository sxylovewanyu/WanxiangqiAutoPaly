// OCR helper for annotate_bench.py.
//
// macOS Vision recognises the stylised card names far better than Tesseract,
// so the bench-name resolver calls this helper when it can be built.  It reads
// every image given on the command line and prints one line per image:
//
//     <file name without extension>\t<candidate>@<x>,<w>|<candidate>@<x>,<w>|...
//
// <x> and <w> are the left edge and width of the candidate's bounding box as
// fractions of the image size; the resolver uses them to measure where the
// name starts and how many glyphs are real.  Empty output means the visible
// text was too degraded to read (the adjacent card covers most of the name).
// Build with:
//
//     swiftc -O tools/vision_ocr.swift -o .cache/vision_ocr

import AppKit
import Foundation
import Vision

func recognisedLines(_ path: String) -> [String] {
    guard let image = NSImage(contentsOfFile: path),
          let cgImage = image.cgImage(forProposedRect: nil, context: nil, hints: nil)
    else {
        return []
    }
    let request = VNRecognizeTextRequest()
    request.recognitionLevel = .accurate
    request.recognitionLanguages = ["zh-Hans", "en-US"]
    request.usesLanguageCorrection = false
    let handler = VNImageRequestHandler(cgImage: cgImage, options: [:])
    do {
        try handler.perform([request])
    } catch {
        return []
    }
    var lines: [String] = []
    for observation in request.results ?? [] {
        for candidate in observation.topCandidates(2) {
            let text = candidate.string.trimmingCharacters(in: .whitespacesAndNewlines)
            if !text.isEmpty {
                let box = observation.boundingBox
                let x = String(format: "%.4f", box.minX)
                let w = String(format: "%.4f", box.width)
                lines.append("\(text)@\(x),\(w)")
            }
        }
    }
    return lines
}

// ``--serve`` keeps the process (and Vision's warm-up state) alive: each line
// of stdin is a tab-separated list of image paths, and the answer is one line
// per image followed by ``__end__``.  Starting the helper costs ~0.15 s, which
// dominates a small crop's recognition time, so the bot keeps one server for
// every OCR call instead of spawning the binary per call.
if CommandLine.arguments.count >= 2 && CommandLine.arguments[1] == "--serve" {
    while let line = readLine() {
        if !line.isEmpty {
            for path in line.split(separator: "\t").map(String.init) where !path.isEmpty {
                let stem = URL(fileURLWithPath: path).deletingPathExtension().lastPathComponent
                print("\(stem)\t\(recognisedLines(path).joined(separator: "|"))")
            }
        }
        print("__end__")
        fflush(stdout)
    }
    exit(0)
}

for path in CommandLine.arguments.dropFirst() {
    let stem = URL(fileURLWithPath: path).deletingPathExtension().lastPathComponent
    print("\(stem)\t\(recognisedLines(path).joined(separator: "|"))")
}
