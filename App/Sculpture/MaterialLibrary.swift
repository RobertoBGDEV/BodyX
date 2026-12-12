import RealityKit
import UIKit
import Metal

/// Builds and caches the sculpture's materials. Every muscle shares the same tiling fibre
/// textures; the per-muscle fibre direction lives in the mesh UVs (see tools/anatomy-pipeline).
@MainActor
final class MaterialLibrary {
    let albedo: TextureResource?
    let normal: TextureResource?
    // photoreal character (tools/render/render_photo.py --bake; absent in older packs)
    let skinAlbedo, skinNormal, skinRoughness: TextureResource?
    let faceAlbedo, faceNormal, faceRoughness: TextureResource?
    let hairStrands, eyeTexture: TextureResource?
    private var cache: [String: RealityKit.Material] = [:]

    init(bundle: Bundle = .main) {
        albedo = MaterialLibrary.texture("fibre_albedo", semantic: .color, bundle: bundle)
        normal = MaterialLibrary.texture("fibre_normal", semantic: .normal, bundle: bundle)
        skinAlbedo = MaterialLibrary.texture("skin_albedo", ext: "jpg", semantic: .color, bundle: bundle)
        skinNormal = MaterialLibrary.texture("skin_normal", semantic: .normal, bundle: bundle)
        skinRoughness = MaterialLibrary.texture("skin_roughness", ext: "jpg", semantic: .raw, bundle: bundle)
        faceAlbedo = MaterialLibrary.texture("face_albedo", ext: "jpg", semantic: .color, bundle: bundle)
        faceNormal = MaterialLibrary.texture("face_normal", semantic: .normal, bundle: bundle)
        faceRoughness = MaterialLibrary.texture("face_roughness", ext: "jpg", semantic: .raw, bundle: bundle)
        hairStrands = MaterialLibrary.texture("hair_strands", semantic: .color, bundle: bundle)
        eyeTexture = MaterialLibrary.texture("eye_brown", semantic: .color, bundle: bundle)
    }

    private static func texture(_ name: String, ext: String = "png", semantic: TextureResource.Semantic, bundle: Bundle) -> TextureResource? {
        guard let url = bundle.url(forResource: name, withExtension: ext) else { return nil }
        return try? TextureResource.load(contentsOf: url, withName: name,
                                         options: .init(semantic: semantic, mipmapsMode: .allocateAndGenerateAll))
    }

    private lazy var clampSampler: MaterialParameters.Texture.Sampler = {
        let d = MTLSamplerDescriptor()
        d.sAddressMode = .clampToEdge
        d.tAddressMode = .clampToEdge
        d.minFilter = .linear
        d.magFilter = .linear
        d.mipFilter = .linear
        d.maxAnisotropy = 8
        return MaterialParameters.Texture.Sampler(d)
    }()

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

    /// Kinds that keep their own colour when a structure is tinted (selection, heat maps).
    static let fixedKinds: Set<String> = ["hair", "brows", "lips", "sclera", "iris", "pupil", "haircard", "eyeball", "cornea", "cloth"]

    /// kind: "muscle", "tendon", "connective", "bone", "eye", or one of the sculpted head's
    /// materials: "skin", "hair", "brows", "lips", "sclera", "iris", "pupil", and the photoreal
    /// character's "face", "haircard", "eyeball", "cornea", "cloth".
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
        case "skin", "face":
            // photoreal: baked albedo, normal and roughness; a warm sheen stands in for subsurface
            // scattering. Tinted (selection, exercise) it is plain grey so the colour belongs to the anatomy.
            let face = kind == "face"
            if tint == nil, let alb = face ? faceAlbedo : skinAlbedo {
                m.baseColor = .init(tint: .white, texture: MaterialParameters.Texture(alb, sampler: clampSampler))
                if let n = face ? faceNormal : skinNormal { m.normal = PhysicallyBasedMaterial.Normal(texture: MaterialParameters.Texture(n, sampler: clampSampler)) }
                if let r = face ? faceRoughness : skinRoughness {
                    m.roughness = .init(scale: 1, texture: MaterialParameters.Texture(r, sampler: clampSampler))
                } else {
                    m.roughness = .init(floatLiteral: 0.55)
                }
                m.sheen = PhysicallyBasedMaterial.SheenColor(tint: UIColor(red: 0.85, green: 0.42, blue: 0.30, alpha: 1))
            } else {
                m.baseColor = .init(tint: tint ?? Theme.uiSkin)
                m.roughness = .init(floatLiteral: 0.58)
            }
            m.specular = .init(floatLiteral: 0.4)
            #if compiler(>=6.0)
            // a cutaway's rim reads as a cut in the skin, not a hole into the void
            if #available(iOS 18.0, *) { m.faceCulling = .none }
            #endif
        case "haircard":
            if let tex = hairStrands {
                m.baseColor = .init(tint: .white, texture: MaterialParameters.Texture(tex, sampler: clampSampler))
                m.blending = .transparent(opacity: .init(scale: 1, texture: MaterialParameters.Texture(tex, sampler: clampSampler)))
                m.opacityThreshold = 0.42
            } else {
                m.baseColor = .init(tint: Theme.uiHair)
            }
            m.roughness = .init(floatLiteral: 0.62)
            m.specular = .init(floatLiteral: 0.3)
            // a soft sheen: dark curls catch the light along their turns instead of reading as flat black
            m.sheen = PhysicallyBasedMaterial.SheenColor(tint: UIColor(red: 0.42, green: 0.33, blue: 0.27, alpha: 1))
            #if compiler(>=6.0)
            if #available(iOS 18.0, *) { m.faceCulling = .none }
            #endif
        case "eyeball":
            // the whites a touch warmer and dimmer than the texture: real sclera is never paper-white in a face
            if let tex = eyeTexture { m.baseColor = .init(tint: UIColor(red: 0.886, green: 0.851, blue: 0.816, alpha: 1), texture: MaterialParameters.Texture(tex, sampler: clampSampler)) }
            m.roughness = .init(floatLiteral: 0.25)
            m.clearcoat = .init(floatLiteral: 1.0)
            m.clearcoatRoughness = .init(floatLiteral: 0.03)
        case "cornea":
            m.baseColor = .init(tint: .white)
            m.roughness = .init(floatLiteral: 0.02)
            m.blending = .transparent(opacity: .init(floatLiteral: 0.08))
        case "cloth":
            m.baseColor = .init(tint: UIColor(hex: 0x141518))
            m.roughness = .init(floatLiteral: 0.9)
            m.specular = .init(floatLiteral: 0.25)
        case "hair":
            m.baseColor = .init(tint: Theme.uiHair)
            m.roughness = .init(floatLiteral: 0.6)
            m.specular = .init(floatLiteral: 0.5)
        case "brows":
            m.baseColor = .init(tint: Theme.uiBrows)
            m.roughness = .init(floatLiteral: 0.7)
        case "lips":
            m.baseColor = .init(tint: Theme.uiLips)
            m.roughness = .init(floatLiteral: 0.45)
            m.specular = .init(floatLiteral: 0.45)
        case "sclera":
            m.baseColor = .init(tint: Theme.uiSclera)
            m.roughness = .init(floatLiteral: 0.25)
        case "iris":
            m.baseColor = .init(tint: Theme.uiIris)
            m.roughness = .init(floatLiteral: 0.2)
        case "pupil":
            m.baseColor = .init(tint: Theme.uiPupil)
            m.roughness = .init(floatLiteral: 0.1)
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
