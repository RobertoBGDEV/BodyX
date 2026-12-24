import SwiftUI
import BodyXCore

/// The page of a muscle tapped on the turntable (older models only): what it is and which exercises train it.
struct TargetSheet: View {
    @EnvironmentObject private var app: AppModel
    let targetId: String

    var body: some View {
        ScrollView {
            if let t = app.library?.targetsById[targetId] {
                VStack(alignment: .leading, spacing: 18) {
                    VStack(alignment: .leading, spacing: 6) {
                        Text(t.name).font(Theme.display(24)).accessibilityAddTraits(.isHeader)
                        Text(t.anatomical).font(Theme.text(14)).foregroundStyle(Theme.soft)
                        if let note = t.note { Text(note).padding(.top, 4) }
                    }
                    Button("See it in 3D") {
                        let first = app.structureIds(forTarget: t.id).first
                        app.selectTarget(nil)
                        app.atlasMode = .sculpture
                        app.select(first)
                    }
                    .buttonStyle(PillButtonStyle(glows: true))
                    VStack(alignment: .leading, spacing: 4) {
                        Heading(title: "Exercises that train it").padding(.bottom, 4)
                        ForEach(app.library?.hits(forTargets: [t.id]) ?? []) { h in
                            ExerciseLink(exercise: h.exercise) {
                                EffortRow(name: h.exercise.name, note: h.level?.short ?? h.role.label.lowercased(), level: h.level, role: h.role)
                            }
                        }
                    }
                }
                .frame(maxWidth: .infinity, alignment: .leading)
                .padding(20)
            }
        }
        .page()
        .navigationBarTitleDisplayMode(.inline)
    }
}
