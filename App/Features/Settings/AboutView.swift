import SwiftUI

/// Settings, credits and the CC BY-SA attribution the anatomy model requires.
struct AboutView: View {
    @Environment(\.dismiss) private var dismiss
    @AppStorage("haptics") private var haptics = true
    @AppStorage("restSeconds") private var restSeconds = 120
    @AppStorage("onboarded") private var onboarded = true

    var body: some View {
        NavigationStack {
            List {
                Section("Preferences") {
                    Toggle("Haptics", isOn: $haptics)
                    Stepper("Rest timer: \(restSeconds / 60):\(String(format: "%02d", restSeconds % 60))", value: $restSeconds, in: 30...300, step: 15)
                    Button("Show onboarding again") { onboarded = false; dismiss() }
                }
                Section("How to read BodyX") {
                    Text("Curves show the relative shape of muscle activation (%MVIC) across a rep, synthesised from the cited studies. \"Share of the work\" bars are modelled estimates with lower confidence. EMG shows activation, not growth.")
                    Text("BodyX is an educational tool and does not give medical advice. If something hurts, stop and see a physiotherapist.")
                }
                .font(.system(size: 14))
                Section("Anatomy model") {
                    Text("The sculpture is derived from Z-Anatomy, the libre 3D atlas of anatomy (CC BY-SA 4.0), which is based on BodyParts3D by The Database Center for Life Science (CC BY-SA 2.1 Japan). Our processed model is shared under CC BY-SA 4.0.")
                    Link("Z-Anatomy", destination: URL(string: "https://github.com/Z-Anatomy/Models-of-human-anatomy")!)
                    Link("BodyParts3D", destination: URL(string: "https://dbarchive.biosciencedbc.jp/en/bodyparts3d/download.html")!)
                    Text("Muscle definitions are adapted from Wikipedia (CC BY-SA 3.0) via Z-Anatomy.")
                }
                .font(.system(size: 14))
            }
            .navigationTitle("About BodyX")
            .toolbar { ToolbarItem(placement: .confirmationAction) { Button("Done") { dismiss() } } }
        }
    }
}
