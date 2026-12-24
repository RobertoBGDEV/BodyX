import Metal
import MetalPerformanceShaders
import RealityKit

/// The soft glow round everything bright on the clay bodies: after each frame the bright parts are picked out
/// (pearlGlowPick), blurred near and wide, and added back (pearlGlowAdd, Pearl.metal). If any of it cannot run on a
/// device, the frame is passed on as it is.
final class PearlGlow {
    private var ready = false
    private var pick: MTLComputePipelineState?
    private var add: MTLComputePipelineState?
    private var blur: MPSImageGaussianBlur?
    private var shrink: MPSImageBilinearScale?
    /// near: a quarter of the picture's size; wide: a sixteenth. One of each to draw in and one to blur into
    private var near: [MTLTexture] = []
    private var wide: [MTLTexture] = []

    private func prepare(_ device: MTLDevice) {
        ready = true
        guard let library = device.makeDefaultLibrary() else { return }
        pick = library.makeFunction(name: "pearlGlowPick").flatMap { try? device.makeComputePipelineState(function: $0) }
        add = library.makeFunction(name: "pearlGlowAdd").flatMap { try? device.makeComputePipelineState(function: $0) }
        let blur = MPSImageGaussianBlur(device: device, sigma: 3)
        blur.edgeMode = .clamp
        self.blur = blur
        shrink = MPSImageBilinearScale(device: device)
    }

    func draw(_ context: ARView.PostProcessContext) {
        if !ready { prepare(context.device) }
        let picture = context.sourceColorTexture
        guard let pick, let add, let blur, let shrink, makeTextures(context.device, picture.width, picture.height) else {
            pass(context)
            return
        }
        let commands = context.commandBuffer
        run(pick, on: commands, textures: [picture, near[0]])
        shrink.encode(commandBuffer: commands, sourceTexture: near[0], destinationTexture: wide[0])
        blur.encode(commandBuffer: commands, sourceTexture: near[0], destinationTexture: near[1])
        blur.encode(commandBuffer: commands, sourceTexture: wide[0], destinationTexture: wide[1])
        run(add, on: commands, textures: [picture, near[1], wide[1], context.compatibleTargetTexture])
    }

    private func pass(_ context: ARView.PostProcessContext) {
        guard let blit = context.commandBuffer.makeBlitCommandEncoder() else { return }
        blit.copy(from: context.sourceColorTexture, to: context.targetColorTexture)
        blit.endEncoding()
    }

    private func run(_ pipeline: MTLComputePipelineState, on commands: MTLCommandBuffer, textures: [MTLTexture]) {
        guard let encoder = commands.makeComputeCommandEncoder(), let out = textures.last else { return }
        encoder.setComputePipelineState(pipeline)
        for (i, t) in textures.enumerated() { encoder.setTexture(t, index: i) }
        let w = pipeline.threadExecutionWidth
        encoder.dispatchThreads(MTLSize(width: out.width, height: out.height, depth: 1),
                                threadsPerThreadgroup: MTLSize(width: w, height: pipeline.maxTotalThreadsPerThreadgroup / w, depth: 1))
        encoder.endEncoding()
    }

    private func makeTextures(_ device: MTLDevice, _ width: Int, _ height: Int) -> Bool {
        func pair(_ by: Int) -> [MTLTexture] {
            let d = MTLTextureDescriptor.texture2DDescriptor(pixelFormat: .rgba16Float, width: (width + by - 1) / by, height: (height + by - 1) / by, mipmapped: false)
            d.usage = [.shaderRead, .shaderWrite]
            d.storageMode = .private
            return (0..<2).compactMap { _ in device.makeTexture(descriptor: d) }
        }
        if near.first?.width != (width + 3) / 4 || near.first?.height != (height + 3) / 4 {
            near = pair(4)
            wide = pair(16)
        }
        return near.count == 2 && wide.count == 2
    }
}
