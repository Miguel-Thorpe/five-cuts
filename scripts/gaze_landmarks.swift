// gaze_landmarks: eye outlines and pupils for every frame, from Apple's Vision framework.
// Free and on the Mac: no model download, no install. gaze.py compiles it on first use:
//     xcrun swiftc -O -o build/gaze_landmarks scripts/gaze_landmarks.swift
// Usage: ffmpeg ... -f rawvideo -pix_fmt rgba - | gaze_landmarks WIDTH HEIGHT
// Prints one JSON line per frame, in frame order: eye outlines (le, re), pupils (lp, rp)
// and the nose outline (ns). Points are pixels, origin top left.
// A frame with no face prints {"i": n}.
import CoreGraphics
import Foundation
import Vision

let args = CommandLine.arguments
guard args.count == 3, let w = Int(args[1]), let h = Int(args[2]), w > 0, h > 0 else {
    FileHandle.standardError.write("usage: gaze_landmarks WIDTH HEIGHT < rgba frames\n".data(using: .utf8)!)
    exit(2)
}
let frameBytes = w * h * 4
let space = CGColorSpaceCreateDeviceRGB()
let size = CGSize(width: w, height: h)
var buffer = [UInt8](repeating: 0, count: frameBytes)

func points(_ region: VNFaceLandmarkRegion2D?) -> String {
    guard let region = region else { return "[]" }
    let pts = region.pointsInImage(imageSize: size)
    return "[" + pts.map { String(format: "[%.2f,%.2f]", Double($0.x), Double(h) - Double($0.y)) }
        .joined(separator: ",") + "]"
}

func readFrame() -> Bool {
    var got = 0
    while got < frameBytes {
        let n = buffer.withUnsafeMutableBytes { raw in
            fread(raw.baseAddress! + got, 1, frameBytes - got, stdin)
        }
        if n <= 0 { return false }
        got += n
    }
    return true
}

var index = 0
while readFrame() {
    var line = "{\"i\":\(index)}"
    let data = Data(buffer) as CFData
    if let provider = CGDataProvider(data: data),
       let image = CGImage(width: w, height: h, bitsPerComponent: 8, bitsPerPixel: 32,
                           bytesPerRow: w * 4, space: space,
                           bitmapInfo: CGBitmapInfo(rawValue: CGImageAlphaInfo.noneSkipLast.rawValue),
                           provider: provider, decode: nil, shouldInterpolate: false,
                           intent: .defaultIntent) {
        let request = VNDetectFaceLandmarksRequest()
        let handler = VNImageRequestHandler(cgImage: image, options: [:])
        try? handler.perform([request])
        // The speaker is the largest face in the frame.
        if let face = request.results?.max(by: { $0.boundingBox.width < $1.boundingBox.width }),
           let lm = face.landmarks {
            let box = face.boundingBox
            line = String(format: "{\"i\":%d,\"face\":[%.1f,%.1f,%.1f,%.1f],", index,
                          box.minX * Double(w), (1 - box.maxY) * Double(h),
                          box.width * Double(w), box.height * Double(h))
                + "\"le\":\(points(lm.leftEye)),\"re\":\(points(lm.rightEye)),"
                + "\"lp\":\(points(lm.leftPupil)),\"rp\":\(points(lm.rightPupil)),"
                + "\"ns\":\(points(lm.nose))}"
        }
    }
    print(line)
    fflush(stdout)
    index += 1
}
