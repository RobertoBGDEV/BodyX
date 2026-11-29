import UIKit
import CoreGraphics

/// The pre-rendered hero sculpture: a studio turntable (beauty frames) and, for every frame, an
/// 8-bit map of which training target each pixel belongs to. Built offline by
/// tools/render/render_hero.py + pack_hero.py from the same 3D model the app ships.
struct HeroManifest: Decodable {
    struct Region: Decodable, Identifiable {
        let index: Int
        let id: String          // training target id (Content/content.json)
        let name: String
        let group: String
        let visible: Bool
        let bestFrame: Int
        let box: [Double]       // x0, y0, x1, y1 in the best frame, normalised
        let pixels: [Int]       // pixel count per frame
    }
    let frames: Int
    let angleStep: Double
    let width: Int
    let height: Int
    let regions: [Region]
}

/// Training-target index per pixel for one frame.
struct HeroIDMap {
    let width: Int
    let height: Int
    let pixels: [UInt8]

    init?(image: CGImage) {
        // Read the decoded bytes directly: no colour management may touch the indices.
        guard image.bitsPerPixel == 8, let data = image.dataProvider?.data,
              let bytes = CFDataGetBytePtr(data) else { return nil }
        width = image.width
        height = image.height
        let stride = image.bytesPerRow
        var px = [UInt8](repeating: 0, count: width * height)
        for y in 0..<height {
            for x in 0..<width { px[y * width + x] = bytes[y * stride + x] }
        }
        pixels = px
    }

    func index(atX x: Int, y: Int) -> Int {
        guard x >= 0, y >= 0, x < width, y < height else { return 0 }
        return Int(pixels[y * width + x])
    }

    /// The target under a normalised point; a near miss (up to `radius` pixels) still counts,
    /// taking the most common target around the finger.
    func index(at p: CGPoint, radius: Int = 10) -> Int {
        let cx = Int(p.x * CGFloat(width)), cy = Int(p.y * CGFloat(height))
        let direct = index(atX: cx, y: cy)
        if direct != 0 { return direct }
        var votes: [Int: Int] = [:]
        for dy in stride(from: -radius, through: radius, by: 2) {
            for dx in stride(from: -radius, through: radius, by: 2) where dx * dx + dy * dy <= radius * radius {
                let k = index(atX: cx + dx, y: cy + dy)
                if k != 0 { votes[k, default: 0] += 1 }
            }
        }
        return votes.max { $0.value < $1.value }?.key ?? 0
    }
}

@MainActor
final class HeroAssets {
    let manifest: HeroManifest
    let regionsByTarget: [String: HeroManifest.Region]
    let regionsByIndex: [Int: HeroManifest.Region]
    private let bundle: Bundle
    private let beautyCache = NSCache<NSNumber, UIImage>()
    private var idCache: [Int: HeroIDMap] = [:]

    init?(bundle: Bundle = .main) {
        guard let url = bundle.url(forResource: "hero_regions", withExtension: "json"),
              let data = try? Data(contentsOf: url),
              let m = try? JSONDecoder().decode(HeroManifest.self, from: data) else { return nil }
        self.bundle = bundle
        manifest = m
        regionsByTarget = Dictionary(uniqueKeysWithValues: m.regions.map { ($0.id, $0) })
        regionsByIndex = Dictionary(uniqueKeysWithValues: m.regions.map { ($0.index, $0) })
        beautyCache.countLimit = 48
    }

    var frameCount: Int { manifest.frames }
    var aspect: CGFloat { CGFloat(manifest.width) / CGFloat(manifest.height) }

    func beauty(_ frame: Int) -> UIImage? {
        let f = wrap(frame)
        if let img = beautyCache.object(forKey: f as NSNumber) { return img }
        guard let url = bundle.url(forResource: String(format: "hero_%03d", f), withExtension: "webp"),
              let img = UIImage(contentsOfFile: url.path) else { return nil }
        beautyCache.setObject(img, forKey: f as NSNumber)
        return img
    }

    func idMap(_ frame: Int) -> HeroIDMap? {
        let f = wrap(frame)
        if let m = idCache[f] { return m }
        guard let url = bundle.url(forResource: String(format: "hero_id_%03d", f), withExtension: "png"),
              let src = CGImageSourceCreateWithURL(url as CFURL, nil),
              let cg = CGImageSourceCreateImageAtIndex(src, 0, nil),
              let map = HeroIDMap(image: cg) else { return nil }
        if idCache.count > 12 { idCache.removeAll() }
        idCache[f] = map
        return map
    }

    func wrap(_ frame: Int) -> Int { ((frame % frameCount) + frameCount) % frameCount }

    /// A transparent image with each tinted target filled in its colour; drawn over the beauty frame
    /// with a colour blend so the sculpture's shading and fibres stay visible through the tint.
    func overlay(frame: Int, tints: [Int: UIColor]) -> CGImage? {
        guard !tints.isEmpty, let map = idMap(frame) else { return nil }
        var lut = [[UInt8]](repeating: [0, 0, 0, 0], count: 256)
        for (k, c) in tints where k > 0 && k < 256 {
            var r: CGFloat = 0, g: CGFloat = 0, b: CGFloat = 0, a: CGFloat = 0
            c.getRed(&r, green: &g, blue: &b, alpha: &a)
            lut[k] = [UInt8(r * a * 255), UInt8(g * a * 255), UInt8(b * a * 255), UInt8(a * 255)]
        }
        let n = map.width * map.height
        var out = [UInt8](repeating: 0, count: n * 4)
        map.pixels.withUnsafeBufferPointer { src in
            out.withUnsafeMutableBufferPointer { dst in
                for i in 0..<n {
                    let k = Int(src[i])
                    if k == 0 { continue }
                    let c = lut[k]
                    if c[3] == 0 { continue }
                    dst[i * 4] = c[0]; dst[i * 4 + 1] = c[1]; dst[i * 4 + 2] = c[2]; dst[i * 4 + 3] = c[3]
                }
            }
        }
        guard let provider = CGDataProvider(data: Data(out) as CFData) else { return nil }
        return CGImage(width: map.width, height: map.height, bitsPerComponent: 8, bitsPerPixel: 32,
                       bytesPerRow: map.width * 4, space: CGColorSpaceCreateDeviceRGB(),
                       bitmapInfo: CGBitmapInfo(rawValue: CGImageAlphaInfo.premultipliedLast.rawValue),
                       provider: provider, decode: nil, shouldInterpolate: true, intent: .defaultIntent)
    }

    /// Frames to step through to spin from one frame to another the short way round.
    func path(from a: Int, to b: Int) -> [Int] {
        let n = frameCount
        var d = (wrap(b) - wrap(a) + n) % n
        if d > n / 2 { d -= n }
        guard d != 0 else { return [] }
        let step = d > 0 ? 1 : -1
        return (1...abs(d)).map { wrap(a + $0 * step) }
    }
}
