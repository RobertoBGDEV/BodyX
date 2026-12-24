import Foundation

/// How far each point of a muscle's mesh is from the muscle's border, for the thin line of light along it. The clay
/// packs cut every muscle into its own mesh along a smooth border (tools/muscle/cut_borders.py), so the border is the
/// mesh's open edge. The line is under a millimetre wide: only the points of the triangles that touch the border get
/// a real distance, everything else is `far`.
public enum MeshBorder {
    public static let far: Float = 0.03

    public static func distances(_ mesh: BXMMesh) -> [Float] {
        distances(positions: mesh.positions, indices: mesh.indices)
    }

    public static func distances(positions: [Vec3], indices: [UInt32]) -> [Float] {
        var out = [Float](repeating: far, count: positions.count)
        // an edge that only one triangle has is open. Points can be doubled inside a mesh, so edges go by place
        var place = [SIMD3<UInt32>: UInt32](minimumCapacity: positions.count)
        var id = [UInt32](repeating: 0, count: positions.count)
        for (v, p) in positions.enumerated() {
            let key = SIMD3(p.x.bitPattern, p.y.bitPattern, p.z.bitPattern)
            if let k = place[key] { id[v] = k } else { place[key] = UInt32(v); id[v] = UInt32(v) }
        }
        var edges = [UInt64]()
        edges.reserveCapacity(indices.count)
        for f in stride(from: 0, to: indices.count - 2, by: 3) {
            for e in 0..<3 {
                let a = id[Int(indices[f + e])], b = id[Int(indices[f + (e + 1) % 3])]
                if a != b { edges.append(UInt64(min(a, b)) << 32 | UInt64(max(a, b))) }
            }
        }
        edges.sort()
        /// the open edges that meet at a point
        var open = [UInt32: [UInt32]]()
        var i = 0
        while i < edges.count {
            var j = i + 1
            while j < edges.count && edges[j] == edges[i] { j += 1 }
            if j == i + 1 {
                let a = UInt32(edges[i] >> 32), b = UInt32(truncatingIfNeeded: edges[i])
                open[a, default: []].append(b)
                open[b, default: []].append(a)
            }
            i = j
        }
        guard !open.isEmpty else { return out }
        for v in positions.indices where open[id[v]] != nil { out[v] = 0 }
        for f in stride(from: 0, to: indices.count - 2, by: 3) {
            let t = [Int(indices[f]), Int(indices[f + 1]), Int(indices[f + 2])]
            for c in t {
                guard let ends = open[id[c]] else { continue }
                for v in t where open[id[v]] == nil {
                    for e in ends { out[v] = min(out[v], segment(positions[v], positions[c], positions[Int(e)])) }
                }
            }
        }
        return out
    }

    /// The distance from a point to the segment a–b.
    static func segment(_ p: Vec3, _ a: Vec3, _ b: Vec3) -> Float {
        let ab = b - a, l = vdot(ab, ab)
        let t = l > 0 ? clampf(vdot(p - a, ab) / l, 0, 1) : 0
        return vlength(p - (a + ab * t))
    }
}
