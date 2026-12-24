import SwiftUI
import SwiftData
import BodyXCore

/// Train tab: start or resume a session, see history.
struct TrainView: View {
    @EnvironmentObject private var app: AppModel
    @Environment(\.modelContext) private var context
    @Query(sort: \WorkoutSession.startedAt, order: .reverse) private var sessions: [WorkoutSession]
    @State private var path: [WorkoutRoute] = []

    var body: some View {
        NavigationStack(path: $path) {
            List {
                Section {
                    if let active = sessions.first(where: \.isActive) {
                        Button { path = [WorkoutRoute(id: active.id)] } label: {
                            HStack {
                                VStack(alignment: .leading, spacing: 4) {
                                    SmallLabel(text: "In progress")
                                    Text(active.title).font(Theme.display(18)).foregroundStyle(Theme.ink)
                                    Text("\(active.exercises.count) exercises · \(active.completedSets) sets logged")
                                        .font(Theme.text(13)).foregroundStyle(Theme.soft)
                                }
                                Spacer()
                                Image(systemName: "chevron.right").foregroundStyle(Theme.soft)
                            }
                        }
                    } else {
                        VStack(alignment: .leading, spacing: 10) {
                            Text("Ready when you are").font(Theme.display(18))
                            Text("Start a session, then add exercises from the library or the atlas. Every set you log paints the sculpture.")
                                .font(Theme.text(14)).foregroundStyle(Theme.soft)
                            HStack {
                                ForEach(["Push", "Pull", "Legs", "Full body"], id: \.self) { t in
                                    Button {
                                        let s = WorkoutActions.startSession(in: context, title: "\(t) Day")
                                        for id in WorkoutTemplates.exercises(for: t) {
                                            WorkoutActions.add(exerciseId: id, context: context)
                                        }
                                        path = [WorkoutRoute(id: s.id)]
                                    } label: { Chip(title: t) }
                                    .buttonStyle(.plain)
                                }
                            }
                            Button {
                                let s = WorkoutActions.startSession(in: context)
                                path = [WorkoutRoute(id: s.id)]
                            } label: {
                                Label("Start an empty session", systemImage: "plus").frame(maxWidth: .infinity)
                            }
                            .buttonStyle(PillButtonStyle(glows: true))
                        }
                        .padding(.vertical, 6)
                    }
                }
                Section("History") {
                    let done = sessions.filter { !$0.isActive }
                    if done.isEmpty {
                        Text("Finished sessions appear here.").foregroundStyle(Theme.soft)
                    }
                    ForEach(done) { s in
                        NavigationLink(value: WorkoutRoute(id: s.id)) {
                            VStack(alignment: .leading, spacing: 3) {
                                Text(s.title).font(Theme.text(16, .semibold))
                                Text("\(s.startedAt.formatted(date: .abbreviated, time: .shortened)) · \(s.completedSets) sets")
                                    .font(Theme.text(12.5)).foregroundStyle(Theme.soft)
                            }
                        }
                    }
                    .onDelete { idx in
                        for i in idx { context.delete(done[i]) }
                        try? context.save()
                    }
                }
            }
            .navigationTitle("Train")
            .navigationDestination(for: WorkoutRoute.self) { route in
                if let s = sessions.first(where: { $0.id == route.id }) {
                    SessionView(session: s)
                }
            }
        }
    }
}

struct WorkoutRoute: Hashable { let id: UUID }

enum WorkoutTemplates {
    static func exercises(for template: String) -> [String] {
        switch template {
        case "Push": return ["barbell-bench-press", "incline-dumbbell-press", "overhead-press", "cable-lateral-raise", "rope-pushdown", "overhead-cable-extension"]
        case "Pull": return ["pull-up", "chest-supported-row", "lat-pulldown", "face-pull", "incline-dumbbell-curl", "hammer-curl"]
        case "Legs": return ["back-squat", "romanian-deadlift", "bulgarian-split-squat", "seated-leg-curl", "leg-extension", "standing-calf-raise"]
        default: return ["back-squat", "barbell-bench-press", "barbell-row", "overhead-press", "romanian-deadlift", "cable-crunch"]
        }
    }
}

/// The live logger: sets table per exercise, rest timer, sculpture fill.
struct SessionView: View {
    @EnvironmentObject private var app: AppModel
    @Environment(\.modelContext) private var context
    @Environment(\.dismiss) private var dismiss
    @Bindable var session: WorkoutSession
    @StateObject private var timer = RestTimer()
    @State private var showPicker = false
    @AppStorage("restSeconds") private var restSeconds = 120

