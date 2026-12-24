import SwiftUI
import BodyXCore

/// The tools of the older models (skin that opens, layers that peel, a skeleton, the turntable), shown only in a
/// build without the clay bodies.
struct OlderModelTools: View {
    @EnvironmentObject private var app: AppModel
    @ObservedObject var sculpture: SculptureController

    var body: some View {
        VStack(spacing: 8) {
            if app.heroShown != nil {
                RoundButton(icon: "rotate.3d", label: "Body in 3D") { app.selectTarget(nil); app.atlasMode = .sculpture }
                RoundButton(icon: "arrow.counterclockwise", label: "Show the whole body") { app.selectTarget(nil) }
            } else {
                if sculpture.hasSkin {
                    RoundButton(icon: "square.3.layers.3d", label: sculpture.revealAll ? "Cover with skin" : "Show every muscle", on: sculpture.revealAll) {
                        sculpture.presentation = .anatomy
                        sculpture.revealAll.toggle()
                    }
                }
                Menu {
                    Picker("Depth", selection: $sculpture.peelDepth) {
                        Text("Surface").tag(0)
                        Text("Peel one layer").tag(1)
                        Text("Peel two layers").tag(2)
                        Text("Peel three layers").tag(3)
                        Text("Deepest").tag(4)
                    }
                } label: {
                    RoundIcon(icon: "square.3.layers.3d.down.right")
                }
                .accessibilityLabel("Muscle layers")
                RoundButton(icon: "figure.walk", label: sculpture.showBones ? "Hide the skeleton" : "Show the skeleton", on: sculpture.showBones) {
                    sculpture.showBones.toggle()
                }
                RoundButton(icon: "arrow.triangle.2.circlepath", label: "Turn the body round") { sculpture.turnRound() }
                if app.hero != nil {
                    RoundButton(icon: "photo.artframe", label: "Turntable") { app.closePage(); app.atlasMode = .hero }
                }
                RoundButton(icon: "arrow.counterclockwise", label: "Show the whole body") {
                    sculpture.isolate(nil)
                    sculpture.restoreSkin()
                    sculpture.resetView()
                }
            }
        }
    }
}
