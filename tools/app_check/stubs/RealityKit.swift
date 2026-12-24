// Stand-in for Apple's RealityKit, only so tools/app_check/check.sh can type-check the app on Linux. It does nothing.
@_exported import UIKit
@_exported import Metal
@_exported import simd
import Combine
@MainActor open class Entity { public init() {}; public var name = ""; public var isEnabled = true; public var position: SIMD3<Float> = .zero; public var transform = Transform(); public var orientation = simd_quatf(); public var scale: SIMD3<Float> = .one; public func addChild(_ e: Entity) {}; public func removeFromParent() {}
  public func look(at: SIMD3<Float>, from: SIMD3<Float>, relativeTo: Entity?) {}; public func clone(recursive: Bool) -> Self { self }; public func setTransformMatrix(_ m: simd_float4x4, relativeTo: Entity?) {}
  public struct ComponentSet { public mutating func set<T: Component>(_ c: T) {}; public mutating func remove(_ t: Component.Type) {} }; public var components = ComponentSet() }
public protocol Component {}
public struct OpacityComponent: Component { public init(opacity: Float) {} }
public protocol Material {}
public struct Transform { public init() {}; public init(scale: SIMD3<Float>, rotation: simd_quatf, translation: SIMD3<Float>) {}; public var scale: SIMD3<Float> = .one, rotation = simd_quatf(), translation: SIMD3<Float> = .zero }
public struct ModelComponent: Component { public var mesh: MeshResource; public var materials: [any Material]; public var boundsMargin: Float }
open class ModelEntity: Entity { public override init() {}; public init(mesh: MeshResource, materials: [any Material]) {}; public var model: ModelComponent?; public var jointNames: [String] { [] }; public var jointTransforms: [Transform] = [] }
open class AnchorEntity: Entity { public enum T { case zero }; public init(world: SIMD3<Float>) {}; public init(world: simd_float4x4) {} }
public struct PerspectiveCameraComponent { public var fieldOfViewInDegrees: Float; public var near: Float; public var far: Float }
open class PerspectiveCamera: Entity { public override init() {}; public var camera = PerspectiveCameraComponent(fieldOfViewInDegrees: 1, near: 1, far: 1) }
public struct DirectionalLightComponent { public var color: UIColor; public var intensity: Float; public struct Shadow { public init(maximumDistance: Float, depthBias: Float) {} } }
open class DirectionalLight: Entity { public override init() {}; public var light = DirectionalLightComponent(color: .white, intensity: 1); public var shadow: DirectionalLightComponent.Shadow? }
@MainActor public final class MeshResource { public static func generate(from: [MeshDescriptor]) throws -> MeshResource { fatalError() }; public static func generate(from: Contents) throws -> MeshResource { fatalError() }
  public struct Skeleton { public init(id: String, joints: [Joint]) {}; public struct Joint { public init(name: String, parentIndex: Int?, inverseBindPoseMatrix: simd_float4x4, restPoseTransform: Transform) {} } }
  public struct JointInfluences { public init(influences: MeshBuffers.JointInfluences, influencesPerVertex: Int) {} }
  public struct Part { public init(id: String, materialIndex: Int) {}; public var skeletonID: String?; public var triangleIndices: MeshBuffers.TriangleIndices?; public var jointInfluences: JointInfluences?; public var positions: MeshBuffers.Positions = []; public var normals: MeshBuffers.Normals?; public var textureCoordinates: MeshBuffers.TextureCoordinates?; public var tangents: MeshBuffers.Tangents?; public var bitangents: MeshBuffers.Tangents? }
  public struct Model { public init(id: String, parts: [Part]) {} }
  public struct Instance { public init(id: String, model: String, at: simd_float4x4?) {} }
  public struct Contents { public init() {}; public var skeletons = MeshCollection<Skeleton>(); public var models = MeshCollection<Model>(); public var instances = MeshCollection<Instance>() }
  public static func generatePlane(width: Float, height: Float, cornerRadius: Float = 0) -> MeshResource { fatalError() } }
public struct MeshCollection<E>: ExpressibleByArrayLiteral { public init() {}; public init(arrayLiteral e: E...) {} }
public struct MeshJointInfluence { public init(jointIndex: Int, weight: Float) {} }
public struct MeshBuffer<E>: ExpressibleByArrayLiteral { public init(_ a: [E]) {}; public init(arrayLiteral e: E...) {} }
public enum MeshBuffers { public typealias Positions = MeshBuffer<SIMD3<Float>>; public typealias Normals = MeshBuffer<SIMD3<Float>>; public typealias Tangents = MeshBuffer<SIMD3<Float>>; public typealias TriangleIndices = MeshBuffer<UInt32>; public typealias JointInfluences = MeshBuffer<MeshJointInfluence>; public typealias TextureCoordinates = MeshBuffer<SIMD2<Float>> }
public struct MeshDescriptor { public init(name: String) {}; public var positions: MeshBuffers.Positions = []; public var normals: MeshBuffers.Normals?; public var textureCoordinates: MeshBuffers.TextureCoordinates?; public var tangents: MeshBuffers.Tangents?; public var bitangents: MeshBuffers.Tangents?
  public enum Primitives { case triangles([UInt32]) }; public var primitives: Primitives?; public enum Materials { case allFaces(UInt32), perFace([UInt32]) }; public var materials: Materials = .allFaces(0) }
