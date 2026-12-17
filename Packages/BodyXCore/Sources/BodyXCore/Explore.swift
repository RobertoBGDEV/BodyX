import Foundation

// The explore view (the web viewer's "Explore", web/clay.js): the camera comes close and walks round the clay body,
// and a fixed circle in the middle of the view lights the muscles inside it in their chart colours while the rest
// of the body stays grey stone. These are the parts the app and the web share: the camera (ExploreRig), what is
// in the circle (ExploreProbe, ExploreFocus) and the colours in it (ExploreColours).

/// Where the explore camera is: it turns round a vertical line through `pivot` (x, z), looking at height `y` from
/// `distance` away, from the direction `yaw` (0: in front, +z; π/2: the body's left, +x).
public struct ExploreState: Equatable, Sendable {
    public var yaw: Float
    public var y: Float
    public var distance: Float
    public var pivot: SIMD2<Float>

    public init(yaw: Float, y: Float, distance: Float, pivot: SIMD2<Float>) {
        self.yaw = yaw
        self.y = y
        self.distance = distance
        self.pivot = pivot
    }
}

/// The body's measurements the explore camera needs, from the clay pack's surface meshes: its height, the middle
/// of the trunk, the hips, and the middle of each leg every 2 cm (below the hips the camera turns round one leg,
/// not the gap between the legs).
public struct ExploreRig: Sendable {
    public static let legGroups: Set<String> = ["quads", "hamstrings", "adductors", "calves", "shins", "feet"]
    /// Tapping a muscle of these groups makes its limb the line the camera turns round.
    public static let limbGroups: Set<String> = ["biceps", "triceps", "forearms", "hands", "quads", "hamstrings", "adductors",
                                                 "calves", "shins", "feet"]

    public let y0: Float
    public let height: Float
    /// the middle of the trunk (x, z)
    public let axis: SIMD2<Float>
    /// the top of the inner-thigh muscles
    public let hipY: Float
    public let legStep: Float = 0.02
    /// each leg's middle (x, z) by height step from y0; side +1 = left (+x), -1 = right
    private let legLeft: [SIMD2<Float>?]
    private let legRight: [SIMD2<Float>?]
    /// every other point of the surface (for the middle of a tapped limb)
    private let points: [Vec3]

    public var yMin: Float { y0 + 0.05 * height }
    public var yMax: Float { y0 + 0.87 * height }
    public let distanceRange: ClosedRange<Float> = 0.55...2.2

    /// meshes: the pack's meshes; structure: each mesh's catalog entry. Surface meshes (layer 0) are measured.
    public init(meshes: [BXMMesh], structure: (String) -> Structure?) {
        var lo = Vec3(repeating: .greatestFiniteMagnitude), hi = Vec3(repeating: -.greatestFiniteMagnitude)
        var surface: [(BXMMesh, Structure)] = []
        for m in meshes {
            guard let s = structure(m.id), s.layer == 0 else { continue }
            surface.append((m, s))
            lo = pointwiseMin(lo, m.bounds.min)
            hi = pointwiseMax(hi, m.bounds.max)
        }
        if surface.isEmpty { lo = Vec3(-0.3, 0, -0.2); hi = Vec3(0.3, 1.75, 0.2) }
        y0 = lo.y
        height = max(hi.y - lo.y, 0.5)
        let h = height, base = lo.y
        var sz: Float = 0, k: Float = 0
        var pts: [Vec3] = []
        for (m, _) in surface {
            for (i, p) in m.positions.enumerated() where i % 2 == 0 {
                pts.append(p)
                if p.y > base + 0.6 * h && p.y < base + 0.75 * h && abs(p.x) < 0.12 { sz += p.z; k += 1 }
            }
        }
        points = pts
        let ax = SIMD2<Float>(0.5 * (lo.x + hi.x), k > 0 ? sz / k : 0)
        axis = ax
        let n = Int((h / legStep).rounded(.up)) + 1
        var acc: [Int: [SIMD3<Double>]] = [1: Array(repeating: .zero, count: n), -1: Array(repeating: .zero, count: n)]
        var adductorY: [Float] = []
        for (m, s) in surface where ExploreRig.legGroups.contains(s.group) {
            for (i, p) in m.positions.enumerated() where i % 2 == 0 {
                let side = p.x >= ax.x ? 1 : -1
                let b = Swift.min(Swift.max(Int(((p.y - base) / legStep).rounded()), 0), n - 1)
                acc[side]![b] += SIMD3<Double>(Double(p.x), Double(p.z), 1)
                if s.group == "adductors" { adductorY.append(p.y) }
            }
        }
        adductorY.sort()
        hipY = adductorY.isEmpty ? base + 0.47 * h : adductorY[Int(0.98 * Double(adductorY.count - 1))]
        func table(_ a: [SIMD3<Double>]) -> [SIMD2<Float>?] {
            var t: [SIMD2<Float>?] = a.map { $0.z >= 8 ? SIMD2(Float($0.x / $0.z), Float($0.y / $0.z)) : nil }
            // fill the gaps (the knee) from the nearest heights on each side
            let known = t.indices.filter { t[$0] != nil }
            guard !known.isEmpty else { return t }
            for b in t.indices where t[b] == nil {
                let lo = known.last { $0 < b }, hi = known.first { $0 > b }
                switch (lo, hi) {
                case let (l?, u?): t[b] = t[l]! + (t[u]! - t[l]!) * Float(b - l) / Float(u - l)
                case let (l?, nil): t[b] = t[l]
                case let (nil, u?): t[b] = t[u]
                default: break
                }
            }
            return t
        }
        legLeft = table(acc[1]!)
        legRight = table(acc[-1]!)
    }

