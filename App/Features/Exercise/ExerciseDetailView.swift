import SwiftUI
import SwiftData
import BodyXCore

/// An exercise in three parts: the muscles it works and how hard, how the body moves through it, and what the studies
/// say. The body performs it, the muscles in the colours of their roles, each as bright as it works hard at that moment.
struct ExerciseDetailView: View {
    @EnvironmentObject private var app: AppModel
    @Environment(\.embedsBody) private var embedsBody
    let exercise: Exercise

    enum Part: Hashable { case muscles, movement, studies }
    @State private var part: Part = .muscles
    @State private var comparing = false
    @State private var other: Exercise?

    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 20) {
                if embedsBody { BodyWindow(height: 320) }
                Text(exercise.name).font(Theme.display(24)).fixedSize(horizontal: false, vertical: true)
                    .accessibilityAddTraits(.isHeader)
                if let r = exercise.research {
                    Segments(options: [(Part.muscles, "Muscles"), (Part.movement, "Movement"), (Part.studies, "Studies")], selection: $part)
                    switch part {
                    case .muscles: muscles
                    case .movement: MovementPart(research: r, player: app.rep)
                    case .studies: StudiesPart(research: r)
                    }
                } else {
                    muscles
                }
            }
            .frame(maxWidth: .infinity, alignment: .leading)
            .padding(20)
        }
        .page()
        .navigationBarTitleDisplayMode(.inline)
        .onAppear {
            paint()
            app.focus(exercise: exercise)
        }
        .onChange(of: part) { _, _ in paint() }
        .sheet(isPresented: $comparing) {
            ExercisePicker(title: "Compare with") { picked in
                comparing = false
                other = picked
            }
            .environmentObject(app)
        }
        .navigationDestination(item: $other) { CompareView(a: exercise, b: $0) }
    }

    private func paint() {
        app.paint(exercise: exercise, live: part == .movement)
    }

    // MARK: - Muscles

    private struct Row: Identifiable {
        let id: Int
        let name: String
        let role: MuscleRole
        let level: ActivationLevel?
        /// the muscle's page
        let structure: String?
    }

    /// The studies' rows when there are any, else the exercise's muscles: main ones first, then the harder work.
    private var rows: [Row] {
        let found: [(name: String, role: MuscleRole, target: String, level: ActivationLevel?)]
        if let r = exercise.research {
            found = r.muscles.map { ($0.name.capitalizedFirst, $0.role, $0.target, $0.overall) }
        } else {
            found = exercise.muscles.map { (app.library?.targetsById[$0.target]?.name ?? $0.target, $0.role, $0.target, nil) }
        }
        return found
            .sorted { a, b in
                if a.role != b.role { return a.role < b.role }
                let x = a.level?.strength ?? 0, y = b.level?.strength ?? 0
                return x != y ? x > y : (a.level?.value ?? 0) > (b.level?.value ?? 0)
            }
            .enumerated().map { i, r in Row(id: i, name: r.name, role: r.role, level: r.level, structure: app.litIds(forTarget: r.target).first) }
    }

    private func note(_ r: Row) -> String {
        guard let level = r.level, let word = level.short else { return "not known yet" }
        guard let v = level.value, level.unit == ActivationLevel.percent else { return word }
        return "\(word), \(Int(v.rounded()))%"
    }

    private var muscles: some View {
        let rows = rows
        let percents = rows.compactMap(\.level).filter { $0.value != nil && $0.unit == ActivationLevel.percent }
        let sources = Set(percents.flatMap(\.studies))
        return VStack(alignment: .leading, spacing: 20) {
            Text(exercise.summary)
            VStack(alignment: .leading, spacing: 4) {
                Heading(title: "Muscles it works").padding(.bottom, 4)
                ForEach(rows) { r in
                    if let id = r.structure {
                        NavigationLink(value: MuscleRoute(id: id)) { EffortRow(name: r.name, note: note(r), level: r.level, role: r.role) }
                            .buttonStyle(.plain)
                    } else {
                        EffortRow(name: r.name, note: note(r), level: r.level, role: r.role)
                    }
                }
                HStack(spacing: 16) {
                    ForEach(MuscleRole.allCases.filter { role in rows.contains { $0.role == role } }, id: \.self) { RoleBadge(role: $0) }
                }
                .padding(.top, 10)
                if rows.contains(where: { $0.level?.strength != nil }) { EvidenceKey().padding(.top, 4) }
            }
            if !percents.isEmpty {
                VStack(alignment: .leading, spacing: 4) {
                    Text("The percentages say how much of the hardest effort the muscle can make was used. They come from \(sources.count == 1 ? "one study." : "\(sources.count) studies with different weights, so compare them loosely.")")
                        .font(Theme.text(14)).foregroundStyle(Theme.soft)
                    Cites(ids: sources.sorted())
                }
            }
            if !exercise.cues.isEmpty {
                VStack(alignment: .leading, spacing: 10) {
                    Heading(title: "How to do it well")
                    ForEach(exercise.cues, id: \.self) { Text($0) }
                }
            }
            HStack(spacing: 8) {
                Button("Compare with another") { comparing = true }.buttonStyle(PillButtonStyle())
                if AppModel.showsTraining { AddToWorkout(exercise: exercise) }
            }
        }
    }
}

struct AddToWorkout: View {
    @Environment(\.modelContext) private var context
    let exercise: Exercise
    @State private var added = false
    var body: some View {
        Button(added ? "Added" : "Add to workout") {
            WorkoutActions.add(exerciseId: exercise.id, context: context)
            added = true
            Haptics.success()
        }
        .buttonStyle(PillButtonStyle(glows: true))
    }
}

/// Where the rep is: it runs on the app's beat (BodyXCore Rep), or holds still where the finger left it.
@MainActor
final class RepPlayer: ObservableObject {
    @Published private(set) var playing = true
    @Published private(set) var held = 0.0
    private var offset = 0.0
    private var exercise: String?

    /// Another exercise starts running from this moment, in step with the body's light. With Reduce Motion it holds
    /// still, half way.
    func open(_ id: String, at t: Double) {
        guard id != exercise else { return }
        exercise = id
        if UIAccessibility.isReduceMotionEnabled { hold(at: 0.25) } else { start(at: t) }
    }
    func moment(_ date: Date = Date()) -> Double { playing ? Rep.wrap(Rep.now(date) + offset) : held }
    /// Run from this moment on.
    func start(at t: Double) { offset = t - Rep.now(); playing = true }
    func hold(at t: Double) { held = t; playing = false }
    func toggle() { playing ? hold(at: moment()) : start(at: held) }
}

/// Hold the exercise the body performs, or let it go on.
struct HoldButton: View {
    @ObservedObject var player: RepPlayer
    @ObservedObject var sculpture: SculptureController
    var body: some View {
        if sculpture.performing != nil {
            RoundButton(icon: player.playing ? "pause.fill" : "play.fill", label: player.playing ? "Pause" : "Play") { player.toggle() }
        }
    }
}

/// The studies behind a statement: "Campos et al. 2020, …"
struct Cites: View {
    @EnvironmentObject private var app: AppModel
    let ids: [String]
    var body: some View {
        let names = ids.compactMap { app.library?.studiesById[$0]?.shortCite }
        if !names.isEmpty { Text(names.joined(separator: ", ")).font(Theme.text(13)).foregroundStyle(Theme.soft) }
    }
}

extension String {
    /// "front shoulder" -> "Front shoulder"
    var capitalizedFirst: String { prefix(1).uppercased() + dropFirst() }
}
