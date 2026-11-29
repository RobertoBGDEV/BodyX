import RealityKit
import UIKit
import Metal

/// Builds and caches the sculpture's materials. Every muscle shares the same tiling fibre
/// textures; the per-muscle fibre direction lives in the mesh UVs (see tools/anatomy-pipeline).
@MainActor
final class MaterialLibrary {
    let albedo: TextureResource?
    let normal: TextureResource?
    private var cache: [String: RealityKit.Material] = [:]

    init(bundle: Bundle = .main) {
        albedo = MaterialLibrary.texture("fibre_albedo", semantic: .color, bundle: bundle)
        normal = MaterialLibrary.texture("fibre_normal", semantic: .normal, bundle: bundle)
    }

    private static func texture(_ name: String, semantic: TextureResource.Semantic, bundle: Bundle) -> TextureResource? {
        guard let url = bundle.url(forResource: name, withExtension: "png") else { return nil }
        return try? TextureResource.load(contentsOf: url, withName: name,
                                         options: .init(semantic: semantic, mipmapsMode: .allocateAndGenerateAll))
    }

    private lazy var sampler: MaterialParameters.Texture.Sampler = {
        let d = MTLSamplerDescriptor()
        d.sAddressMode = .repeat
        d.tAddressMode = .repeat
        d.minFilter = .linear
        d.magFilter = .linear
        d.mipFilter = .linear
        d.maxAnisotropy = 8
        return MaterialParameters.Texture.Sampler(d)
    }()

    /// kind: "muscle", "tendon", "connective", "bone" or "eye".
    func material(kind: String, tint: UIColor? = nil, opacity: Float = 1) -> RealityKit.Material {
        let key = "\(kind)|\(tint.map(MaterialLibrary.key) ?? "-")|\(opacity)"
        if let m = cache[key] { return m }
        var m = PhysicallyBasedMaterial()
        let albedoTexture: MaterialParameters.Texture? = albedo.map { MaterialParameters.Texture($0, sampler: sampler) }
        m.metallic = .init(floatLiteral: 0)
        switch kind {
        case "bone":
            m.baseColor = .init(tint: tint ?? Theme.uiBone)
            m.roughness = .init(floatLiteral: 0.72)
            m.specular = .init(floatLiteral: 0.35)
        case "eye":
            m.baseColor = .init(tint: tint ?? Theme.uiEye)
            m.roughness = .init(floatLiteral: 0.2)
        case "tendon", "connective":
            m.baseColor = .init(tint: tint ?? Theme.uiTendon, texture: albedoTexture)
            m.roughness = .init(floatLiteral: 0.36)
            m.specular = .init(floatLiteral: 0.6)
            if let normal { m.normal = PhysicallyBasedMaterial.Normal(texture: MaterialParameters.Texture(normal, sampler: sampler)) }
        default:
            m.baseColor = .init(tint: tint ?? Theme.uiMuscle, texture: albedoTexture)
            m.roughness = .init(floatLiteral: 0.52)
            m.specular = .init(floatLiteral: 0.45)
            if let normal { m.normal = PhysicallyBasedMaterial.Normal(texture: MaterialParameters.Texture(normal, sampler: sampler)) }
        }
        if opacity < 0.999 {
            m.blending = .transparent(opacity: .init(floatLiteral: opacity))
        }
        cache[key] = m
        return m
    }

    static func key(_ c: UIColor) -> String {
        var r: CGFloat = 0, g: CGFloat = 0, b: CGFloat = 0, a: CGFloat = 0
        c.getRed(&r, green: &g, blue: &b, alpha: &a)
        return String(format: "%02x%02x%02x%02x", Int(r * 255), Int(g * 255), Int(b * 255), Int(a * 255))
    }
}
