import Foundation

// Training content: targets (trainable muscles mapped onto catalog structures), exercises,
// exercise labs (phase-by-phase activation) and the studies behind them.

public enum MuscleRole: String, Codable, Sendable, CaseIterable, Comparable {
    case primary, secondary, stabilizer

    public var weight: Double {
        switch self {
        case .primary: return 1.0
        case .secondary: return 0.5
        case .stabilizer: return 0.25
        }
    }

    public var label: String {
        switch self {
        case .primary: return "Primary"
        case .secondary: return "Secondary"
        case .stabilizer: return "Stabiliser"
        }
    }

    public static func < (a: MuscleRole, b: MuscleRole) -> Bool { a.weight > b.weight }
}

public struct TrainingTarget: Codable, Identifiable, Hashable, Sendable {
    public var id: String
    public var name: String
    public var anatomical: String
    public var group: String
    /// Catalog base names (structure.base) that make up this target, both sides.
    public var bases: [String]
    public var note: String?
}

public struct ExerciseMuscle: Codable, Hashable, Sendable {
    public var target: String
    public var role: MuscleRole
}

public struct Exercise: Codable, Identifiable, Hashable, Sendable {
    public var id: String
    public var name: String
    public var aliases: [String]
    public var equipment: [String]
    public var pattern: String
    public var mechanic: String
    public var level: String
    public var muscles: [ExerciseMuscle]
    public var cues: [String]
    public var summary: String
    public var lab: String?
    /// What the studies say about this exercise (tools/content/research): range of motion, phases, per-muscle activation.
    public var research: ExerciseResearch? = nil
    /// Studies behind the muscle roles and cues (ids in ContentBundle.studies); a lab carries its own.
    public var studies: [String]? = nil

    public func role(for target: String) -> MuscleRole? { muscles.first { $0.target == target }?.role }
    public var primaryTargets: [String] { muscles.filter { $0.role == .primary }.map(\.target) }
    public var equipmentLabel: String { equipment.map { $0.replacingOccurrences(of: "_", with: " ").capitalized }.joined(separator: " · ") }
}

public struct PhaseNote: Codable, Hashable, Sendable {
    public var target: String
    public var text: String
}

public struct LabPhase: Codable, Identifiable, Hashable, Sendable {
    public var id: String
    public var name: String
    public var start: Double
    public var end: Double
    public var focus: Double
    public var caption: String
    public var notes: [PhaseNote]
}

public struct ActivationSeries: Codable, Hashable, Sendable {
    public var target: String
    public var values: [Double]
}

public struct Activation: Codable, Hashable, Sendable {
    public var x: [Double]
    public var series: [ActivationSeries]
    public var method: String
    public var confidence: String

    /// Catmull-Rom interpolation of a series at x (clamped to the sampled range).
    public func value(target: String, at xq: Double) -> Double? {
        guard let s = series.first(where: { $0.target == target }) else { return nil }
        return Activation.interpolate(x: x, y: s.values, at: xq)
    }

    public static func interpolate(x: [Double], y: [Double], at xq: Double) -> Double {
        guard x.count == y.count, let first = x.first, let last = x.last, x.count > 1 else { return y.first ?? 0 }
        let q = min(max(xq, first), last)
        var i = 0
        while i < x.count - 2 && q > x[i + 1] { i += 1 }
        let t = (q - x[i]) / max(x[i + 1] - x[i], 1e-9)
        let p0 = y[max(i - 1, 0)], p1 = y[i], p2 = y[i + 1], p3 = y[min(i + 2, y.count - 1)]
        let t2 = t * t, t3 = t2 * t
        let v = 0.5 * ((2 * p1) + (-p0 + p2) * t + (2 * p0 - 5 * p1 + 4 * p2 - p3) * t2 + (-p0 + 3 * p1 - 3 * p2 + p3) * t3)
        return min(max(v, 0), 100)
    }
}

public struct ShareRange: Codable, Hashable, Sendable {
    public var target: String
    public var low: Double
    public var high: Double
}

public struct Evidence: Codable, Hashable, Sendable {
    public var grade: String
    public var studies: [String]
    public var summary: String
}

public struct ExerciseLab: Codable, Identifiable, Hashable, Sendable {
    public var id: String
    public var axisLabel: String
    public var unit: String
    public var phases: [LabPhase]
    public var activation: Activation
    public var share: [ShareRange]
    public var shareConfidence: String
    public var evidence: Evidence

