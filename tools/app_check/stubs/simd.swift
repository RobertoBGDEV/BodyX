// Stand-in for Apple's simd, only so tools/app_check/check.sh can type-check the app on Linux. It does nothing.
@_exported import Foundation
public struct simd_quatf: Sendable { public init(angle: Float, axis: SIMD3<Float>) {}; public init() {}; public init(ix: Float, iy: Float, iz: Float, r: Float) {}; public init(vector: SIMD4<Float>) {} }
public struct simd_float4x4: Sendable { public var columns: (SIMD4<Float>, SIMD4<Float>, SIMD4<Float>, SIMD4<Float>) }
public let matrix_identity_float4x4 = simd_float4x4(columns: (.zero, .zero, .zero, .zero))
public typealias float4x4 = simd_float4x4
