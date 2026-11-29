import SwiftUI
import BodyXCore

/// Sheet for a training target tapped on the hero sculpture: what it is, which exercises train it
/// (ranked by role), and a way into the detailed 3D anatomy.
struct TargetSheet: View {
    @EnvironmentObject private var app: AppModel
    let targetId: String

    private var target: TrainingTarget? { app.library?.targetsById[targetId] }

    var body: some View {
        NavigationStack {
            ScrollView {
                if let t = target {
                    VStack(alignment: .leading, spacing: 18) {
                        VStack(alignment: .leading, spacing: 4) {
                            Eyebrow(text: "\(BodyGroup.named(t.group).name) · both sides")
                            Text(t.name).font(Theme.display(36))
                            Text(t.anatomical).font(.system(size: 14)).foregroundStyle(Theme.secondaryText)
                            if let note = t.note {
                                Text(note).font(.system(size: 15)).foregroundStyle(Theme.graphite).padding(.top, 4)
                            }
                        }
                        exercises(t)
                        HStack(spacing: 10) {
                            NavigationLink(value: GroupRoute(group: t.group)) {
                                Label(BodyGroup.named(t.group).name, systemImage: "square.grid.2x2")
                                    .font(.system(size: 14, weight: .semibold))
                                    .padding(.horizontal, 14).padding(.vertical, 10)
                            }
                            .glassCapsule()
                            Button {
                                open3D(t)
                            } label: {
                                Label("Anatomy in 3D", systemImage: "rotate.3d")
                                    .font(.system(size: 14, weight: .semibold))
                                    .padding(.horizontal, 14).padding(.vertical, 10)
                            }
                            .glassCapsule()
                        }
                        .foregroundStyle(Theme.ink)
                    }
                    .padding(.horizontal, 20)
                    .padding(.top, 18)
                    .padding(.bottom, 40)
                }
            }
            .background(Theme.plaster.opacity(0.4))
            .navigationDestination(for: Exercise.self) { ex in
                ExerciseDetailView(exercise: ex, embedsSculpture: false)
            }
            .navigationDestination(for: GroupRoute.self) { route in
                GroupDetailView(group: route.group)
            }
        }
    }

    @ViewBuilder
    private func exercises(_ t: TrainingTarget) -> some View {
        let ranked = app.library?.exercises(forTargets: [t.id]) ?? []
        if !ranked.isEmpty {
            VStack(alignment: .leading, spacing: 0) {
                Text("Best trained by").font(.system(size: 17, weight: .bold)).padding(.bottom, 6)
                ForEach(RankedExercise.list(ranked.prefix(8))) { item in
                    NavigationLink(value: item.exercise) {
                        HStack {
                            VStack(alignment: .leading, spacing: 2) {
                                Text(item.exercise.name).font(.system(size: 15, weight: .semibold)).foregroundStyle(Theme.ink)
                                Text(item.exercise.equipmentLabel).font(.system(size: 12)).foregroundStyle(Theme.secondaryText)
                            }
                            Spacer()
                            Text(item.role.label)
                                .font(.system(size: 11, weight: .semibold))
                                .padding(.horizontal, 8).padding(.vertical, 3)
                                .background(item.role == .primary ? Theme.ink : Theme.ink.opacity(0.07), in: Capsule())
                                .foregroundStyle(item.role == .primary ? Color.white : Theme.ink)
                            if item.exercise.lab != nil {
                                Image(systemName: "waveform.path.ecg").font(.system(size: 12)).foregroundStyle(Theme.ember)
                            }
                        }
                        .padding(.vertical, 10)
                    }
                    .buttonStyle(.plain)
                    Divider()
                }
            }
            .card()
        }
    }

    private func open3D(_ t: TrainingTarget) {
        let ids = app.structureIds(forTarget: t.id)
        app.selectTarget(nil)
        app.atlasMode = .sculpture
        if let first = ids.first {
            app.select(first)
        }
    }
}