    public func phase(at x: Double) -> LabPhase? {
        phases.first { x >= $0.start && x <= $0.end } ?? phases.last
    }

    public var range: ClosedRange<Double> {
        (activation.x.first ?? 0)...(activation.x.last ?? 1)
    }
}

public struct Study: Codable, Identifiable, Hashable, Sendable {
    public var id: String
    public var authors: String
    public var year: Int
    public var title: String
    public var journal: String
    public var design: String
    public var finding: String
    public var pmid: String? = nil
    public var doi: String? = nil

    /// The paper's PubMed page when its PMID is known, else a PubMed search for the title.
    public var link: URL? {
        if let pmid, !pmid.isEmpty, pmid.allSatisfy(\.isNumber) { return URL(string: "https://pubmed.ncbi.nlm.nih.gov/\(pmid)/") }
        var c = URLComponents(string: "https://pubmed.ncbi.nlm.nih.gov/")
        c?.queryItems = [URLQueryItem(name: "term", value: title)]
        return c?.url
    }

    public var citation: String { "\(authors) (\(year)). \(title). \(journal)." }

    /// "Campos et al. 2020": the first author's surname (initials dropped) and the year.
    public var shortCite: String {
        let first = authors.split(separator: ",").first.map { $0.trimmingCharacters(in: .whitespaces) } ?? authors
        let words = first.split(separator: " ")
        let initials = words.count > 1 && words.last!.allSatisfy { $0.isUppercase || $0 == "-" || $0 == "." }
        let surname = initials ? words.dropLast().joined(separator: " ") : first
        return "\(surname)\(authors.contains(",") ? " et al." : "") \(year)"
    }
}

// ---- research: what the studies measured for one exercise ----------------------------------------------------

/// How hard a muscle works, in one phase of the rep or over the whole rep. `evidence` is "measured" (a study's number
/// or ranking), "expert" (biomechanics, no study) or "none"; `value` and `unit` are the study's own (often %MVIC).
public struct ActivationLevel: Codable, Hashable, Sendable {
    public var phase: String? = nil
    public var level: String?
    public var value: Double?
    public var unit: String?
    public var evidence: String
    public var studies: [String]
    public var note: String?

    public var isMeasured: Bool { evidence == "measured" }
    /// 0…1 for drawing: minimal, low, moderate, high.
    public var strength: Double? {
        switch level {
        case "minimal": return 0.12
        case "low": return 0.35
        case "moderate": return 0.62
        case "high": return 0.92
        default: return nil
        }
    }
    /// "33 %MVIC" (whole numbers above 10).
    public var valueLabel: String? {
        guard let value else { return nil }
        let v = value >= 10 ? String(Int(value.rounded())) : String(format: "%.1f", value)
        return unit.map { "\(v) \($0)" } ?? v
    }
}

public struct ResearchMuscle: Codable, Hashable, Sendable {
    public var name: String
    public var target: String
    public var role: MuscleRole
    public var action: String?
    public var how: String?
    public var phases: [ActivationLevel]
    public var overall: ActivationLevel?

    public func level(in phase: String) -> ActivationLevel? { phases.first { $0.phase == phase } }
}

public struct RangeOfMotion: Codable, Hashable, Sendable {
    public var joint: String
    public var motion: String
    public var fromDeg: Double?
    public var toDeg: Double?
    public var evidence: String
    public var studies: [String]
    public var note: String?

    /// "30° → 170°", or nil when the studies give no angles.
    public var degrees: String? {
        guard let a = fromDeg, let b = toDeg else { return nil }
        return "\(Int(a.rounded()))° → \(Int(b.rounded()))°"
    }
}

public struct ResearchPhase: Codable, Identifiable, Hashable, Sendable {
    public var id: String
    public var name: String
    public var range: String?
    public var description: String?
}

public struct StickingPoint: Codable, Hashable, Sendable {
    public var location: String
    public var why: String
    public var studies: [String]
    enum CodingKeys: String, CodingKey { case location = "where", why, studies }
}

public struct Takeaway: Codable, Hashable, Sendable {
    public var text: String
    public var studies: [String]
}

public struct ResearchVariation: Codable, Hashable, Sendable {
    public var change: String
    public var effect: String
    public var studies: [String]
}

public struct ResearchCurve: Codable, Hashable, Sendable {
    public struct Point: Codable, Hashable, Sendable { public var label: String; public var value: Double }
    public var muscle: String
    public var unit: String?
    public var studies: [String]
    public var note: String?
    public var points: [Point]
}

