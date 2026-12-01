import Foundation

// Small, platform-neutral vector helpers. Named with a `v` prefix so they never collide with
// the `simd` module's dot/cross/length when the app imports RealityKit alongside BodyXCore.

public typealias Vec3 = SIMD3<Float>

@inlinable public func vdot(_ a: Vec3, _ b: Vec3) -> Float { a.x * b.x + a.y * b.y + a.z * b.z }

@inlinable public func vcross(_ a: Vec3, _ b: Vec3) -> Vec3 {
    Vec3(a.y * b.z - a.z * b.y, a.z * b.x - a.x * b.z, a.x * b.y - a.y * b.x)
}

@inlinable public func vlength(_ a: Vec3) -> Float { (a.x * a.x + a.y * a.y + a.z * a.z).squareRoot() }

@inlinable public func vnormalize(_ a: Vec3) -> Vec3 {
    let l = vlength(a)
    return l > 1e-12 ? a / l : Vec3(0, 1, 0)
}

@inlinable public func vmix(_ a: Vec3, _ b: Vec3, _ t: Float) -> Vec3 { a + (b - a) * t }

@inlinable public func clampf(_ x: Float, _ lo: Float, _ hi: Float) -> Float { min(max(x, lo), hi) }

/// Smooth ease used by camera moves (cubic ease-in-out).
@inlinable public func easeInOut(_ t: Float) -> Float {
    let x = clampf(t, 0, 1)
    return x < 0.5 ? 4 * x * x * x : 1 - pow(-2 * x + 2, 3) / 2
}

/// Axis-aligned bounding box.
public struct AABB: Codable, Hashable, Sendable {
    public var min: Vec3
    public var max: Vec3

    public init(min: Vec3, max: Vec3) {
        self.min = min
        self.max = max
    }

    public init(points: [Vec3]) {
        var lo = Vec3(repeating: .greatestFiniteMagnitude)
        var hi = Vec3(repeating: -.greatestFiniteMagnitude)
        for p in points {
            lo = Vec3(Swift.min(lo.x, p.x), Swift.min(lo.y, p.y), Swift.min(lo.z, p.z))
            hi = Vec3(Swift.max(hi.x, p.x), Swift.max(hi.y, p.y), Swift.max(hi.z, p.z))
        }
        self.min = lo
        self.max = hi
    }

    public var center: Vec3 { (min + max) * 0.5 }
    public var radius: Float { vlength(max - min) * 0.5 }

    public func intersects(_ o: AABB) -> Bool {
        min.x <= o.max.x && max.x >= o.min.x && min.y <= o.max.y && max.y >= o.min.y && min.z <= o.max.z && max.z >= o.min.z
    }

    public func contains(_ p: Vec3) -> Bool {
        p.x >= min.x && p.x <= max.x && p.y >= min.y && p.y <= max.y && p.z >= min.z && p.z <= max.z
    }

    public func expanded(by d: Float) -> AABB { AABB(min: min - Vec3(repeating: d), max: max + Vec3(repeating: d)) }

    /// Slab test. Returns the entry distance along the ray, or nil when the ray misses.
    public func intersect(origin: Vec3, invDir: Vec3) -> Float? {
        var tmin: Float = 0
        var tmax: Float = .greatestFiniteMagnitude
        for k in 0..<3 {
            let t1 = (min[k] - origin[k]) * invDir[k]
            let t2 = (max[k] - origin[k]) * invDir[k]
            tmin = Swift.max(tmin, Swift.min(t1, t2))
            tmax = Swift.min(tmax, Swift.max(t1, t2))
        }
        return tmax >= tmin ? tmin : nil
    }
}
