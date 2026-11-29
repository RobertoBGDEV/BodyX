import SwiftUI
import UIKit

/// Hosts the shared sculpture. Whenever a host enters the window it adopts the RealityKit view,
/// so the atlas, the exercise lab and the balance map can all show the same loaded model.
struct SculptureView: UIViewRepresentable {
    @ObservedObject var controller: SculptureController

    func makeUIView(context: Context) -> SculptureHostView {
        let v = SculptureHostView()
        v.controller = controller
        v.backgroundColor = Theme.uiBackground
        return v
    }

    func updateUIView(_ uiView: SculptureHostView, context: Context) {
        uiView.controller = controller
        if uiView.window != nil { controller.attach(to: uiView) }
    }
}

final class SculptureHostView: UIView {
    weak var controller: SculptureController?

    override func didMoveToWindow() {
        super.didMoveToWindow()
        if window != nil, let controller {
            MainActor.assumeIsolated { controller.attach(to: self) }
        }
    }
}
