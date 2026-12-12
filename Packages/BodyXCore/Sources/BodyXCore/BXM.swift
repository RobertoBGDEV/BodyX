import Foundation

// Decoder for BodyX mesh packs (`body.bxm`) produced by tools/anatomy-pipeline/build_model.py.
//
// Layout (little endian):
//   "BXM1" | UInt32 headerLength | JSON header (headerLength bytes) | blob
// Per mesh, the blob holds 4-byte-aligned arrays at the offsets given in the header:
//   positions  UInt16 x3  quantised to the pack bounds
//   normals    Int16  x2  octahedral
//   uvs        Float16 x2 (u across fibres, v along fibres; tiles of the fibre texture)
//   tangents   Int16  x3  octahedral xy + handedness sign
//   indices    UInt16 or UInt32 triangles, ordered by submesh

public enum BXMError: Error, Equatable {
    case badMagic
    case truncated
    case badHeader(String)
}

public struct BXMHeader: Codable, Sendable {
    public struct Bounds: Codable, Sendable {
        public var min: [Float]
        public var max: [Float]
    }
    public struct Submesh: Codable, Sendable, Hashable {
        public var material: String
        public var start: Int
        public var count: Int
    }
    public struct Mesh: Codable, Sendable {
        public var id: String
        public var vertexCount: Int
        public var indexCount: Int
        public var index32: Bool
        public var positions: Int
        public var normals: Int
        public var uvs: Int
        public var tangents: Int
        public var indices: Int
        public var submeshes: [Submesh]
    }
    public struct Fibre: Codable, Sendable {
        public var bundlesPerTile: Int
        public var bundleWidth: Float
        public var tileLength: Float
    }
    public var format: String
    public var version: Int
    public var bounds: Bounds
    public var meshes: [Mesh]
    public struct SurfaceAtlas: Codable, Sendable {
        public struct Region: Codable, Sendable {
            public var id: String?
            public var target: String?
        }
        public var regions: [Region]
        public var rows: Int
        public var distanceScale: Float
        public var version: Int?
    }
    public var obsidian: SurfaceAtlas?
    public var fibre: Fibre?
}

/// One decoded structure (muscle, bone, tendon sheet…).
public struct BXMMesh: Sendable {
    public var id: String
    public var positions: [Vec3]
    public var normals: [Vec3]
    public var uvs: [SIMD2<Float>]
    /// xyz tangent + w handedness (bitangent = cross(normal, tangent) * w)
    public var tangents: [SIMD4<Float>]
    public var indices: [UInt32]
    public var submeshes: [BXMHeader.Submesh]
    public var bounds: AABB

    public var triangleCount: Int { indices.count / 3 }
}

public struct BXMPack: Sendable {
    public var header: BXMHeader
    public var meshes: [BXMMesh]

    public func mesh(id: String) -> BXMMesh? { meshes.first { $0.id == id } }
}