public struct ExerciseResearch: Codable, Hashable, Sendable {
    /// high, moderate or low: how well the studies cover this exercise
    public var confidence: String
    public var notes: String?
    public var rom: [RangeOfMotion]
    public var phases: [ResearchPhase]
    public var muscles: [ResearchMuscle]
    public var stickingPoint: StickingPoint?
    public var takeaways: [Takeaway]
    public var variations: [ResearchVariation]
    public var curves: [ResearchCurve]
    public var gaps: String?
    public var studies: [String]

    /// Whole-rep values a study measured, in the unit most of them share (usually %MVIC), strongest first:
    /// the bar chart. Values from different studies used different set-ups, so the chart names each source.
    public var measured: (unit: String, muscles: [(muscle: ResearchMuscle, level: ActivationLevel)])? {
        let rows = muscles.compactMap { m -> (ResearchMuscle, ActivationLevel)? in
            guard let o = m.overall, o.isMeasured, o.value != nil, let u = o.unit, !u.isEmpty else { return nil }
            return (m, o)
        }
        var count: [String: Int] = [:]
        for (_, o) in rows { count[o.unit!, default: 0] += 1 }
        let unit = count.keys.max { a, b in            // most rows; on a tie %MVIC, then by name
            let ka = (count[a]!, a == "%MVIC" ? 1 : 0), kb = (count[b]!, b == "%MVIC" ? 1 : 0)
            return ka != kb ? ka < kb : a > b
        }
        guard let unit else { return nil }
        let pick = rows.filter { $0.1.unit == unit }.sorted { ($0.1.value ?? 0) > ($1.1.value ?? 0) }
        return pick.count >= 2 ? (unit: unit, muscles: pick.map { (muscle: $0.0, level: $0.1) }) : nil
    }

    /// Muscles with at least one phase level, in rank order: the phase grid.
    public var phaseMuscles: [ResearchMuscle] { muscles.filter { m in m.phases.contains { $0.strength != nil } } }
}

public struct ContentBundle: Codable, Sendable {
    public var version: Int
    public var targets: [TrainingTarget]
    public var exercises: [Exercise]
    public var labs: [ExerciseLab]
    public var studies: [Study]
}

/// Read-only access to all training content with the lookups the screens need.
public final class ContentLibrary: @unchecked Sendable {
    public let bundle: ContentBundle
    public let targetsById: [String: TrainingTarget]
    public let exercisesById: [String: Exercise]
    public let labsById: [String: ExerciseLab]
    public let studiesById: [String: Study]
    private let targetsByBase: [String: [TrainingTarget]]
    /// base (parentheses dropped) -> the last target listing it, as the web app builds it
    private let cutawayTargetByBase: [String: String]

    public init(bundle: ContentBundle) {
        self.bundle = bundle
        targetsById = Dictionary(bundle.targets.map { ($0.id, $0) }, uniquingKeysWith: { a, _ in a })
        exercisesById = Dictionary(bundle.exercises.map { ($0.id, $0) }, uniquingKeysWith: { a, _ in a })
        labsById = Dictionary(bundle.labs.map { ($0.id, $0) }, uniquingKeysWith: { a, _ in a })
        studiesById = Dictionary(bundle.studies.map { ($0.id, $0) }, uniquingKeysWith: { a, _ in a })
        var byBase: [String: [TrainingTarget]] = [:]
        for t in bundle.targets { for b in t.bases { byBase[b, default: []].append(t) } }
        targetsByBase = byBase
        var cut: [String: String] = [:]
        for t in bundle.targets {
            for b in t.bases { cut[b.replacingOccurrences(of: "(", with: "").replacingOccurrences(of: ")", with: "")] = t.id }
        }
        cutawayTargetByBase = cut
    }

    public static func load(_ data: Data) throws -> ContentLibrary {
        ContentLibrary(bundle: try JSONDecoder().decode(ContentBundle.self, from: data))
    }

    public var targets: [TrainingTarget] { bundle.targets }
    public var exercises: [Exercise] { bundle.exercises }

    public func targets(inGroup group: String) -> [TrainingTarget] { bundle.targets.filter { $0.group == group } }

    public func targets(forBase base: String) -> [TrainingTarget] { targetsByBase[base] ?? [] }

    public func lab(for exercise: Exercise) -> ExerciseLab? { exercise.lab.flatMap { labsById[$0] } }

