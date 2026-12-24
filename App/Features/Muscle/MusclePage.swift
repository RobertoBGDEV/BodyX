import SwiftUI
import BodyXCore

/// A muscle: its everyday name and what it does, how many exercises it is the main, a helping or a steadying muscle
/// in, and those exercises with how hard they make it work.
struct MusclePage: View {
    @EnvironmentObject private var app: AppModel
    @Environment(\.embedsBody) private var embedsBody
    let structureId: String
    @State private var only: MuscleRole?
    @State private var showAll = false
    @State private var showAR = false

    private var structure: Structure? { app.structure(structureId) }

    var body: some View {
        ScrollView {
            if let s = structure {
                VStack(alignment: .leading, spacing: 22) {
                    if embedsBody { BodyWindow() }
                    header(s)
                    let hits = app.hits(for: s)
                    if !hits.isEmpty {
                        tiles(hits)
                        exercises(hits)
                    } else {
                        Text("No exercise in the atlas trains this one on its own.").font(Theme.text(15)).foregroundStyle(Theme.soft)
                    }
                    if let fibres = app.library?.muscle(forBase: s.base)?.fibres {
                        VStack(alignment: .leading, spacing: 8) {
                            Heading(title: "How its fibres run")
                            Text(fibres).foregroundStyle(Theme.soft)
                        }
                    }
                    more(s)
                }
                .frame(maxWidth: .infinity, alignment: .leading)
                .padding(20)
            }
        }
        .page()
        .navigationBarTitleDisplayMode(.inline)
        .onAppear {
            guard let s = structure else { return }
            app.paint(muscle: s)
            if embedsBody { app.sculpture.focus(on: s.id) }
        }
        .fullScreenCover(isPresented: $showAR) { ARSculptureView().environmentObject(app) }
    }

    private func header(_ s: Structure) -> some View {
        VStack(alignment: .leading, spacing: 6) {
            Text(app.name(of: s)).font(Theme.display(24)).fixedSize(horizontal: false, vertical: true)
                .accessibilityAddTraits(.isHeader)
            if app.name(of: s) != s.name { Text(s.name).font(Theme.text(14)).foregroundStyle(Theme.soft) }
            if let does = app.library?.muscle(forBase: s.base)?.does ?? s.function {
                Text(does).padding(.top, 6).fixedSize(horizontal: false, vertical: true)
            }
        }
    }

    /// How many exercises it plays each part in; a tap shows only those.
    private func tiles(_ hits: [ExerciseHit]) -> some View {
        HStack(spacing: 8) {
            ForEach(MuscleRole.allCases, id: \.self) { role in
                let n = hits.filter { $0.role == role }.count
                Button {
                    Haptics.tick()
                    withAnimation(.easeOut(duration: 0.2)) { only = only == role ? nil : role; showAll = false }
                } label: {
                    VStack(alignment: .leading, spacing: 3) {
                        Text("\(n)").font(Theme.display(22))
                        RoleBadge(role: role)
                    }
                    .frame(maxWidth: .infinity, alignment: .leading)
                    .padding(.leading, 16).padding(.vertical, 12)
                    .background(Theme.raise, in: RoundedRectangle(cornerRadius: 22, style: .continuous))
                    .lit(only == role, in: RoundedRectangle(cornerRadius: 22, style: .continuous))
                }
                .buttonStyle(.plain)
                .disabled(n == 0)
                .opacity(n == 0 ? 0.45 : 1)
                .accessibilityLabel("\(role.label) in \(n) exercises")
                .accessibilityAddTraits(only == role ? .isSelected : [])
            }
        }
    }

    private func exercises(_ hits: [ExerciseHit]) -> some View {
        let list = hits.filter { only == nil || $0.role == only }
        let shown = showAll ? list : Array(list.prefix(6))
        return VStack(alignment: .leading, spacing: 4) {
            Heading(title: "Exercises that train it").padding(.bottom, 4)
            ForEach(shown) { h in
                ExerciseLink(exercise: h.exercise) {
                    EffortRow(name: h.exercise.name, note: h.level?.short ?? h.role.label.lowercased(), level: h.level, role: h.role)
                }
            }
            if list.count > shown.count {
                Button("Show all \(list.count)") { withAnimation(.easeOut(duration: 0.2)) { showAll = true } }
                    .buttonStyle(PillButtonStyle())
                    .padding(.vertical, 6)
            }
            if shown.contains(where: { $0.level != nil }) { EvidenceKey().padding(.top, 8) }
        }
    }

