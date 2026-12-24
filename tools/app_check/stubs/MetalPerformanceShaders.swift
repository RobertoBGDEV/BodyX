// Stand-in for Apple's MetalPerformanceShaders, only so tools/app_check/check.sh can type-check the app on Linux. It does nothing.
@_exported import Metal
public enum MPSImageEdgeMode { case zero, clamp }
open class MPSUnaryImageKernel { public var edgeMode = MPSImageEdgeMode.zero; public func encode(commandBuffer: MTLCommandBuffer, sourceTexture: MTLTexture, destinationTexture: MTLTexture) {} }
open class MPSImageGaussianBlur: MPSUnaryImageKernel { public init(device: MTLDevice, sigma: Float) {} }
open class MPSImageBilinearScale: MPSUnaryImageKernel { public init(device: MTLDevice) {} }