    /// The exercise's own studies, then its lab's, without repeats.
    public func studies(for exercise: Exercise) -> [Study] {
        var ids = exercise.studies ?? []
        for id in lab(for: exercise)?.evidence.studies ?? [] where !ids.contains(id) { ids.append(id) }
        return ids.compactMap { studiesById[$0] }
    }

    /// Exercises that train any of the targets, ranked by role then by mechanic (compound first).
    public func exercises(forTargets ids: Set<String>) -> [(exercise: Exercise, role: MuscleRole)] {
        var out: [(Exercise, MuscleRole)] = []
        for e in bundle.exercises {
            let roles = e.muscles.filter { ids.contains($0.target) }.map(\.role)
            if let best = roles.min() { out.append((e, best)) }
        }
        return out.sorted { a, b in
            if a.1 != b.1 { return a.1 < b.1 }
            if (a.0.lab != nil) != (b.0.lab != nil) { return a.0.lab != nil }
            return a.0.name < b.0.name
        }.map { (exercise: $0.0, role: $0.1) }
    }

    public func exercises(forGroup group: String) -> [(exercise: Exercise, role: MuscleRole)] {
        exercises(forTargets: Set(targets(inGroup: group).map(\.id)))
    }

    /// Training target whose skin patch opens over a structure that no skin patch lists (a deep muscle):
    /// its own target, else the target listing its base, else its group's default target. Same rule as
    /// the web app (web/viewer.js targetOf) and the pack builder (tools/anatomy-pipeline/regions.py).
    public func cutawayTarget(for s: Structure) -> String? {
        if let t = s.target { return t }
        guard s.tissue == .muscle || s.tissue == .connective else { return nil }
        if let t = cutawayTargetByBase[s.base] { return t }
        if s.group == "forearms" && s.tissue == .muscle {
            let b = s.base.lowercased()
            let ext = b.contains("extensor") || b.contains("supinator") || b.contains("abductor pollicis longus")
            return ext ? "forearm_extensors" : "forearm_flexors"
        }
        return Self.groupFallback[s.group]
    }

    /// Default training target per body group (regions.py GROUP_FALLBACK).
    public static let groupFallback: [String: String] = [
        "chest": "pec_mid", "shoulders": "delt_side", "traps": "traps_upper", "lats": "lats",
        "upper_back": "rhomboids", "rotator_cuff": "rotator_cuff", "serratus": "serratus", "biceps": "biceps",
        "triceps": "triceps_short", "abs": "rectus_abdominis", "obliques": "obliques", "lower_back": "erectors",
        "glutes": "glute_med", "quads": "vasti", "hamstrings": "hamstrings", "adductors": "adductors",
        "calves": "deep_calf", "shins": "tibialis_anterior", "neck": "neck_flexors", "deep_hip": "deep_rotators",
        "hip_flexors": "hip_flexors", "deep_core": "transversus", "feet": "foot_intrinsics", "pelvic_floor": "pelvic_floor",
        "breathing": "diaphragm", "hands": "hand_intrinsics",
    ]

    /// Exercises for a single catalog structure (e.g. a tapped muscle).
    public func exercises(forBase base: String, group: String) -> [(exercise: Exercise, role: MuscleRole)] {
        let ids = Set(targets(forBase: base).map(\.id))
        let direct = exercises(forTargets: ids)
        return direct.isEmpty ? exercises(forGroup: group) : direct
    }

    /// Per-target weight (0…1) for painting an exercise onto the sculpture.
    public func emphasis(for exercise: Exercise) -> [String: Double] {
        var out: [String: Double] = [:]
        for m in exercise.muscles { out[m.target] = max(out[m.target] ?? 0, m.role.weight) }
        return out
    }

    /// Simple comparison between two exercises: per-target role weights side by side.
    public func compare(_ a: Exercise, _ b: Exercise) -> [(target: TrainingTarget, a: Double, b: Double)] {
        let ea = emphasis(for: a), eb = emphasis(for: b)
        let ids = Set(ea.keys).union(eb.keys)
        return ids.compactMap { id in targetsById[id].map { (target: $0, a: ea[id] ?? 0, b: eb[id] ?? 0) } }
            .sorted { max($0.a, $0.b) > max($1.a, $1.b) || (max($0.a, $0.b) == max($1.a, $1.b) && $0.target.name < $1.target.name) }
    }
}