@MainActor public final class TextureResource { public enum Semantic { case color, normal, raw }; public enum MipmapsMode { case none, allocateAndGenerateAll }
  public struct CreateOptions { public init(semantic: Semantic?, mipmapsMode: MipmapsMode = .allocateAndGenerateAll) {} }
  public static func load(contentsOf: URL, withName: String?, options: CreateOptions) throws -> TextureResource { fatalError() }; public static func generate(from: CGImage, withName: String? = nil, options: CreateOptions) throws -> TextureResource { fatalError() } }
public final class EnvironmentResource { public static func generate(fromEquirectangular: CGImage) throws -> EnvironmentResource { fatalError() } }
public enum MaterialParameters { public struct Texture { public struct Sampler { public init(_ d: MTLSamplerDescriptor) {} }; public init(_ r: TextureResource) {}; public init(_ r: TextureResource, sampler: Sampler) {} } ; public enum FaceCulling { case none, back, front } }
public struct ScalarParameter: ExpressibleByFloatLiteral, ExpressibleByIntegerLiteral { public init(integerLiteral: Int) {}; public init(floatLiteral: Float) {}; public init(scale: Float = 1, texture: MaterialParameters.Texture? = nil) {} }
public struct ColorParameter { public init(tint: UIColor = .white, texture: MaterialParameters.Texture? = nil) {} }
public struct PhysicallyBasedMaterial: Material { public init() {}; public typealias SheenColor = ColorParameter; public struct Normal { public init(texture: MaterialParameters.Texture? = nil) {} }; public struct AO { public init(texture: MaterialParameters.Texture? = nil) {} }
  public var baseColor = ColorParameter(); public var metallic: ScalarParameter = 0, roughness: ScalarParameter = 0, specular: ScalarParameter = 0, clearcoat: ScalarParameter = 0, clearcoatRoughness: ScalarParameter = 0; public var normal = Normal(); public var ambientOcclusion = AO(); public var sheen: SheenColor?; public enum Blending { case opaque, transparent(opacity: ScalarParameter) }; public var blending: Blending = .opaque; public var opacityThreshold: Float?; public var faceCulling: MaterialParameters.FaceCulling = .back }
public struct CustomMaterial: Material { public struct SurfaceShader { public init(named: String, in: MTLLibrary) {} }; public enum LightingModel { case lit, unlit, clearcoat }; public init(surfaceShader: SurfaceShader, lightingModel: LightingModel) throws {}
  public struct Custom { public var value: SIMD4<Float> = .zero; public struct Texture { public init(_ r: TextureResource) {} }; public var texture: Texture? }; public var custom = Custom(); public var faceCulling: MaterialParameters.FaceCulling = .back }
public enum SceneEvents { public struct Update { public var deltaTime: TimeInterval } }
@MainActor open class Scene { public func addAnchor(_ a: AnchorEntity) {}; public func subscribe<E>(to: E.Type, _ h: @escaping (E) -> Void) -> any Cancellable { fatalError() } }
open class ARView: UIView { public enum CameraMode { case ar, nonAR }; public init(frame: CGRect, cameraMode: CameraMode, automaticallyConfigureSession: Bool) { super.init(frame: frame) }
  public struct Environment { public enum Background { case color(UIColor) }; public var background: Background; public struct Lighting { public var resource: EnvironmentResource?; public var intensityExponent: Float }; public var lighting: Lighting }
  public var environment = Environment(background: .color(.white), lighting: .init(resource: nil, intensityExponent: 0)); public var scene = Scene()
  public struct RenderOptions: OptionSet { public let rawValue: Int; public init(rawValue: Int) { self.rawValue = rawValue }; public static let disableMotionBlur = RenderOptions(rawValue: 1), disableDepthOfField = RenderOptions(rawValue: 2), disableCameraGrain = RenderOptions(rawValue: 4) }; public var renderOptions: RenderOptions = []
  public struct PostProcessContext { public var commandBuffer: any MTLCommandBuffer; public var device: any MTLDevice; public var sourceColorTexture: any MTLTexture; public var targetColorTexture: any MTLTexture }
  public struct RenderCallbacks { public var prepareWithDevice: ((any MTLDevice) -> Void)?; public var postProcess: ((PostProcessContext) -> Void)? }; public var renderCallbacks = RenderCallbacks()
  public func ray(through: CGPoint) -> (origin: SIMD3<Float>, direction: SIMD3<Float>)? { nil } }
