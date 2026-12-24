// Stand-in for Apple's Metal, only so tools/app_check/check.sh can type-check the app on Linux. It does nothing.
@_exported import Foundation
public protocol MTLDevice: AnyObject { func makeDefaultLibrary() -> MTLLibrary?; func makeComputePipelineState(function: MTLFunction) throws -> MTLComputePipelineState; func makeTexture(descriptor: MTLTextureDescriptor) -> MTLTexture? }
public protocol MTLLibrary: AnyObject { func makeFunction(name: String) -> MTLFunction? }
public protocol MTLFunction: AnyObject {}
public protocol MTLComputePipelineState: AnyObject { var threadExecutionWidth: Int { get }; var maxTotalThreadsPerThreadgroup: Int { get } }
public protocol MTLTexture: AnyObject { var width: Int { get }; var height: Int { get } }
public protocol MTLCommandBuffer: AnyObject { func makeBlitCommandEncoder() -> MTLBlitCommandEncoder?; func makeComputeCommandEncoder() -> MTLComputeCommandEncoder? }
public protocol MTLBlitCommandEncoder: AnyObject { func copy(from: MTLTexture, to: MTLTexture); func endEncoding() }
public protocol MTLComputeCommandEncoder: AnyObject { func setComputePipelineState(_ s: MTLComputePipelineState); func setTexture(_ t: MTLTexture?, index: Int); func dispatchThreads(_ t: MTLSize, threadsPerThreadgroup: MTLSize); func endEncoding() }
public struct MTLSize { public init(width: Int, height: Int, depth: Int) {} }
public enum MTLPixelFormat { case rgba16Float }
public struct MTLTextureUsage: OptionSet { public let rawValue: UInt; public init(rawValue: UInt) { self.rawValue = rawValue }; public static let shaderRead = MTLTextureUsage(rawValue: 1), shaderWrite = MTLTextureUsage(rawValue: 2) }
public enum MTLStorageMode { case `private`, shared }
open class MTLTextureDescriptor { public static func texture2DDescriptor(pixelFormat: MTLPixelFormat, width: Int, height: Int, mipmapped: Bool) -> MTLTextureDescriptor { fatalError() }; public var usage: MTLTextureUsage = []; public var storageMode: MTLStorageMode = .shared }
public func MTLCreateSystemDefaultDevice() -> MTLDevice? { nil }
public enum MTLSamplerAddressMode { case `repeat`, clampToEdge }
public enum MTLSamplerMinMagFilter { case linear }
public enum MTLSamplerMipFilter { case linear }
open class MTLSamplerDescriptor { public init() {}; public var sAddressMode = MTLSamplerAddressMode.repeat, tAddressMode = MTLSamplerAddressMode.repeat; public var minFilter = MTLSamplerMinMagFilter.linear, magFilter = MTLSamplerMinMagFilter.linear; public var mipFilter = MTLSamplerMipFilter.linear; public var maxAnisotropy = 1 }
