import Foundation

/// CPU ray picking against the decoded sculpture. Exact (triangle level) and independent of
/// RealityKit collision shapes, so concave muscles never steal taps from their neighbours.
public final class MeshPicker: @unchecked Sendable {
    public struct Hit: Sendable {
        public var meshIndex: Int
        public var id: String
        public var distance: Float
        public var point: Vec3
        public var normal: Vec3
    }

    private struct Entry {
        let id: String
        let bounds: AABB
        let positions: [Vec3]
        let indices: [UInt32]
        // coarse sub-boxes over consecutive triangle runs to skip most triangles quickly
        let chunkBoxes: [AABB]
        let chunkSize: Int
    }

    private let entries: [Entry]

    public init(meshes: [BXMMesh], chunkSize: Int = 64) {
        entries = meshes.map { m in
            var boxes: [AABB] = []
            let triCount = m.indices.count / 3
            var start = 0
            while start < triCount {
                let end = Swift.min(triCount, start + chunkSize)
                var pts: [Vec3] = []
                pts.reserveCapacity((end - start) * 3)
                for t in start..<end {
                    pts.append(m.positions[Int(m.indices[t * 3])])
                    pts.append(m.positions[Int(m.indices[t * 3 + 1])])
                    pts.append(m.positions[Int(m.indices[t * 3 + 2])])
                }
                boxes.append(AABB(points: pts))
                start = end
            }
            return Entry(id: m.id, bounds: m.bounds, positions: m.positions, indices: m.indices,
                         chunkBoxes: boxes, chunkSize: chunkSize)
        }
    }

    public var count: Int { entries.count }

    /// Nearest hit among meshes for which `isPickable(index, id)` is true.
    /// Hidden meshes should be excluded so taps go through peeled layers.
    public func pick(origin: Vec3, direction: Vec3, isPickable: (Int, String) -> Bool) -> Hit? {
        let dir = vnormalize(direction)
        let inv = Vec3(1 / (abs(dir.x) > 1e-9 ? dir.x : 1e-9),
                       1 / (abs(dir.y) > 1e-9 ? dir.y : 1e-9),
                       1 / (abs(dir.z) > 1e-9 ? dir.z : 1e-9))
        var best: Hit?
        // visit candidate meshes ordered by box entry distance
        var candidates: [(Int, Float)] = []
        for (i, e) in entries.enumerated() where isPickable(i, e.id) {
            if let t = e.bounds.intersect(origin: origin, invDir: inv) { candidates.append((i, t)) }
        }
        candidates.sort { $0.1 < $1.1 }
        for (i, tBox) in candidates {
            if let b = best, tBox > b.distance { break }
            let e = entries[i]
            for (c, box) in e.chunkBoxes.enumerated() {
                guard let tc = box.intersect(origin: origin, invDir: inv) else { continue }
                if let b = best, tc > b.distance { continue }
                let first = c * e.chunkSize
                let last = Swift.min(e.indices.count / 3, first + e.chunkSize)
                for t in first..<last {
                    let a = e.positions[Int(e.indices[t * 3])]
                    let b = e.positions[Int(e.indices[t * 3 + 1])]
                    let cc = e.positions[Int(e.indices[t * 3 + 2])]
                    if let d = MeshPicker.intersectTriangle(origin: origin, dir: dir, a: a, b: b, c: cc),
                       d < (best?.distance ?? .greatestFiniteMagnitude) {
                        var n = vnormalize(vcross(b - a, cc - a))
                        if vdot(n, dir) > 0 { n = -n }
                        best = Hit(meshIndex: i, id: e.id, distance: d, point: origin + dir * d, normal: n)
                    }
                }
            }
        }
        return best
    }

    /// Möller–Trumbore, double sided.
    public static func intersectTriangle(origin: Vec3, dir: Vec3, a: Vec3, b: Vec3, c: Vec3) -> Float? {
        let e1 = b - a
        let e2 = c - a
        let p = vcross(dir, e2)
        let det = vdot(e1, p)
        if abs(det) < 1e-10 { return nil }
        let invDet = 1 / det
        let s = origin - a
        let u = vdot(s, p) * invDet
        if u < 0 || u > 1 { return nil }
        let q = vcross(s, e1)
        let v = vdot(dir, q) * invDet
        if v < 0 || u + v > 1 { return nil }
        let t = vdot(e2, q) * invDet
        return t > 1e-5 ? t : nil
    }
}

