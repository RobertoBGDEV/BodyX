import SwiftUI
import RealityKit
import ARKit
import BodyXCore

/// Puts the sculpture in your room: tap a floor to place it, life-size or table-top.
struct ARSculptureView: View {
    @EnvironmentObject private var app: AppModel
    @Environment(\.dismiss) private var dismiss
    let highlightIds: Set<String>
    @State private var lifeSize = true
    @State private var placed = false

    var body: some View {
        ZStack {
            ARPlacementContainer(controller: app.sculpture, highlightIds: highlightIds, lifeSize: lifeSize, placed: $placed)
                .ignoresSafeArea()
            VStack {
                HStack {
                    Button { dismiss() } label: {
                        Image(systemName: "xmark").font(.system(size: 16, weight: .bold)).frame(width: 44, height: 44)
                    }
                    .glassCapsule()
                    .accessibilityLabel("Close AR")
                    Spacer()
                    Text(placed ? "Anchored" : "Find the floor, then tap")
                        .font(.system(size: 13, weight: .semibold))
                        .padding(.horizontal, 12).padding(.vertical, 8)
                        .glassCapsule()
                }
                Spacer()
                Picker("Scale", selection: $lifeSize) {
                    Text("Life size").tag(true)
                    Text("Table").tag(false)
                }
                .pickerStyle(.segmented)
                .frame(width: 220)
                .padding(8)
                .glassSurface(cornerRadius: 16)
            }
            .padding(16)
            .foregroundStyle(Theme.ink)
        }
    }
}

struct ARPlacementContainer: UIViewRepresentable {
    let controller: SculptureController
    let highlightIds: Set<String>
    let lifeSize: Bool
    @Binding var placed: Bool

    func makeCoordinator() -> Coordinator { Coordinator(self) }

    func makeUIView(context: Context) -> ARView {
        let view = ARView(frame: .zero, cameraMode: .ar, automaticallyConfigureSession: false)
        let config = ARWorldTrackingConfiguration()
        config.planeDetection = [.horizontal]
        config.environmentTexturing = .automatic
        if ARWorldTrackingConfiguration.supportsFrameSemantics(.personSegmentationWithDepth) {
            config.frameSemantics.insert(.personSegmentationWithDepth)
        }
        view.session.run(config)
        let coaching = ARCoachingOverlayView()
        coaching.session = view.session
        coaching.goal = .horizontalPlane
        coaching.activatesAutomatically = true
        coaching.frame = view.bounds
        coaching.autoresizingMask = [.flexibleWidth, .flexibleHeight]
        view.addSubview(coaching)
        view.addGestureRecognizer(UITapGestureRecognizer(target: context.coordinator, action: #selector(Coordinator.tap(_:))))
        context.coordinator.view = view
        return view
    }

    func updateUIView(_ uiView: ARView, context: Context) {
        context.coordinator.parent = self
        context.coordinator.applyScale()
    }

    static func dismantleUIView(_ uiView: ARView, coordinator: Coordinator) {
        uiView.session.pause()
    }

    @MainActor
    final class Coordinator: NSObject {
        var parent: ARPlacementContainer
        weak var view: ARView?
        private var anchor: AnchorEntity?
        private var model: Entity?

        init(_ parent: ARPlacementContainer) { self.parent = parent }

        @objc func tap(_ g: UITapGestureRecognizer) {
            guard let view else { return }
            let p = g.location(in: view)
            guard let result = view.raycast(from: p, allowing: .estimatedPlane, alignment: .horizontal).first else { return }
            if anchor == nil {
                let clone = parent.controller.makeClone()
                let a = AnchorEntity(world: result.worldTransform)
                a.addChild(clone)
                view.scene.addAnchor(a)
                anchor = a
                model = clone
                parent.placed = true
                Haptics.success()
            } else {
                anchor?.setTransformMatrix(result.worldTransform, relativeTo: nil)
            }
            applyScale()
        }

        func applyScale() {
            model?.scale = SIMD3<Float>(repeating: parent.lifeSize ? 1 : 0.22)
        }
    }
}
