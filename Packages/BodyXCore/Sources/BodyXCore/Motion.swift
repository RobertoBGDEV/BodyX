import Foundation

// The body performing an exercise: reads the movements (Assets/<body>/motion_*.bin, written by tools/motion/bake.py,
// which describes the file) and works out where every bone and piece of equipment is at any moment. The same thing as
// web/motion.js, checked against the same files (MotionTests.swift, web/motion.test.mjs): change both together.

/// Where a bone or a piece of equipment is. A standing point x goes to size * turn(x - origin) + place, origin being the
/// place the bone turns about on the standing body; a point of a piece of equipment is stretched by its size along y,
/// turned, and put in its place.
public struct MotionPlace: Equatable, Sendable {
    /// a quaternion: x y z w
    public var turn: SIMD4<Float>
    public var place: Vec3
    public var size: Float

    public init(turn: SIMD4<Float> = SIMD4(0, 0, 0, 1), place: Vec3 = .zero, size: Float = 1) {
        self.turn = turn
        self.place = place
        self.size = size
    }

    static func unit(_ q: SIMD4<Float>) -> SIMD4<Float> {
        let l = (q * q).sum().squareRoot()
        return l > 0 ? q / l : SIMD4(0, 0, 0, 1)
    }

    /// v turned by a quaternion.
    public static func turned(_ v: Vec3, by q: SIMD4<Float>) -> Vec3 {
        let u = Vec3(q.x, q.y, q.z), t = 2 * vcross(u, v)
        return v + q.w * t + vcross(u, t)
    }

    static func times(_ a: SIMD4<Float>, _ b: SIMD4<Float>) -> SIMD4<Float> {
        let u = Vec3(a.x, a.y, a.z), v = Vec3(b.x, b.y, b.z)
        let w = a.w * v + b.w * u + vcross(u, v)
        return SIMD4(w.x, w.y, w.z, a.w * b.w - vdot(u, v))
    }
}

/// One exercise's movement.
public struct BodyMove: Decodable, Sendable {
    /// the first of its numbers
    public let at: Int
    /// how many moments: the first at the start of the movement, the last at its far end (once round, for a loop)
    public let n: Int
    /// how many times it runs in one beat; 0: out and back
    public let loop: Int
    /// the camera's yaw (0 from the front, growing toward the body's left) and pitch, in degrees
    public let camera: [Float]
    /// the point looked at
    public let look: [Float]
    /// half the width, height and depth that must fit in the picture
    public let half: [Float]
    /// the equipment: mesh names in props.bxm
    public let props: [String]

    /// How far along the movement the body is at `t` of the beat: 0 the start, 1 the far end; round and round for a loop.
    /// An exercise you hold still keeps breathing: its movement is small and slow.
    public func progress(_ t: Double) -> Double {
        loop > 0 ? Rep.wrap(Rep.wrap(t) * Double(loop)) : 0.5 - 0.5 * cos(2 * .pi * Rep.wrap(t))
    }

    /// The camera that holds the whole movement. `aspect`: the view's width over its height; `free`: how much of its
    /// height the body has to itself (a sheet covers the rest).
    public func camera(fovDegrees: Float, aspect: Float, free: Float = 1) -> OrbitState {
        let k = tan(fovDegrees * .pi / 360)
        let d = 1.06 * max(half[1] / (k * max(free, 0.2)), half[0] / (k * max(aspect, 0.2))) + 0.6 * half[2]
        return OrbitState(target: Vec3(look[0], look[1], look[2]), yaw: camera[0] * .pi / 180, pitch: camera[1] * .pi / 180, distance: d).clamped()
    }
}

public enum MotionError: Error { case notMotion, truncated, badHeader(String) }

/// Every exercise's movement for one body.
public struct MotionPack: Sendable {
    public let bones: [String]
    /// the bone each hangs on (-1: none), always an earlier one
    public let parent: [Int]
    /// the place each bone turns about on the standing body
    public let origin: [Vec3]
    public let moves: [String: BodyMove]
    private let numbers: [Int16]
    private let scale: (turn: Float, place: Float, size: Float)

    private struct Header: Decodable {
        struct Unit: Decodable { let turn: Float, place: Float, size: Float }
        let bones: [String], parent: [Int], origin: [[Float]], unit: Unit, moves: [String: BodyMove]
    }

