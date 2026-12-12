import BodyXCore
import Metal
import RealityKit
import UIKit

/// A shared one-row texture keeps every peelable patch in a single draw pass.
@MainActor
final class ObsidianPalette {
    let field: BXMHeader.SurfaceAtlas
    private(set) var material: CustomMaterial
    private var previous: [UInt8] = []

    init?(field: BXMHeader.SurfaceAtlas) {
        guard field.rows > 0, field.rows <= 1024, field.regions.count <= field.rows,
              let library = MTLCreateSystemDefaultDevice()?.makeDefaultLibrary(),
              var shader = try? CustomMaterial(surfaceShader: .init(named: "obsidianSurface", in: library),
                                               lightingModel: .lit) else { return nil }
        self.field = field
        shader.custom.value = [Float(field.rows), field.distanceScale, Float(field.version ?? 1), 0]
        shader.faceCulling = .none
        material = shader
        guard update([:]) else { return nil }
    }

    @discardableResult
    func update(_ tints: [String: UIColor]) -> Bool {
        var rgba = [UInt8](repeating: 0, count: field.rows * 4)
        for i in 0..<field.rows { rgba[4*i+3] = 255 }
        for (i, region) in field.regions.enumerated() {
            guard let id = region.id, let color = tints[id] else { continue }
            var r: CGFloat = 0, g: CGFloat = 0, b: CGFloat = 0, a: CGFloat = 0
            color.getRed(&r, green: &g, blue: &b, alpha: &a)
            for (j, channel) in [r,g,b].enumerated() { rgba[4*i+j] = UInt8(clamping: Int((channel*255).rounded())) }
        }
        guard rgba != previous else { return false }
        guard let provider = CGDataProvider(data: Data(rgba) as CFData),
              let image = CGImage(width: field.rows, height: 1, bitsPerComponent: 8, bitsPerPixel: 32,
                                  bytesPerRow: field.rows*4, space: CGColorSpace(name: CGColorSpace.sRGB)!,
                                  bitmapInfo: .init(rawValue: CGImageAlphaInfo.noneSkipLast.rawValue),
                                  provider: provider, decode: nil, shouldInterpolate: false, intent: .defaultIntent),
              let texture = try? TextureResource.generate(from: image, options: .init(semantic: .color)) else { return false }
        material.custom.texture = .init(texture)
        previous = rgba
        return true
    }
}