    /// The middle of a leg at a height (side +1 left, -1 right).
    public func leg(_ side: Int, at y: Float) -> SIMD2<Float>? {
        let t = side > 0 ? legLeft : legRight
        guard !t.isEmpty else { return nil }
        let b = Swift.min(Swift.max(Int(((y - y0) / legStep).rounded()), 0), t.count - 1)
        return t[b]
    }

    /// Near enough that the circle (its radius a fraction of half the view's height) holds about 20 cm of the body.
    public func defaultDistance(circle: Float, fovDegrees: Float) -> Float {
        let tanH = tan(fovDegrees * .pi / 360)
        return clampf(0.1 / (max(circle, 0.05) * tanH) + 0.13, distanceRange.lowerBound, distanceRange.upperBound)
    }

    /// Where the camera starts: at the chest, from the side it is on.
    public func start(yaw: Float, circle: Float, fovDegrees: Float) -> ExploreState {
        ExploreState(yaw: yaw, y: y0 + 0.74 * height, distance: defaultDistance(circle: circle, fovDegrees: fovDegrees), pivot: axis)
    }

    public func clamped(_ s: ExploreState) -> ExploreState {
        var o = s
        o.y = clampf(s.y, yMin, yMax)
        o.distance = clampf(s.distance, distanceRange.lowerBound, distanceRange.upperBound)
        let off = s.pivot - axis, r = (off.x * off.x + off.y * off.y).squareRoot()
        if r > 0.45 { o.pivot = axis + off * (0.45 / r) }
        return o
    }

    /// The line the camera turns round: the chosen one, or below the hips (auto) the leg on `leg`'s side.
    public func pivot(for s: ExploreState, auto: Bool, leg: Int) -> SIMD2<Float> {
        guard auto, let l = self.leg(leg, at: s.y) else { return s.pivot }
        let w = 1 - exploreSmoothstep(hipY - 0.12, hipY - 0.02, s.y)
        return s.pivot + (l - s.pivot) * w
    }

    /// The leg to follow: the one on the camera's side, kept until the camera is well round on the other side.
    public static func legSide(yaw: Float, current: Int) -> Int {
        let s = sin(yaw)
        return abs(s) > 0.25 ? (s > 0 ? 1 : -1) : current
    }