public enum BXMDecoder {
    public static func decode(_ data: Data) throws -> BXMPack {
        guard data.count >= 8 else { throw BXMError.truncated }
        let bytes = [UInt8](data)
        guard bytes[0] == 0x42, bytes[1] == 0x58, bytes[2] == 0x4D, bytes[3] == 0x31 else { throw BXMError.badMagic }
        let headerLength = Int(readU32(bytes, 4))
        guard 8 + headerLength <= bytes.count else { throw BXMError.truncated }
        let headerData = Data(bytes[8..<(8 + headerLength)])
        let header: BXMHeader
        do {
            header = try JSONDecoder().decode(BXMHeader.self, from: headerData)
        } catch {
            throw BXMError.badHeader(String(describing: error))
        }
        guard header.bounds.min.count == 3, header.bounds.max.count == 3 else { throw BXMError.badHeader("bounds") }
        let base = 8 + headerLength
        let lo = Vec3(header.bounds.min[0], header.bounds.min[1], header.bounds.min[2])
        let hi = Vec3(header.bounds.max[0], header.bounds.max[1], header.bounds.max[2])
        let ext = hi - lo

        var meshes: [BXMMesh] = []
        meshes.reserveCapacity(header.meshes.count)
        for m in header.meshes {
            let n = m.vertexCount
            let idxBytes = m.indexCount * (m.index32 ? 4 : 2)
            let ends = [m.positions + n * 6, m.normals + n * 4, m.uvs + n * 4, m.tangents + n * 6, m.indices + idxBytes]
            guard ends.allSatisfy({ base + $0 <= bytes.count }) else { throw BXMError.truncated }

            var pos = [Vec3](repeating: .zero, count: n)
            var nrm = [Vec3](repeating: .zero, count: n)
            var uv = [SIMD2<Float>](repeating: .zero, count: n)
            var tan = [SIMD4<Float>](repeating: .zero, count: n)
            var lo3 = Vec3(repeating: .greatestFiniteMagnitude)
            var hi3 = Vec3(repeating: -.greatestFiniteMagnitude)
            for i in 0..<n {
                let p = base + m.positions + i * 6
                let q = Vec3(Float(readU16(bytes, p)), Float(readU16(bytes, p + 2)), Float(readU16(bytes, p + 4)))
                let v = lo + q / 65535 * ext
                pos[i] = v
                lo3 = Vec3(min(lo3.x, v.x), min(lo3.y, v.y), min(lo3.z, v.z))
                hi3 = Vec3(max(hi3.x, v.x), max(hi3.y, v.y), max(hi3.z, v.z))

                let o = base + m.normals + i * 4
                nrm[i] = octDecode(readI16(bytes, o), readI16(bytes, o + 2))

                let u = base + m.uvs + i * 4
                uv[i] = SIMD2(halfToFloat(readU16(bytes, u)), halfToFloat(readU16(bytes, u + 2)))

                let t = base + m.tangents + i * 6
                let td = octDecode(readI16(bytes, t), readI16(bytes, t + 2))
                tan[i] = SIMD4(td.x, td.y, td.z, readI16(bytes, t + 4) < 0 ? -1 : 1)
            }
            var idx = [UInt32](repeating: 0, count: m.indexCount)
            let ib = base + m.indices
            if m.index32 {
                for i in 0..<m.indexCount { idx[i] = readU32(bytes, ib + i * 4) }
            } else {
                for i in 0..<m.indexCount { idx[i] = UInt32(readU16(bytes, ib + i * 2)) }
            }
            meshes.append(BXMMesh(id: m.id, positions: pos, normals: nrm, uvs: uv, tangents: tan, indices: idx,
                                  submeshes: m.submeshes, bounds: AABB(min: lo3, max: hi3)))
        }
        return BXMPack(header: header, meshes: meshes)
    }

    // MARK: - Primitive readers

    @inline(__always) static func readU16(_ b: [UInt8], _ o: Int) -> UInt16 {
        UInt16(b[o]) | (UInt16(b[o + 1]) << 8)
    }

    @inline(__always) static func readI16(_ b: [UInt8], _ o: Int) -> Int16 {
        Int16(bitPattern: readU16(b, o))
    }

    @inline(__always) static func readU32(_ b: [UInt8], _ o: Int) -> UInt32 {
        UInt32(b[o]) | (UInt32(b[o + 1]) << 8) | (UInt32(b[o + 2]) << 16) | (UInt32(b[o + 3]) << 24)
    }

    /// IEEE 754 half → Float without relying on the platform Float16 type.
    public static func halfToFloat(_ h: UInt16) -> Float {
        let sign: UInt32 = UInt32(h & 0x8000) << 16
        var exp = Int32((h >> 10) & 0x1F)
        var mant = UInt32(h & 0x03FF)
        if exp == 0 {
            if mant == 0 { return Float(bitPattern: sign) }
            while mant & 0x0400 == 0 {
                mant <<= 1
                exp -= 1
            }
            exp += 1
            mant &= 0x03FF
        } else if exp == 31 {
            return Float(bitPattern: sign | 0x7F80_0000 | (mant << 13))
        }
        let e = UInt32(exp + (127 - 15)) << 23
        return Float(bitPattern: sign | e | (mant << 13))
    }

    public static func octDecode(_ x: Int16, _ y: Int16) -> Vec3 {
        var nx = Float(x) / 32767
        var ny = Float(y) / 32767
        let nz = 1 - abs(nx) - abs(ny)
        if nz < 0 {
            let ox = nx, oy = ny
            nx = (1 - abs(oy)) * (ox >= 0 ? 1 : -1)
            ny = (1 - abs(ox)) * (oy >= 0 ? 1 : -1)
        }
        return vnormalize(Vec3(nx, ny, nz))
    }
}