    var body: some View {
        List {
            Section {
                SculptureView(controller: app.sculpture)
                    .frame(height: 230)
                    .clipShape(RoundedRectangle(cornerRadius: 22, style: .continuous))
                    .listRowInsets(EdgeInsets())
                    .overlay(alignment: .bottomLeading) {
                        Text("Muscles worked so far").font(Theme.text(10.5)).padding(8).panelCapsule().padding(10)
                    }
            }
            if timer.isRunning {
                Section { restCard }
            }
            ForEach(session.orderedExercises) { e in
                Section {
                    ForEach(e.orderedSets) { set in
                        SetRow(set: set, index: set.order) {
                            set.completed.toggle()
                            try? context.save()
                            if set.completed {
                                Haptics.success()
                                let name = app.library?.exercisesById[e.exerciseId]?.name ?? "Next set"
                                let next = e.orderedSets.first(where: { !$0.completed })
                                timer.start(seconds: TimeInterval(restSeconds), exercise: name,
                                            nextSet: next.map { "Set \($0.order + 1) · \(format($0.weight)) kg × \($0.reps)" } ?? "Next exercise",
                                            session: session.title)
                            }
                            paintProgress()
                        }
                    }
                    .onDelete { idx in
                        let sets = e.orderedSets
                        for i in idx { context.delete(sets[i]) }
                        try? context.save()
                    }
                    Button {
                        let last = e.orderedSets.last
                        let s = WorkoutSet(weight: last?.weight ?? 20, reps: last?.reps ?? 10, rir: last?.rir, order: (last?.order ?? -1) + 1)
                        context.insert(s)
                        s.exercise = e
                        try? context.save()
                    } label: { Label("Add set", systemImage: "plus") }
                } header: {
                    HStack {
                        Text(app.library?.exercisesById[e.exerciseId]?.name ?? e.exerciseId)
                            .font(Theme.text(16, .semibold)).textCase(nil).foregroundStyle(Theme.ink)
                        Spacer()
                        if let ex = app.library?.exercisesById[e.exerciseId] {
                            NavigationLink(value: ex) { Image(systemName: "info.circle") }
                        }
                    }
                }
            }
            .onDelete { idx in
                let list = session.orderedExercises
                for i in idx { context.delete(list[i]) }
                try? context.save()
            }
            Section {
                Button { showPicker = true } label: { Label("Add exercise", systemImage: "plus.circle.fill") }
                if session.isActive {
                    Button {
                        session.endedAt = Date()
                        try? context.save()
                        timer.skip()
                        Haptics.success()
                        dismiss()
                    } label: {
                        Text("Finish session").frame(maxWidth: .infinity)
                    }
                    .buttonStyle(PillButtonStyle(glows: true))
                    .listRowBackground(Color.clear)
                }
            }
        }
        .navigationTitle(session.title)
        .navigationBarTitleDisplayMode(.inline)
        .atlasPages()
        .sheet(isPresented: $showPicker) {
            ExercisePicker(title: "Add exercise") { ex in
                WorkoutActions.add(exerciseId: ex.id, context: context)
                showPicker = false
            }
            .environmentObject(app)
        }
        .onAppear { paintProgress() }
        .onDisappear { app.paintSelection() }
    }

    private var restCard: some View {
        HStack(spacing: 14) {
            ZStack {
                Circle().stroke(Theme.track, lineWidth: 6)
                Circle().trim(from: 0, to: timer.progress).stroke(Theme.main, style: StrokeStyle(lineWidth: 6, lineCap: .round)).rotationEffect(.degrees(-90))
                Text(timeString(timer.remaining)).font(Theme.text(13, .medium))
            }
            .frame(width: 62, height: 62)
            VStack(alignment: .leading, spacing: 3) {
                Text("Resting").font(Theme.text(15, .semibold))
                Text("Your phone taps you at 0:10. Also on your Lock Screen.").font(Theme.text(12)).foregroundStyle(Theme.soft)
            }
            Spacer()
            VStack(spacing: 6) {
                Button("+15") { timer.add(15) }.buttonStyle(.bordered)
                Button("Skip") { timer.skip() }.buttonStyle(.bordered)
            }
            .font(Theme.text(12, .semibold))
        }
    }

    /// Fill the sculpture: groups get warmer with each completed set in this session.
    private func paintProgress() {
        guard let library = app.library else { return }
        let sets = TrainingAnalytics.setsByGroup(sessions: [session.logged()], library: library, now: Date(), days: 2)
        app.paintHeat(groupSets: sets.mapValues { $0 * 2.5 })
    }

    private func timeString(_ t: TimeInterval) -> String {
        let s = Int(t.rounded(.up))
        return String(format: "%d:%02d", s / 60, s % 60)
    }

    private func format(_ w: Double) -> String { w == w.rounded() ? String(Int(w)) : String(format: "%.1f", w) }
}

struct SetRow: View {
    @Bindable var set: WorkoutSet
    let index: Int
    let onToggle: () -> Void

    var body: some View {
        HStack(spacing: 12) {
            Text("\(index + 1)").font(Theme.text(13, .medium)).frame(width: 18)
            HStack(spacing: 4) {
                TextField("kg", value: $set.weight, format: .number)
                    .keyboardType(.decimalPad)
                    .multilineTextAlignment(.center)
                    .frame(width: 58)
                    .padding(.vertical, 6)
                    .background(Theme.raise, in: RoundedRectangle(cornerRadius: 9))
                    .accessibilityLabel("Weight in kilograms")
                Text("kg").font(Theme.text(12)).foregroundStyle(Theme.soft)
            }
            HStack(spacing: 4) {
                TextField("reps", value: $set.reps, format: .number)
                    .keyboardType(.numberPad)
                    .multilineTextAlignment(.center)
                    .frame(width: 44)
                    .padding(.vertical, 6)
                    .background(Theme.raise, in: RoundedRectangle(cornerRadius: 9))
                    .accessibilityLabel("Repetitions")
                Text("reps").font(Theme.text(12)).foregroundStyle(Theme.soft)
            }
            Spacer()
            Button(action: onToggle) {
                Image(systemName: set.completed ? "checkmark.circle.fill" : "circle")
                    .font(Theme.text(26))
                    .foregroundStyle(set.completed ? Theme.main : Theme.ink.opacity(0.3))
            }
            .buttonStyle(.plain)
            .accessibilityLabel(set.completed ? "Logged" : "Log set")
        }
    }
}