    /// The camera for a state (its pivot already chosen): over the shoulders it rises and looks down a little.
    public func camera(_ s: ExploreState) -> (eye: Vec3, target: Vec3) {
        let up = exploreSmoothstep(y0 + 0.76 * height, y0 + 0.86 * height, s.y)
        let target = Vec3(s.pivot.x, s.y, s.pivot.y)
        let eye = Vec3(s.pivot.x + sin(s.yaw) * s.distance, s.y + s.distance * (0.05 + 0.35 * up), s.pivot.y + cos(s.yaw) * s.distance)
        return (eye, target)
    }

    /// One step of the glide toward `goal` (about a ninth of a second to close most of the gap).
    public static func step(_ cur: ExploreState, toward goal: ExploreState, dt: Float) -> ExploreState {
        let k = 1 - exp(-dt * 9)
        return ExploreState(yaw: cur.yaw + (goal.yaw - cur.yaw) * k, y: cur.y + (goal.y - cur.y) * k,
                            distance: cur.distance + (goal.distance - cur.distance) * k, pivot: cur.pivot + (goal.pivot - cur.pivot) * k)
    }

    /// A tapped point comes to the middle of the circle, seen square on: an arm or a leg becomes the line the
    /// camera turns round; on the trunk the line stays inside the body, behind the point. Returns the new goal and
    /// whether the camera should go on following the legs below the hips (auto).
    public func centre(on p: Vec3, normal n: Vec3, group: String?, from goal: ExploreState, currentYaw: Float) -> (ExploreState, auto: Bool) {
        var g = goal
        let nh = (n.x * n.x + n.z * n.z).squareRoot()
        var pivot = axis
        let limb = group.map { ExploreRig.limbGroups.contains($0) } ?? false
        if limb {
            let r: Float = ["quads", "hamstrings", "adductors"].contains(group!) ? 0.13 : 0.09
            let side: Float = p.x >= axis.x ? 1 : -1
            var sx: Float = 0, sz: Float = 0, k: Float = 0
            for q in points where abs(q.y - p.y) <= 0.012 && (q.x >= axis.x ? 1 : -1) == side {
                let dx = q.x - p.x, dz = q.z - p.z
                if dx * dx + dz * dz <= r * r { sx += q.x; sz += q.z; k += 1 }
            }
            pivot = k > 0 ? SIMD2(sx / k, sz / k) : SIMD2(p.x, p.z)
        } else if nh > 0.2 {
            let ux = n.x / nh, uz = n.z / nh
            let t = clampf((p.x - axis.x) * ux + (p.z - axis.y) * uz, 0.03, 0.22)
            pivot = SIMD2(p.x - ux * t, p.z - uz * t)
        }
        if nh > 0.35 {
            let a = atan2(n.x, n.z) - currentYaw
            g.yaw = currentYaw + atan2(sin(a), cos(a))
        }
        g.pivot = pivot
        g.y = p.y
        return (clamped(g), !limb)
    }
}

/// The rays the app casts to see what is in the circle: a grid over a square 1.5 circle radii each side of the
/// middle of the view, so a muscle's share of what shows near the circle is known too.
public enum ExploreProbe {
    public struct Ray: Sendable { public var direction: Vec3; public var inside: Bool }

    /// eye → target: the camera; fovDegrees: its vertical field of view; circle: the circle's radius as a fraction
    /// of half the view's height; steps: rays across the circle's diameter.
    public static func rays(eye: Vec3, target: Vec3, fovDegrees: Float, circle: Float, steps: Int = 14) -> [Ray] {
        let f = vnormalize(target - eye)
        let r = vnormalize(vcross(f, Vec3(0, 1, 0)))
        let u = vcross(r, f)
        let tanH = tan(fovDegrees * .pi / 360)
        let s = 2 * circle / Float(steps)
        let half = Int((1.5 * circle / s).rounded(.up))
        var out: [Ray] = []
        out.reserveCapacity((2 * half + 1) * (2 * half + 1))
        for j in -half...half {
            for i in -half...half {
                let a = Float(i) * s, b = Float(j) * s
                out.append(Ray(direction: vnormalize(f + r * (a * tanH) + u * (b * tanH)), inside: a * a + b * b <= circle * circle))
            }
        }
        return out
    }
}

