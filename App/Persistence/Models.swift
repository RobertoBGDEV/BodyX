import Foundation
import SwiftData
import BodyXCore

@Model
final class WorkoutSession {
    var id: UUID
    var title: String
    var startedAt: Date
    var endedAt: Date?
    @Relationship(deleteRule: .cascade, inverse: \WorkoutExercise.session)
    var exercises: [WorkoutExercise] = []

    init(title: String = "Workout", startedAt: Date = Date()) {
        self.id = UUID()
        self.title = title
        self.startedAt = startedAt
    }

    var orderedExercises: [WorkoutExercise] { exercises.sorted { $0.order < $1.order } }
    var isActive: Bool { endedAt == nil }

    var completedSets: Int { exercises.reduce(0) { $0 + $1.sets.filter(\.completed).count } }

    func logged() -> LoggedSession {
        LoggedSession(date: startedAt, exercises: orderedExercises.map { e in
            LoggedExercise(exerciseId: e.exerciseId, sets: e.orderedSets.map {
                LoggedSet(weight: $0.weight, reps: $0.reps, rir: $0.rir, completed: $0.completed)
            })
        })
    }
}

@Model
final class WorkoutExercise {
    var exerciseId: String
    var order: Int
    var session: WorkoutSession?
    @Relationship(deleteRule: .cascade, inverse: \WorkoutSet.exercise)
    var sets: [WorkoutSet] = []

    init(exerciseId: String, order: Int) {
        self.exerciseId = exerciseId
        self.order = order
    }

    var orderedSets: [WorkoutSet] { sets.sorted { $0.order < $1.order } }
}

@Model
final class WorkoutSet {
    var weight: Double
    var reps: Int
    var rir: Int?
    var completed: Bool
    var order: Int
    var exercise: WorkoutExercise?

    init(weight: Double, reps: Int, rir: Int? = nil, completed: Bool = false, order: Int) {
        self.weight = weight
        self.reps = reps
        self.rir = rir
        self.completed = completed
        self.order = order
    }
}

/// Helpers shared by the library, the atlas sheet and the Train tab.
@MainActor
enum WorkoutActions {
    static func activeSession(in context: ModelContext) -> WorkoutSession? {
        var d = FetchDescriptor<WorkoutSession>(predicate: #Predicate<WorkoutSession> { $0.endedAt == nil },
                                                sortBy: [SortDescriptor(\.startedAt, order: .reverse)])
        d.fetchLimit = 1
        return try? context.fetch(d).first
    }

    @discardableResult
    static func startSession(in context: ModelContext, title: String = "Workout") -> WorkoutSession {
        let s = WorkoutSession(title: title)
        context.insert(s)
        try? context.save()
        return s
    }

    /// Adds an exercise (with three empty sets seeded from the last time) to the active session.
    static func add(exerciseId: String, context: ModelContext) {
        let session = activeSession(in: context) ?? startSession(in: context)
        let e = WorkoutExercise(exerciseId: exerciseId, order: (session.exercises.map(\.order).max() ?? -1) + 1)
        context.insert(e)
        e.session = session
        let last = lastSets(for: exerciseId, context: context)
        for i in 0..<3 {
            let prev = i < last.count ? last[i] : last.last
            let set = WorkoutSet(weight: prev?.weight ?? 20, reps: prev?.reps ?? 10, rir: 2, order: i)
            context.insert(set)
            set.exercise = e
        }
        try? context.save()
    }

    static func lastSets(for exerciseId: String, context: ModelContext) -> [WorkoutSet] {
        let d = FetchDescriptor<WorkoutExercise>(predicate: #Predicate<WorkoutExercise> { $0.exerciseId == exerciseId })
        let all = (try? context.fetch(d)) ?? []
        let finished = all.filter { $0.session?.endedAt != nil }
            .sorted { ($0.session?.startedAt ?? .distantPast) > ($1.session?.startedAt ?? .distantPast) }
        return finished.first?.orderedSets ?? []
    }
}