    private func more(_ s: Structure) -> some View {
        VStack(alignment: .leading, spacing: 14) {
            if app.variant.isClay && !app.muscleIds(of: s).contains(where: { app.structure($0)?.layer == 0 }) {
                Text("It lies deep inside, so the body turns to glass to show it.").font(Theme.text(15)).foregroundStyle(Theme.soft)
            }
            HStack(spacing: 8) {
                NavigationLink(value: GroupRoute(group: s.group)) { Text(BodyGroup.named(s.group).name) }
                    .buttonStyle(PillButtonStyle())
                    .accessibilityLabel("All of the group: \(BodyGroup.named(s.group).name)")
                Button("See it in your room") { showAR = true }.buttonStyle(PillButtonStyle())
            }
            // the encyclopedia text uses anatomy terms, so it stays folded away for whoever wants the detail
            if let text = app.catalog?.definition(for: s) {
                DisclosureGroup {
                    VStack(alignment: .leading, spacing: 8) {
                        Text(text).font(Theme.text(15)).lineSpacing(3)
                        Text("Text adapted from Wikipedia via Z-Anatomy, CC BY-SA").font(Theme.text(12)).foregroundStyle(Theme.soft)
                    }
                    .padding(.top, 8)
                } label: {
                    Text("Anatomy detail").font(Theme.text(15, .medium)).foregroundStyle(Theme.ink)
                }
                .tint(Theme.soft)
                .card()
            }
        }
    }
}

// MARK: - Shared by the pages

struct GroupRoute: Hashable { let group: String }
struct MuscleRoute: Hashable { let id: String }

private struct EmbedsBodyKey: EnvironmentKey { static let defaultValue = false }
extension EnvironmentValues {
    /// Pages show the body at their top: everywhere but in the atlas, where it stands behind the sheet.
    var embedsBody: Bool {
        get { self[EmbedsBodyKey.self] }
        set { self[EmbedsBodyKey.self] = newValue }
    }
}

extension View {
    /// Where the links between muscles, groups and exercises lead.
    func atlasPages() -> some View {
        navigationDestination(for: Exercise.self) { ExerciseDetailView(exercise: $0) }
            .navigationDestination(for: MuscleRoute.self) { MusclePage(structureId: $0.id) }
            .navigationDestination(for: GroupRoute.self) { GroupPage(group: $0.group) }
    }
}

/// The body at the top of a page.
struct BodyWindow: View {
    @EnvironmentObject private var app: AppModel
    var height: CGFloat = 360
    var body: some View {
        SculptureView(controller: app.sculpture)
            .frame(height: height)
            .clipShape(RoundedRectangle(cornerRadius: 30, style: .continuous))
            .overlay(alignment: .topTrailing) {
                VStack(spacing: 8) {
                    RoundButton(icon: "arrow.triangle.2.circlepath", label: "Turn the body round") { app.sculpture.turnRound() }
                    HoldButton(player: app.rep, sculpture: app.sculpture)
                }
                .padding(10)
            }
    }
}

/// A link to an exercise. In explore, where the camera walks round the body, it goes back to the whole body first.
struct ExerciseLink<Row: View>: View {
    @EnvironmentObject private var app: AppModel
    let exercise: Exercise
    @ViewBuilder let row: () -> Row
    var body: some View {
        if app.exploring {
            Button { app.exploring = false; app.showExercise(exercise) } label: { row() }.buttonStyle(.plain)
        } else {
            NavigationLink(value: exercise) { row() }.buttonStyle(.plain)
        }
    }
}

/// A name, how hard in words, and the bar.
struct EffortRow: View {
    let name: String
    let note: String
    let level: ActivationLevel?
    let role: MuscleRole
    var body: some View {
        VStack(alignment: .leading, spacing: 7) {
            HStack(alignment: .firstTextBaseline, spacing: 10) {
                Text(name).font(Theme.text(16)).foregroundStyle(Theme.ink).multilineTextAlignment(.leading)
                Spacer(minLength: 4)
                Text(note).font(Theme.text(14)).foregroundStyle(Theme.soft)
            }
            if let level, let s = level.strength { EffortBar(strength: s, measured: level.isMeasured, color: Theme.color(role)) }
        }
        .padding(.vertical, 9)
        .contentShape(Rectangle())
        .accessibilityElement(children: .combine)
    }
}