/// The app's fast look at what is in the circle: points spread evenly over the surface muscles (one every
/// `spacing` metres) and over the bare skin, projected from the camera into the probe's grid, each cell keeping the
/// nearest point (a tiny depth buffer, like the web's ID pass). Points facing away are skipped, so the far side of
/// the body never counts; the bare skin (head, hands, feet) only hides what is behind it.
public struct ExploreSamples: Sendable {
    public let points: [Vec3]
    public let normals: [Vec3]
    /// index into `ids`, or -1 for the bare skin
    public let owner: [Int32]
    public let ids: [String]
    public let spacing: Float

    /// role: for each mesh id, true for a muscle that counts, false for bare skin that only hides, nil to leave out.
    public init(meshes: [BXMMesh], spacing: Float = 0.012, role: (String) -> Bool?) {
        var pts: [Vec3] = [], nrm: [Vec3] = [], own: [Int32] = [], ids: [String] = []
        let cell = spacing * spacing
        for m in meshes {
            guard let counts = role(m.id) else { continue }
            let o: Int32
            if counts { o = Int32(ids.count); ids.append(m.id) } else { o = -1 }
            var acc: Float = 0
            let idx = m.indices
            var t = 0
            while t + 2 < idx.count {
                let ia = Int(idx[t]), ib = Int(idx[t + 1]), ic = Int(idx[t + 2])
                t += 3
                let a = m.positions[ia], b = m.positions[ib], c = m.positions[ic]
                acc += 0.5 * vlength(vcross(b - a, c - a))
                guard acc >= cell else { continue }
                let n = ia < m.normals.count && ib < m.normals.count && ic < m.normals.count
                    ? vnormalize(m.normals[ia] + m.normals[ib] + m.normals[ic]) : vnormalize(vcross(b - a, c - a))
                let centre = (a + b + c) * (1 / 3)
                while acc >= cell { pts.append(centre); nrm.append(n); own.append(o); acc -= cell }
            }
        }
        points = pts
        normals = nrm
        owner = own
        self.ids = ids
        self.spacing = spacing
    }

    /// The probe's grid for a camera (the same cells as ExploreProbe.rays), each cell's nearest muscle (nil for
    /// nothing or bare skin).
    public func probe(eye: Vec3, target: Vec3, fovDegrees: Float, circle: Float, steps: Int = 14) -> (hits: [String?], rays: [ExploreProbe.Ray]) {
        let rays = ExploreProbe.rays(eye: eye, target: target, fovDegrees: fovDegrees, circle: circle, steps: steps)
        let f = vnormalize(target - eye)
        let r = vnormalize(vcross(f, Vec3(0, 1, 0)))
        let u = vcross(r, f)
        let tanH = tan(fovDegrees * .pi / 360)
        let s = 2 * circle / Float(steps)
        let half = Int((1.5 * circle / s).rounded(.up)), side = 2 * half + 1
        var depth = [Float](repeating: .greatestFiniteMagnitude, count: side * side)
        var who = [Int32](repeating: -2, count: side * side)
        for k in points.indices {
            let v = points[k] - eye
            let z = vdot(v, f)
            guard z > 0.05, vdot(normals[k], v) < 0 else { continue }
            let scale = 1 / (z * tanH * s)
            let ci = vdot(v, r) * scale, cj = vdot(v, u) * scale
            // the point covers a little more than its spacing on screen, and always the cells round the one it falls
            // in, so the near surface has no holes for the far side to show through
            let reach = Swift.max(1, Int((0.6 * spacing * scale).rounded(.up)))
            let i0 = Int(ci.rounded()), j0 = Int(cj.rounded())
            guard i0 + reach >= -half, i0 - reach <= half, j0 + reach >= -half, j0 - reach <= half else { continue }
            for j in Swift.max(-half, j0 - reach)...Swift.min(half, j0 + reach) {
                for i in Swift.max(-half, i0 - reach)...Swift.min(half, i0 + reach) {
                    let c = (j + half) * side + (i + half)
                    if z < depth[c] { depth[c] = z; who[c] = owner[k] }
                }
            }
        }
        let hits: [String?] = who.map { $0 >= 0 ? ids[Int($0)] : nil }
        return (hits, rays)
    }
}

