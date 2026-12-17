import SwiftUI
import BodyXCore

/// The placard for a tapped muscle: its everyday name and what it does, then what trains it.
struct StructureSheet: View {
    @EnvironmentObject private var app: AppModel
    let structureId: String
    @State private var showAR = false

    private var structure: Structure? { app.structure(structureId) }

    var body: some View {
        NavigationStack {
            ScrollView {
                if let s = structure {
                    VStack(alignment: .leading, spacing: 18) {
                        header(s)
                        actions(s)
                        if s.isSelectable, let library = app.library {
                            trainIt(s, library: library)
                        }
                        if let def = app.catalog?.definition(for: s) {
                            definition(def)
                        }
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
            .fullScreenCover(isPresented: $showAR) {
                ARSculptureView(highlightIds: Set([structureId] + (structure.flatMap { app.mirror(of: $0) }.map { [$0.id] } ?? [])))
                    .environmentObject(app)
            }
        }
    }

    private func header(_ s: Structure) -> some View {
        VStack(alignment: .leading, spacing: 4) {
            Eyebrow(text: [BodyGroup.named(s.group).name, s.side.label, layerLabel(s)].filter { !$0.isEmpty }.joined(separator: " · "))
            // the everyday name leads ("Side shoulder"); the anatomical name stays small underneath
            let info = app.library?.muscle(forBase: s.base)
            Text(info?.name ?? s.name).font(Theme.display(32)).fixedSize(horizontal: false, vertical: true)
            if info != nil {
                Text(s.name).font(.system(size: 12.5)).foregroundStyle(Theme.secondaryText)
            }
            if let does = info?.does {
                Text(does).font(.system(size: 16)).foregroundStyle(Theme.ink).padding(.top, 4)
                    .fixedSize(horizontal: false, vertical: true)
            } else if let f = s.function {
                Text(functionLabel(f)).font(Theme.display(16, italic: true)).foregroundStyle(Theme.secondaryText)
            }
            // how its fibres run (drawn on the clay athlete when it is selected)
            if let fibres = info?.fibres {
                (Text("Fibres  ").font(.system(size: 13, weight: .semibold)).foregroundStyle(Theme.ink)
                 + Text(fibres).font(.system(size: 13)).foregroundStyle(Theme.secondaryText))
                    .padding(.top, 2)
                    .fixedSize(horizontal: false, vertical: true)
            }
        }
        .padding(.top, 4)
        .overlay(alignment: .topLeading) {
            Rectangle().fill(Theme.ink).frame(height: 1).offset(y: -8)
        }
    }

    private func actions(_ s: Structure) -> some View {
        ScrollView(.horizontal, showsIndicators: false) {
            HStack(spacing: 8) {
                IsolateButton(sculpture: app.sculpture, ids: {
                    var ids: Set<String> = [s.id]
                    if let m = app.mirror(of: s) { ids.insert(m.id) }
                    return ids
                }())
                if s.isSelectable && BodyGroup.named(s.group).trainable {
                    NavigationLink(value: GroupRoute(group: s.group)) {
                        Label(BodyGroup.named(s.group).name, systemImage: "square.grid.2x2")
                    }
                    .buttonStyle(PillButtonStyle(filled: false))
                }
                Button { app.sculpture.focus(on: s.id) } label: {
                    Label("Zoom", systemImage: "plus.magnifyingglass")
                }
                .buttonStyle(PillButtonStyle(filled: false))
                Button { showAR = true } label: {
                    Label("View in AR", systemImage: "arkit")
                }
                .buttonStyle(PillButtonStyle(filled: false))
            }
        }
    }

    @ViewBuilder
    private func trainIt(_ s: Structure, library: ContentLibrary) -> some View {
        let ranked = library.exercises(forBase: s.base, group: s.group)
        if !ranked.isEmpty {
            VStack(alignment: .leading, spacing: 0) {
                HStack(alignment: .firstTextBaseline) {
                    Text("Exercises that train it").font(.system(size: 17, weight: .bold))
                    Spacer()
                    Eyebrow(text: "best first")
                }
                .padding(.bottom, 6)
                ForEach(RankedExercise.list(ranked.prefix(6))) { item in
                    NavigationLink(value: item.exercise) {
                        HStack(spacing: 12) {
                            Text(String(format: "%02d", item.index + 1)).font(Theme.mono(11)).foregroundStyle(Theme.secondaryText)
                            VStack(alignment: .leading, spacing: 2) {
                                Text(item.exercise.name).font(.system(size: 15, weight: .semibold)).foregroundStyle(Theme.ink)
                                Text(item.exercise.equipmentLabel).font(.system(size: 12)).foregroundStyle(Theme.secondaryText)
                            }
                            Spacer()
                            if item.exercise.lab != nil {
                                Image(systemName: "waveform.path.ecg").font(.system(size: 13)).foregroundStyle(Theme.emberText)
                                    .accessibilityLabel("Has an exercise lab")
                            }
                            RoleBadge(role: item.role.label)
                            Image(systemName: "chevron.right").font(.system(size: 12, weight: .semibold)).foregroundStyle(Theme.secondaryText)
                        }
                        .padding(.vertical, 10)
                    }
                    .buttonStyle(.plain)
                    Divider()
                }
            }
        } else {
            Text("No exercise in the library trains this one directly yet. It is a small or deep muscle that works as part of bigger movements.")
                .font(.footnote).foregroundStyle(Theme.secondaryText)
        }
    }

    /// The encyclopedia text uses anatomy terms, so it stays folded away for whoever wants the detail.
    private func definition(_ text: String) -> some View {
        DisclosureGroup {
            VStack(alignment: .leading, spacing: 8) {
                Text(text).font(.system(size: 14)).lineSpacing(3).foregroundStyle(Theme.ink)
                Text("Text adapted from Wikipedia via Z-Anatomy · CC BY-SA").font(.system(size: 11)).foregroundStyle(Theme.secondaryText)
            }
            .padding(.top, 6)
        } label: {
            Text("Anatomy detail").font(.system(size: 14, weight: .semibold)).foregroundStyle(Theme.ink)
        }
        .tint(Theme.emberText)
        .card()
    }

    private func layerLabel(_ s: Structure) -> String {
        switch s.layer {
        case 0: return ""
        case 1: return "Near the surface"
        default: return "Deep"
        }
    }

    private func functionLabel(_ f: String) -> String {
        switch f {
        case "Flexion": return "Flexor"
        case "Extension": return "Extensor"
        case "Abductor": return "Abductor"
        case "Adductor": return "Adductor"
        case "External rotation": return "External rotator"
        case "Internal rotator": return "Internal rotator"
        default: return f
        }
    }
}

struct GroupRoute: Hashable { let group: String }

struct PillButtonStyle: ButtonStyle {
    var filled: Bool
    func makeBody(configuration: Configuration) -> some View {
        configuration.label
            .font(.system(size: 13.5, weight: .semibold))
            .padding(.horizontal, 14).padding(.vertical, 9)
            .background(filled ? Theme.ink : Color.white, in: Capsule())
            .foregroundStyle(filled ? Color.white : Theme.ink)
            .overlay(Capsule().stroke(Theme.ink.opacity(filled ? 0 : 0.12)))
            .opacity(configuration.isPressed ? 0.7 : 1)
    }
}

struct RankedExercise: Identifiable {
    let index: Int
    let exercise: Exercise
    let role: MuscleRole
    var id: String { exercise.id }

    static func list<S: Sequence>(_ items: S) -> [RankedExercise] where S.Element == (exercise: Exercise, role: MuscleRole) {
        var out: [RankedExercise] = []
        for (i, item) in items.enumerated() { out.append(RankedExercise(index: i, exercise: item.exercise, role: item.role)) }
        return out
    }
}

struct IsolateButton: View {
    @ObservedObject var sculpture: SculptureController
    let ids: Set<String>
    var body: some View {
        Button {
            sculpture.isolate(sculpture.isolated == nil ? ids : nil)
        } label: {
            Label(sculpture.isolated == nil ? "Isolate" : "Show all", systemImage: sculpture.isolated == nil ? "scope" : "circle.dashed")
        }
        .buttonStyle(PillButtonStyle(filled: true))
    }
}
