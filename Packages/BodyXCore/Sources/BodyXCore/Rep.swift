import Foundation

// How a rep moves: the timing every moving graphic shares, how hard each muscle works at any moment of it, and the
// little figures of the joints. The same thing as web/rep.js, checked against the same numbers (RepTests.swift,
// web/rep.test.mjs): change both together.

/// How an exercise's phases (Content/content.json research.phases) run through a rep.
public enum RepKind: String, Codable, Hashable, Sendable {
    /// places along the way: the first at the start of the movement, the last at the end of it
    case positions
    /// the way out, then the way back: each has an equal share of the beat
    case directions
    /// nothing moves
    case hold
}

/// Everything moves on one beat: out (0 to 0.5) and back (0.5 to 1), slowing at both ends, together with the light
/// round the body. `t` is a moment of the beat.
public enum Rep {
    /// seconds
    public static let beat = 8.0

    public static func wrap(_ t: Double) -> Double { t - t.rounded(.down) }

    /// The moment of the beat it is now, the same everywhere in the app.
    public static func now(_ date: Date = Date()) -> Double { wrap(date.timeIntervalSinceReferenceDate / beat) }

    /// How far along the movement: 0 the start, 1 the end.
    public static func travel(_ kind: RepKind, _ t: Double) -> Double {
        kind == .hold ? 1 : 0.5 - 0.5 * cos(2 * .pi * wrap(t))
    }

    /// The moment of the beat (on the way out) at which the movement has come `p` of the way.
    public static func time(at p: Double) -> Double { acos(1 - 2 * min(max(p, 0), 1)) / (2 * .pi) }

    /// Where the rep is on the phase columns, 0 … n - 1 (whole numbers: the middle of a column).
    public static func along(_ kind: RepKind, phases n: Int, _ t: Double) -> Double {
        guard n >= 2, kind != .hold else { return 0 }
        if kind == .positions { return travel(kind, t) * Double(n - 1) }
        return min(Double(n - 1), max(0, wrap(t) * Double(n) - 0.5))
    }

    public static func phase(_ kind: RepKind, phases n: Int, _ t: Double) -> Int {
        guard n >= 2, kind != .hold else { return 0 }
        return kind == .positions ? Int(along(kind, phases: n, t).rounded()) : min(n - 1, Int(wrap(t) * Double(n)))
    }

    /// Where phase `i` sits along the scrubber, 0 … 1.
    public static func place(_ kind: RepKind, phases n: Int, of i: Int) -> Double {
        kind == .positions ? (n > 1 ? Double(i) / Double(n - 1) : 0) : (Double(i) + 0.5) / Double(max(n, 1))
    }

    /// How hard a muscle works at `t`, 0 … 1, or nil when no study or estimate says. Between two phases that are both
    /// known it moves from one to the other; a phase nobody has looked at takes the level of the whole lift.
    public static func effort(of muscle: ResearchMuscle, in research: ExerciseResearch, at t: Double) -> Double? {
        let all = muscle.overall?.strength
        let at = research.phases.map { muscle.level(in: $0.id)?.strength }
        guard at.contains(where: { $0 != nil }) else { return all }
        let x = along(research.rep ?? .positions, phases: at.count, t)
        let i = min(at.count - 1, Int(x)), j = min(at.count - 1, i + 1)
        guard let a = at[i] ?? all else { return at[j] ?? all }
        guard let b = at[j] ?? all else { return a }
        let f = x - Double(i)
        return a + (b - a) * f * f * (3 - 2 * f)
    }

    /// How brightly a muscle glows for its effort; an effort nobody knows gets a steady, middling light.
    public static func bright(_ effort: Double?) -> Double { effort.map { 0.16 + 0.98 * $0 } ?? 0.62 }
}

/// A joint's little figure, on a 100 by 100 field: a person seen from the side, facing right (`side`: from the front;
/// `turn`: from above). Angles are screen degrees: 0 to the right, growing clockwise (y goes down).
public enum JointDial: String, Codable, CaseIterable, Hashable, Sendable {
    case elbow, knee, hip, lean, shoulder, side, turn, ankle

    public struct Figure: Sendable {
        /// the joint
        public var at: SIMD2<Double>
        /// the parts that stay, each a line from (x, y) to (z, w)
        public var still: [SIMD4<Double>]
        /// the middle of the head, when it stays
        public var head: SIMD2<Double>?
        /// the head rides on the end of the part that swings
        public var headSwings: Bool
        /// where the swinging part points at 0 degrees, and which way it turns as the number grows (1 clockwise)
        public var rest: Double
        public var direction: Double
        public var length: Double
    }

    public var figure: Figure {
        func f(_ x: Double, _ y: Double, _ still: [SIMD4<Double>], head: SIMD2<Double>? = nil, headSwings: Bool = false,
               rest: Double, _ direction: Double, _ length: Double) -> Figure {
            Figure(at: SIMD2(x, y), still: still, head: head, headSwings: headSwings, rest: rest, direction: direction, length: length)
        }
        switch self {
        case .elbow: return f(46, 56, [SIMD4(46, 56, 46, 18)], rest: 90, -1, 34)
        case .knee: return f(56, 50, [SIMD4(56, 50, 56, 12)], rest: 90, 1, 38)
        case .hip: return f(42, 54, [SIMD4(42, 54, 42, 26)], head: SIMD2(42, 15), rest: 90, -1, 36)
        case .lean: return f(40, 56, [SIMD4(40, 56, 40, 92)], headSwings: true, rest: -90, 1, 32)
        case .shoulder: return f(48, 40, [SIMD4(48, 40, 48, 86)], head: SIMD2(48, 25), rest: 90, -1, 34)
        case .side: return f(46, 38, [SIMD4(46, 38, 34, 38), SIMD4(40, 38, 40, 84)], head: SIMD2(40, 23), rest: 90, -1, 34)
        case .turn: return f(58, 66, [SIMD4(58, 66, 20, 66)], head: SIMD2(39, 66), rest: -90, 1, 38)
        case .ankle: return f(34, 72, [SIMD4(34, 72, 34, 24)], rest: 0, -1, 34)
        }
    }

    public func screenAngle(_ degrees: Double) -> Double { figure.rest + figure.direction * degrees }

    /// The point `r` from the joint when the swinging part is at `degrees`.
    public func tip(_ degrees: Double, _ r: Double) -> SIMD2<Double> {
        let a = screenAngle(degrees) * .pi / 180
        return figure.at + SIMD2(cos(a), sin(a)) * r
    }
}

extension RangeOfMotion {
    /// The range can be drawn: its figure, and the joint's degrees at the start and at the end.
    public var drawing: (dial: JointDial, from: Double, to: Double)? {
        guard let dial, let swing, swing.count == 2 else { return nil }
        return (dial, swing[0], swing[1])
    }
    /// degrees of movement
    public var movement: Double? { drawing.map { abs($0.to - $0.from) } }
    /// The joint does not move but is held at this angle (a plank's elbows).
    public var heldAt: Double? {
        guard let d = drawing, abs(d.to - d.from) < 0.5 else { return nil }
        return abs(d.from)
    }
    /// The joint's angle when the movement has come `p` of the way.
    public func angle(at p: Double) -> Double? { drawing.map { $0.from + ($0.to - $0.from) * p } }
}