/// What is in the circle, from the probe's hits (each ray's first surface muscle, nil for nothing or bare skin):
/// a muscle comes in when it covers 4.5% of the circle, or 1% when most of what shows of it near the circle is
/// inside it (a small muscle); it stays until it drops below about half of that, so muscles at the edge do not
/// flicker. At most `limit`, the biggest first.
public struct ExploreFocus: Sendable {
    public private(set) var ids: Set<String> = []
    /// each muscle's share of the circle, for the legend's order
    public private(set) var scores: [String: Float] = [:]
    public var limit = 8

    public init() {}

    /// Returns true when the muscles in the circle changed.
    @discardableResult
    public mutating func update(hits: [String?], rays: [ExploreProbe.Ray]) -> Bool {
        var inside: [String: Int] = [:], total: [String: Int] = [:]
        var nInside = 0
        for (h, ray) in zip(hits, rays) {
            if ray.inside { nInside += 1 }
            guard let id = h else { continue }
            total[id, default: 0] += 1
            if ray.inside { inside[id, default: 0] += 1 }
        }
        guard nInside > 0 else { return false }
        var cand: [(Float, String)] = []
        for (id, c) in inside {
            let s = Float(c) / Float(nInside), share = Float(c) / Float(total[id] ?? c)
            let ok = ids.contains(id) ? s >= 0.025 || (s >= 0.006 && share >= 0.45) : s >= 0.045 || (s >= 0.01 && share >= 0.6)
            if ok { cand.append((s, id)) }
        }
        cand.sort { $0.0 > $1.0 || ($0.0 == $1.0 && $0.1 < $1.1) }
        let next = Set(cand.prefix(limit).map(\.1))
        scores = Dictionary(cand.map { ($0.1, $0.0) }, uniquingKeysWith: { a, _ in a })
        guard next != ids else { return false }
        ids = next
        return true
    }

    public mutating func reset() { ids = []; scores = [:] }
}

/// Colours in the circle: one a muscle (its two sides alike, as on a chart), its map colour unless a muscle already
/// in the circle has one like it (the map only keeps touching muscles apart; here an arm can sit in front of the
/// trunk), else the chart colour furthest from those in use. A muscle keeps its colour while it stays in the circle.
public struct ExploreColours: Sendable {
    public static let palette: [UInt32] = [0xD8473D, 0xF0913A, 0x3B7DD8, 0x55AD4B, 0x8D5BC9, 0xE9C440, 0x22AEA8, 0xE0669F,
                                           0xA2C83A, 0x5CC1EC, 0xC06D3C, 0x7769EF]
    public private(set) var colours: [String: UInt32] = [:]

    public init() {}

    static func distance(_ a: UInt32, _ b: UInt32) -> Float {
        func c(_ v: UInt32, _ s: UInt32) -> Float { Float((v >> s) & 0xFF) }
        let dr = c(a, 16) - c(b, 16), dg = c(a, 8) - c(b, 8), db = c(a, 0) - c(b, 0)
        return (dr * dr + dg * dg + db * db).squareRoot()
    }

    /// items: the muscles in the circle (a key per muscle and its map colour), the biggest first.
    @discardableResult
    public mutating func assign(_ items: [(key: String, preferred: UInt32)]) -> [String: UInt32] {
        var next: [String: UInt32] = [:], used: [UInt32] = []
        for it in items { if let c = colours[it.key] { next[it.key] = c; used.append(c) } }
        for it in items where next[it.key] == nil {
            var c = it.preferred
            if used.contains(where: { ExploreColours.distance($0, c) < 95 }) {
                c = ExploreColours.palette.max { a, b in
                    (used.map { ExploreColours.distance($0, a) }.min() ?? 999) < (used.map { ExploreColours.distance($0, b) }.min() ?? 999)
                } ?? c
            }
            next[it.key] = c
            used.append(c)
        }
        colours = next
        return next
    }

    public mutating func reset() { colours = [:] }
}

private func exploreSmoothstep(_ a: Float, _ b: Float, _ x: Float) -> Float {
    let t = clampf((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)
}
