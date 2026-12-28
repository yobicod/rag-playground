// Render the synthetic Thai scan with CoreText shaping and system font fallback.
import AppKit

guard CommandLine.arguments.count == 2 else {
    fatalError("Pass an output PNG path")
}

let width = 920
let height = 360
let canvas = NSBitmapImageRep(
    bitmapDataPlanes: nil, pixelsWide: width, pixelsHigh: height,
    bitsPerSample: 8, samplesPerPixel: 4, hasAlpha: true, isPlanar: false,
    colorSpaceName: .deviceRGB, bytesPerRow: 0, bitsPerPixel: 0
)!
let context = NSGraphicsContext(bitmapImageRep: canvas)!
NSGraphicsContext.saveGraphicsState()
NSGraphicsContext.current = context
NSColor.white.setFill()
NSRect(x: 0, y: 0, width: width, height: height).fill()
let attributes: [NSAttributedString.Key: Any] = [
    .font: NSFont.systemFont(ofSize: 36),
    .foregroundColor: NSColor.black,
]
NSString(string: "กรมธรรม์ตัวอย่าง").draw(at: NSPoint(x: 32, y: 258), withAttributes: attributes)
NSString(string: "วงเงิน 2500 บาท").draw(at: NSPoint(x: 32, y: 195), withAttributes: attributes)
NSGraphicsContext.restoreGraphicsState()
try canvas.representation(using: .png, properties: [:])!.write(
    to: URL(fileURLWithPath: CommandLine.arguments[1])
)
