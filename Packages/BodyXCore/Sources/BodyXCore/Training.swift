import Foundation

// Value-type view of the training log. The app persists sessions with SwiftData and maps them to
// these types for analytics, so the maths stays platform-neutral and unit-testable.

public struct LoggedSet: Codable, Hashable, Sendable {
    public var weight: Double
    public var reps: Int
    public var rir: Int?
    public var completed: Bool

    public init(weight: Double, reps: Int, rir: Int? = nil, completed: Bool = true) {
        self.weight = weight
        self.reps = reps
        self.rir = rir
        self.completed = completed
    }
}

public struct LoggedExercise: Codable, Hashable, Sendable {
    public var exerciseId: String
    public var sets: [LoggedSet]

    public init(exerciseId: String, sets: [LoggedSet]) {
        self.exerciseId = exerciseId
        self.sets = sets
    }
}

public struct LoggedSession: Codable, Hashable, Sendable {
    public var date: Date
    public var exercises: [LoggedExercise]

    public init(date: Date, exercises: [LoggedExercise]) {
        self.date = date
        self.exercises = exercises
    }
}

public struct BalanceInsight: Hashable, Sendable, Identifiable {
    public enum Kind: String, Sendable { case below, inRange, high }
    public var id: String { group }
    public var group: String
    public var sets: Double
    public var kind: Kind
    public var message: String
}

public enum TrainingAnalytics {
    /// Weekly productive-set guidance used for colouring (sets per muscle group per week).
    public static let targetRange: ClosedRange<Double> = 10...20

    /// Weighted sets per training target over the last `days` days.
    /// A completed set counts 1 for primary movers, 0.5 for secondary, 0.25 for stabilisers.
    public static func setsByTarget(sessions: [LoggedSession], library: ContentLibrary, now: Date = Date(), days: Int = 7) -> [String: Double] {
        let from = now.addingTimeInterval(-Double(days) * 86_400)
        var out: [String: Double] = [:]
        for s in sessions where s.date >= from && s.date <= now {
            for e in s.exercises {
                guard let ex = library.exercisesById[e.exerciseId] else { continue }
                let n = Double(e.sets.filter(\.completed).count)
                guard n > 0 else { continue }
                for m in ex.muscles { out[m.target, default: 0] += n * m.role.weight }
            }
        }
        return out
    }

    /// Weighted sets per body group. Within a group a set is counted once, at its strongest role.
    public static func setsByGroup(sessions: [LoggedSession], library: ContentLibrary, now: Date = Date(), days: Int = 7) -> [String: Double] {
        let from = now.addingTimeInterval(-Double(days) * 86_400)
        var out: [String: Double] = [:]
        for s in sessions where s.date >= from && s.date <= now {
            for e in s.exercises {
                guard let ex = library.exercisesById[e.exerciseId] else { continue }
                let n = Double(e.sets.filter(\.completed).count)
                guard n > 0 else { continue }
                var best: [String: Double] = [:]
                for m in ex.muscles {
                    guard let g = library.targetsById[m.target]?.group else { continue }
                    best[g] = max(best[g] ?? 0, m.role.weight)
                }
                for (g, w) in best { out[g, default: 0] += n * w }
            }
        }
        return out
    }

    /// 0…1 heat for colouring: 0 sets → 0, 20+ sets → 1.
    public static func heat(sets: Double) -> Double { min(max(sets / 20.0, 0), 1) }

    public static func insights(groupSets: [String: Double], groups: [BodyGroup] = BodyGroup.all.filter(\.trainable)) -> [BalanceInsight] {
        let major: Set<String> = ["chest", "shoulders", "biceps", "triceps", "abs", "traps", "lats", "upper_back", "glutes", "quads", "hamstrings", "calves"]
        var out: [BalanceInsight] = []
        for g in groups where major.contains(g.id) {
            let s = groupSets[g.id] ?? 0
            if s < targetRange.lowerBound {
                out.append(.init(group: g.id, sets: s, kind: .below, message: "\(g.name) got \(format(s)) sets. Aim for \(Int(targetRange.lowerBound))–\(Int(targetRange.upperBound)) a week."))
            } else if s > targetRange.upperBound + 2 {
                out.append(.init(group: g.id, sets: s, kind: .high, message: "\(g.name) is at \(format(s)) sets: above the useful range, hold here."))
            } else {
                out.append(.init(group: g.id, sets: s, kind: .inRange, message: "\(g.name) is in range at \(format(s)) sets."))
            }
        }
        return out.sorted { a, b in
            let rank: [BalanceInsight.Kind: Int] = [.below: 0, .high: 1, .inRange: 2]
            if rank[a.kind]! != rank[b.kind]! { return rank[a.kind]! < rank[b.kind]! }
            return a.sets < b.sets
        }
    }

    /// Estimated readiness per group (0 = just trained hard, 1 = fresh).
    /// A deliberately simple fatigue model: each weighted set adds fatigue that decays with a
    /// ~30 h time constant. It is an estimate, and the UI labels it as such.
    public static func recovery(sessions: [LoggedSession], library: ContentLibrary, now: Date = Date(), tauHours: Double = 30) -> [String: Double] {
        var fatigue: [String: Double] = [:]
        for s in sessions where s.date <= now && now.timeIntervalSince(s.date) < 7 * 86_400 {
            let hours = now.timeIntervalSince(s.date) / 3600
            let decay = exp(-hours / tauHours)
            for e in s.exercises {
                guard let ex = library.exercisesById[e.exerciseId] else { continue }
                let n = Double(e.sets.filter(\.completed).count)
                var best: [String: Double] = [:]
                for m in ex.muscles {
                    guard let g = library.targetsById[m.target]?.group else { continue }
                    best[g] = max(best[g] ?? 0, m.role.weight)
                }
                for (g, w) in best { fatigue[g, default: 0] += n * w * decay }
            }
        }
        var out: [String: Double] = [:]
        for g in BodyGroup.all where g.trainable {
            out[g.id] = 1 - min((fatigue[g.id] ?? 0) / 10.0, 1)
        }
        return out
    }

    /// Estimated one-rep max (Epley), used for progress lines.
    public static func estimatedOneRepMax(weight: Double, reps: Int) -> Double {
        guard reps > 0 else { return 0 }
        return reps == 1 ? weight : weight * (1 + Double(reps) / 30)
    }

    public static func volume(_ e: LoggedExercise) -> Double {
        e.sets.filter(\.completed).reduce(0) { $0 + $1.weight * Double($1.reps) }
    }

    static func format(_ v: Double) -> String {
        v == v.rounded() ? String(Int(v)) : String(format: "%.1f", v)
    }
}
