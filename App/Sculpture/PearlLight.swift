import BodyXCore
import Metal
import RealityKit
import UIKit

/// The material of the clay bodies (Pearl.metal): matte black, giving off its own light. One value per muscle says
/// which colour, how bright and what kind of surface it is.
@MainActor
final class PearlLight {
    /// What a mesh is, for the shader.
    struct Kind: OptionSet {
        let rawValue: Int
        /// the map's and explore's colours
        static let chart = Kind(rawValue: 1)
        /// a deep muscle, seen through the glass body
        static let deep = Kind(rawValue: 2)
        /// the body turned to glass
        static let glass = Kind(rawValue: 4)
        /// bare skin: no fibres
        static let skin = Kind(rawValue: 8)
        /// Reduce Motion: the light holds still
        static let still = Kind(rawValue: 16)
        /// equipment: only the outline, dimmer than the body's
        static let kit = Kind(rawValue: 32)
    }

    private let surface: CustomMaterial
    private let backdrop: CustomMaterial
    private static let backdropDistance: Float = 30

    init?() {
        // both give out their colour and take no light, so what the shader says is what you see
        guard let library = MTLCreateSystemDefaultDevice()?.makeDefaultLibrary(),
              let surface = try? CustomMaterial(surfaceShader: .init(named: "pearlSurface", in: library), lightingModel: .unlit),
              let backdrop = try? CustomMaterial(surfaceShader: .init(named: "pearlBackdrop", in: library), lightingModel: .unlit)
        else { return nil }
        self.surface = surface
        self.backdrop = backdrop
    }

    /// `color` is 0xRRGGBB, `strength` 0 (unlit) to about 1.1.
    func material(color: UInt32, strength: Float, kind: Kind) -> CustomMaterial {
        var m = surface
        m.custom.value = [Float(color), strength, kind.contains(.still) ? 0.5 : -1, Float(kind.rawValue)]
        return m
    }

    /// The air behind the body: a sheet that hangs far behind it and moves with the camera.
    func makeBackdrop(fieldOfView: Float, still: Bool) -> ModelEntity {
        let height = 2 * Self.backdropDistance * tan(fieldOfView * .pi / 360)
        var m = backdrop
        m.custom.value = [height, 0, still ? 0.5 : -1, 0]
        let sheet = ModelEntity(mesh: .generatePlane(width: height * 3, height: height * 1.5), materials: [m])
        sheet.position = [0, 0, -Self.backdropDistance]
        return sheet
    }

    /// Texture coordinates for the shader: x across the muscle's fibres (far below 0 where the pack knows no fibre
    /// direction), y the distance to the muscle's border.
    nonisolated static func coordinates(_ mesh: BXMMesh, border: [Float]?) -> [SIMD2<Float>] {
        mesh.uvs.enumerated().map { i, uv in
            SIMD2(uv == .zero ? -1000 : uv.x, border?[i] ?? MeshBorder.far)
        }
    }

    /// Every surface muscle's border distances, worked out side by side (a second or two of work in all).
    nonisolated static func borders(_ meshes: [BXMMesh]) async -> [String: [Float]] {
        await withTaskGroup(of: (String, [Float]).self) { group in
            for m in meshes { group.addTask { (m.id, MeshBorder.distances(m)) } }
            var out: [String: [Float]] = [:]
            for await (id, d) in group { out[id] = d }
            return out
        }
    }
}

extension UIColor {
    /// 0xRRGGBB
    var hexValue: UInt32 {
        var r: CGFloat = 0, g: CGFloat = 0, b: CGFloat = 0, a: CGFloat = 0
        getRed(&r, green: &g, blue: &b, alpha: &a)
        func byte(_ x: CGFloat) -> UInt32 { UInt32(min(max(x, 0), 1) * 255 + 0.5) }
        return byte(r) << 16 | byte(g) << 8 | byte(b)
    }
}
