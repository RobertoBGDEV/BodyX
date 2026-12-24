// Stand-in for Apple's ARKit, only so tools/app_check/check.sh can type-check the app on Linux. It does nothing.
@_exported import RealityKit
open class ARConfiguration { public struct FrameSemantics: OptionSet { public let rawValue: Int; public init(rawValue: Int) { self.rawValue = rawValue }; public static let personSegmentationWithDepth = FrameSemantics(rawValue: 1) }; public var frameSemantics: FrameSemantics = []; public class func supportsFrameSemantics(_ f: FrameSemantics) -> Bool { false } }
open class ARWorldTrackingConfiguration: ARConfiguration { public override init() {}; public struct PlaneDetection: OptionSet { public let rawValue: Int; public init(rawValue: Int) { self.rawValue = rawValue }; public static let horizontal = PlaneDetection(rawValue: 1) }; public var planeDetection: PlaneDetection = []; public enum ET { case automatic }; public var environmentTexturing = ET.automatic }
open class ARSession { public func run(_ c: ARConfiguration) {}; public func pause() {} }
public class ARRaycastResult { public var worldTransform: simd_float4x4 { fatalError() } }
extension ARView { public var session: ARSession { ARSession() }; public enum Allow { case estimatedPlane }; public enum Align { case horizontal }; public func raycast(from: CGPoint, allowing: Allow, alignment: Align) -> [ARRaycastResult] { [] } }
open class ARCoachingOverlayView: UIView { public override init() { super.init() }; public enum G { case horizontalPlane }; public var session: ARSession?; public var goal = G.horizontalPlane; public var activatesAutomatically = true }
