
import Foundation
import Vision
import AppKit

let args = CommandLine.arguments
if args.count < 2 {
    fputs("Usage: vision_ocr <image_path>\n", stderr)
    exit(1)
}
let path = args[1]
guard let image = NSImage(contentsOfFile: path),
      let tiff = image.tiffRepresentation,
      let bitmap = NSBitmapImageRep(data: tiff),
      let cgImage = bitmap.cgImage else {
    fputs("Failed to load image\n", stderr)
    exit(2)
}

let request = VNRecognizeTextRequest()
request.recognitionLevel = .accurate
request.usesLanguageCorrection = true

let handler = VNImageRequestHandler(cgImage: cgImage, options: [:])
do {
    try handler.perform([request])
    let observations = request.results ?? []
    var lines: [String] = []
    var totalConf: Float = 0
    for obs in observations {
        if let top = obs.topCandidates(1).first {
            lines.append(top.string)
            totalConf += top.confidence
        }
    }
    let avgConf = observations.isEmpty ? 0.0 : Double(totalConf) / Double(observations.count)
    let payload: [String: Any] = [
        "text": lines.joined(separator: "\n"),
        "confidence": avgConf
    ]
    let jsonData = try JSONSerialization.data(withJSONObject: payload, options: [])
    if let out = String(data: jsonData, encoding: .utf8) {
        print(out)
    }
} catch {
    fputs("OCR error: \(error)\n", stderr)
    exit(3)
}
