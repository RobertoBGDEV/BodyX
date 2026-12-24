import SwiftUI

/// Settings, credits and the CC BY-SA attribution the anatomy model requires.
struct AboutView: View {
    @EnvironmentObject private var app: AppModel
    let onClose: () -> Void
    @AppStorage("haptics") private var haptics = true
    @AppStorage("restSeconds") private var restSeconds = 120
    @AppStorage("onboarded") private var onboarded = true

    var body: some View {
        NavigationStack {
            List {
                Group {
                    Section("Body") {
                        Picker("Body", selection: Binding(get: { app.variant }, set: { v in Task { await app.switchModel(to: v) } })) {
                            ForEach(AppModel.ModelVariant.available) { v in
                                VStack(alignment: .leading) {
                                    Text(v.title)
                                    Text(v.subtitle).font(Theme.text(13)).foregroundStyle(Theme.soft)
                                }
                                .tag(v)
                            }
                        }
                        .pickerStyle(.inline)
                        .labelsHidden()
                    }
                    Section("Preferences") {
                        Toggle("Haptics", isOn: $haptics)
                        if AppModel.showsTraining { Stepper("Rest timer: \(restSeconds / 60):\(String(format: "%02d", restSeconds % 60))", value: $restSeconds, in: 30...300, step: 15) }
                        Button("Show the welcome screen again") { onboarded = false; onClose() }
                    }
                    Section("How to read BodyX") {
                        Text("White muscles do most of the work, blue ones help and grey-blue ones keep you steady. The bars show how hard each one works: solid where a study measured it, outlined where it is estimated from how the exercise moves. How hard a muscle works in one rep does not tell you how much it will grow.")
                        Text("BodyX is an educational tool and does not give medical advice. If something hurts, stop and see a physiotherapist.")
                    }
                    .font(Theme.text(15))
                    Section("Anatomy model") {
                        Text("The sculpture is derived from Z-Anatomy, the libre 3D atlas of anatomy (CC BY-SA 4.0), which is based on BodyParts3D by The Database Center for Life Science (CC BY-SA 2.1 Japan). Our processed model is shared under CC BY-SA 4.0.")
                        Link("Z-Anatomy", destination: URL(string: "https://github.com/Z-Anatomy/Models-of-human-anatomy")!)
                        Link("BodyParts3D", destination: URL(string: "https://dbarchive.biosciencedbc.jp/en/bodyparts3d/download.html")!)
                        Text("Muscle definitions are adapted from Wikipedia (CC BY-SA 3.0) via Z-Anatomy.")
                        Text("The athlete’s body uses the MakeHuman base mesh (CC0). The head adapts the Infinite 3D Head Scan by Lee Perry-Smith (CC BY 3.0). Body skin detail incorporates the head scan and textures from Microsoft Rocketbox (MIT licence, © 2020 Microsoft).")
                        Link("Infinite head scan and attribution", destination: URL(string: "https://github.com/mrdoob/three.js/tree/r180/examples/models/gltf/LeePerrySmith")!)
                        Link("Microsoft Rocketbox", destination: URL(string: "https://github.com/microsoft/Microsoft-Rocketbox")!)
                        Text("Type: Unbounded and Inter Tight (SIL Open Font License 1.1).")
                    }
                    .font(Theme.text(15))
                }
                .listRowBackground(Theme.raise)
            }
            .pageList()
            .navigationTitle("About BodyX")
            .navigationBarTitleDisplayMode(.inline)
            .toolbar { ToolbarItem(placement: .confirmationAction) { Button("Done") { onClose() } } }
        }
    }
}
