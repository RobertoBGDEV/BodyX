// Stand-in for Apple's simd, only so tools/app_check/check.sh can type-check the app on Linux. It does nothing.
@_exported import Foundation
public struct simd_quatf: Sendable { public init(angle: Float, axis: SIMD3<Float>) {}; public init() {} }
public struct simd_float4x4: Sendable {}
public typealias float4x4 = simd_float4x4