    public init(_ data: Data) throws {
        let bytes = [UInt8](data)
        guard bytes.count >= 8, bytes[0] == 0x42, bytes[1] == 0x58, bytes[2] == 0x50, bytes[3] == 0x31 else { throw MotionError.notMotion }
        let start = 8 + Int(BXMDecoder.readU32(bytes, 4))
        guard start <= bytes.count else { throw MotionError.truncated }
        let head: Header
        do { head = try JSONDecoder().decode(Header.self, from: Data(bytes[8..<start])) } catch { throw MotionError.badHeader(String(describing: error)) }
        guard head.parent.count == head.bones.count, head.origin.count == head.bones.count, head.origin.allSatisfy({ $0.count == 3 }),
              head.parent.enumerated().allSatisfy({ $1 < $0 }) else { throw MotionError.badHeader("bones") }
        let count = (bytes.count - start) / 2
        for (id, m) in head.moves {
            guard m.n >= 2, m.at >= 0, m.camera.count == 2, m.look.count == 3, m.half.count == 3 else { throw MotionError.badHeader(id) }
            guard m.at + m.n * (head.bones.count + m.props.count) * 8 <= count else { throw MotionError.truncated }
        }
        bones = head.bones
        parent = head.parent
        origin = head.origin.map { Vec3($0[0], $0[1], $0[2]) }
        moves = head.moves
        scale = (head.unit.turn, head.unit.place, head.unit.size)
        numbers = (0..<count).map { BXMDecoder.readI16(bytes, start + 2 * $0) }
    }

    /// The pose `u` (0 … 1) of the way through a movement: the bones, then its equipment.
    public func pose(_ m: BodyMove, at u: Double) -> (body: [MotionPlace], kit: [MotionPlace]) {
        let rows = bones.count + m.props.count, x = min(1, max(0, u)) * Double(m.n - 1)
        let i = min(m.n - 2, Int(x)), f = Float(x - Double(i))
        func row(_ r: Int) -> MotionPlace {
            let a = m.at + (i * rows + r) * 8, b = a + rows * 8
            func at(_ k: Int) -> Float { Float(numbers[a + k]) * (1 - f) + Float(numbers[b + k]) * f }
            return MotionPlace(turn: MotionPlace.unit(SIMD4(at(0), at(1), at(2), at(3))),
                               place: Vec3(at(4), at(5), at(6)) / scale.place, size: at(7) / scale.size)
        }
        return ((0..<bones.count).map(row), (bones.count..<rows).map(row))
    }

    /// The standing body.
    public var standing: [MotionPlace] { origin.map { MotionPlace(place: $0) } }

    /// Each bone as seen from the bone it hangs on.
    public func loosen(_ pose: [MotionPlace]) -> [MotionPlace] {
        pose.indices.map { i in
            guard parent[i] >= 0 else { return pose[i] }
            let up = pose[parent[i]], back = SIMD4(-up.turn.x, -up.turn.y, -up.turn.z, up.turn.w)
            return MotionPlace(turn: MotionPlace.times(back, pose[i].turn), place: MotionPlace.turned(pose[i].place - up.place, by: back), size: pose[i].size)
        }
    }

    /// And back again.
    public func fasten(_ loose: [MotionPlace]) -> [MotionPlace] {
        var out = loose
        for i in loose.indices where parent[i] >= 0 {
            let up = out[parent[i]]
            out[i].turn = MotionPlace.times(up.turn, loose[i].turn)
            out[i].place = MotionPlace.turned(loose[i].place, by: up.turn) + up.place
        }
        return out
    }

    /// `f` of the way from one loose pose to another: every joint turns the short way round.
    public static func mix(_ a: [MotionPlace], _ b: [MotionPlace], _ f: Float) -> [MotionPlace] {
        zip(a, b).map { p, q in
            var c = (p.turn * q.turn).sum()
            let s: Float = c < 0 ? -1 : 1
            c = min(1, c * s)
            let h = acos(c), k = sin(h)
            let u = k > 1e-3 ? sin((1 - f) * h) / k : 1 - f, v = (k > 1e-3 ? sin(f * h) / k : f) * s
            return MotionPlace(turn: MotionPlace.unit(p.turn * u + q.turn * v), place: vmix(p.place, q.place, f), size: p.size + (q.size - p.size) * f)
        }
    }

    /// Where a standing point goes that follows bone `i` alone.
    public func moved(_ x: Vec3, bone i: Int, _ pose: [MotionPlace]) -> Vec3 {
        pose[i].size * MotionPlace.turned(x - origin[i], by: pose[i].turn) + pose[i].place
    }
}

/// How much each point of a body follows which bones (Assets/<body>/skin_*.bin): four bone numbers and four weights in
/// 255ths a point, in the order of the body pack's meshes.
public struct MotionSkin: Sendable {
    public let bytes: [UInt8]
    public init(_ data: Data) { bytes = [UInt8](data) }
    public var count: Int { bytes.count / 8 }