/// The same for a body in the middle of an exercise: its points are moved with its bones for the one tap.
public struct PosedPicker {
    private let picker: MeshPicker
    private let index: [Int]

    /// `include`: the meshes that can be tapped now (the others are not worked out).
    public init(meshes: [BXMMesh], skin: MotionSkin, pack: MotionPack, pose: [MotionPlace], include: (Int) -> Bool = { _ in true }) {
        var moved: [BXMMesh] = [], index: [Int] = [], first = 0
        for (i, m) in meshes.enumerated() {
            if include(i) {
                var p = m
                p.positions = skin.moved(m.positions, from: first, pack: pack, pose: pose)
                p.bounds = AABB(points: p.positions)
                moved.append(p)
                index.append(i)
            }
            first += m.positions.count
        }
        picker = MeshPicker(meshes: moved)
        self.index = index
    }

    /// Hits carry the mesh's number in the whole body.
    public func pick(origin: Vec3, direction: Vec3, isPickable: (Int, String) -> Bool) -> MeshPicker.Hit? {
        var hit = picker.pick(origin: origin, direction: direction) { isPickable(index[$0], $1) }
        if let i = hit?.meshIndex { hit?.meshIndex = index[i] }
        return hit
    }
}

/// Orbit camera maths shared by the atlas, the lab and the web preview.
public struct OrbitState: Equatable, Sendable {
    public var target: Vec3
    public var yaw: Float      // radians, 0 = looking at the front (+Z side)
    public var pitch: Float    // radians, positive = looking down
    public var distance: Float

    public init(target: Vec3, yaw: Float, pitch: Float, distance: Float) {
        self.target = target
        self.yaw = yaw
        self.pitch = pitch
        self.distance = distance
    }

    public static let fullBody = OrbitState(target: Vec3(0, 0.88, 0), yaw: 0, pitch: 0.05, distance: 4.6)

    public var eye: Vec3 {
        let cp = cos(pitch)
        return target + Vec3(sin(yaw) * cp, sin(pitch), cos(yaw) * cp) * distance
    }

    public func clamped() -> OrbitState {
        var s = self
        s.pitch = clampf(pitch, -1.2, 1.2)
        s.distance = clampf(distance, 0.18, 7.5)
        return s
    }

    /// Interpolates along the shortest yaw path.
    public static func lerp(_ a: OrbitState, _ b: OrbitState, _ t: Float) -> OrbitState {
        var dy = b.yaw - a.yaw
        while dy > .pi { dy -= 2 * .pi }
        while dy < -.pi { dy += 2 * .pi }
        return OrbitState(target: vmix(a.target, b.target, t), yaw: a.yaw + dy * t,
                          pitch: a.pitch + (b.pitch - a.pitch) * t,
                          distance: a.distance + (b.distance - a.distance) * t)
    }

    /// Framing for a structure: look at it along the surface normal that was tapped (or from the
    /// side it lives on), close enough that it fills most of the view.
    public static func focus(on center: Vec3, radius: Float, normal: Vec3?, fovDegrees: Float = 30) -> OrbitState {
        var dir = normal ?? Vec3(0, 0, center.z < -0.02 ? -1 : 1)
        // keep the camera roughly level and outside the body
        dir.y = clampf(dir.y, -0.45, 0.55)
        if abs(dir.x) < 1e-3 && abs(dir.z) < 1e-3 { dir.z = 1 }
        dir = vnormalize(dir)
        let yaw = atan2(dir.x, dir.z)
        let pitch = asin(clampf(dir.y, -0.9, 0.9))
        let half = Float(fovDegrees) * .pi / 360
        let fit = (radius * 1.9) / tan(half)
        return OrbitState(target: center, yaw: yaw, pitch: pitch, distance: clampf(fit, 0.22, 2.4)).clamped()
    }
}