    /// Bone and weight `k` (0 … 3) of a point.
    @inlinable public func bone(_ v: Int, _ k: Int) -> Int { Int(bytes[8 * v + k]) }
    @inlinable public func weight(_ v: Int, _ k: Int) -> Float { Float(bytes[8 * v + 4 + k]) / 255 }

    /// What a mesh's own skeleton needs: the bones its points follow, and for each point which of those (counted from 0)
    /// and how much. Every point has `each` of them, the unused ones with no weight.
    public struct Joints: Sendable {
        public var bones: [Int] = []
        public var each = 1
        public var follows: [(joint: Int, weight: Float)] = []
    }
    public func joints(of points: Range<Int>) -> Joints {
        var out = Joints(), number = [Int](repeating: -1, count: 256)
        for v in points {
            var n = 0
            for k in 0..<4 where bytes[8 * v + 4 + k] > 0 { number[Int(bytes[8 * v + k])] = 0; n += 1 }
            out.each = max(out.each, n)
        }
        out.bones = number.indices.filter { number[$0] >= 0 }
        for (i, b) in out.bones.enumerated() { number[b] = i }
        out.follows.reserveCapacity(points.count * out.each)
        for v in points {
            var n = 0
            for k in 0..<4 where bytes[8 * v + 4 + k] > 0 { out.follows.append((number[bone(v, k)], weight(v, k))); n += 1 }
            while n < out.each { out.follows.append((0, 0)); n += 1 }
        }
        return out
    }

    /// Points from `first` on, where the body is now.
    public func moved(_ points: [Vec3], from first: Int, pack: MotionPack, pose: [MotionPlace]) -> [Vec3] {
        points.indices.map { i in
            var out = Vec3.zero
            for k in 0..<4 {
                let w = weight(first + i, k)
                if w > 0 { out += w * pack.moved(points[i], bone: bone(first + i, k), pose) }
            }
            return out
        }
    }
}

/// What one body needs to perform the exercises: its movements, how its points follow the bones, and the equipment.
public struct BodyMotion: Sendable {
    public let pack: MotionPack
    public let skin: MotionSkin
    public let props: [String: BXMMesh]

    /// nil when the files are not made for this body.
    public init?(motion: Data, skin: Data, props: Data, body: BXMPack) {
        guard let pack = try? MotionPack(motion), let kit = try? BXMDecoder.decode(props) else { return nil }
        self.pack = pack
        self.skin = MotionSkin(skin)
        self.props = Dictionary(kit.meshes.map { ($0.id, $0) }, uniquingKeysWith: { a, _ in a })
        guard self.skin.count == body.meshes.reduce(0, { $0 + $1.positions.count }) else { return nil }
    }
}

/// A body on its way from one pose to another: from standing into an exercise, between exercises, and back.
public struct MotionPlayer {
    /// seconds from one pose into another
    public static let glide: Float = 1.3

    public let pack: MotionPack
    public private(set) var id: String?
    public private(set) var pose: [MotionPlace]
    public private(set) var kit: [MotionPlace] = []
    /// how far it has come into the pose it is going to, 0 … 1
    public private(set) var arrived: Float = 1
    private var from: [MotionPlace] = []

    public init(pack: MotionPack) {
        self.pack = pack
        pose = pack.standing
    }

    public var move: BodyMove? { id.flatMap { pack.moves[$0] } }
    /// Standing still, with nothing left to draw.
    public var resting: Bool { id == nil && arrived >= 1 }
    /// How much of the equipment shows: it comes as the body arrives.
    public var kitShown: Float { id == nil ? 0 : min(1, max(0, (arrived - 0.55) / 0.4)) }

    /// From however the body is now into an exercise, or back to standing (nil). False when it already is there.
    public mutating func perform(_ next: String?, atOnce: Bool = false) -> Bool {
        let next = next.flatMap { pack.moves[$0] == nil ? nil : $0 }
        guard next != id else { return false }
        from = pack.loosen(pose)
        id = next
        arrived = atOnce ? 1 : 0
        return true
    }

    /// `t`: the moment of the beat.
    public mutating func step(_ dt: Float, at t: Double) {
        arrived = min(1, arrived + dt / Self.glide)
        var goal = pack.standing
        kit = []
        if let move { (goal, kit) = pack.pose(move, at: move.progress(t)) }
        let x = arrived
        pose = x < 1 ? pack.fasten(MotionPack.mix(from, pack.loosen(goal), x * x * x * (x * (6 * x - 15) + 10))) : goal
    }
}
