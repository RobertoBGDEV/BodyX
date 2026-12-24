import XCTest
import Foundation
@testable import BodyXCore

/// The clay body packs (tools/muscle/clay_pack.py): the muscular man (Assets/ClayStudio/body_clay.bxm +
/// catalog_clay.json), the fit man (Assets/ClayFit/body_clay_fit.bxm + catalog_clay_fit.json) and the fit woman
/// (Assets/ClayFitWoman/body_clay_woman.bxm + catalog_clay_woman.json), each through the code the iOS app runs on
/// it. Every test runs on every pack that is present; without any pack every test skips. BODYX_CLAY points the
/// tests at one other folder (body_clay.bxm + catalog_clay.json).
///
/// - pack ↔ catalog: one mesh per structure, same ids, triangle counts that agree
/// - every muscle is an anatomy-catalog muscle with the same name, group and side; the unlabelled skin is
///   one non-selectable structure; surface muscles are layer 0, deep ones (x-ray meshes) layer 2+
/// - deep muscles lie inside the body: rays from their centre meet the surface on every side
/// - every muscle of a curated region reference (tools/muscle/data/*.json) is on the body or drawn as a
///   deep mesh, and has a training target with exercises (the list the app shows when it is tapped)
/// - the training groups the app paints (chest, lats, quads, ...) all have muscles on the clay body
/// - taps: rays at the chest, the mid-back and the thigh pick the expected muscles with the app's filter;
///   a ray at the face is blocked by the unlabelled skin
/// - the muscle map: every surface muscle has chart colours, a muscle's two sides share them, and two muscles
///   (or two groups) whose meshes touch never share one
/// - fibres (tools/muscle/fibres.py): every muscle mesh has fibre texture coordinates (finite, not flat) and
///   tangents across them; long straight muscles (front thigh, shin, six-pack) have fibres running up and down;
///   every muscle in content.json says in words how its fibres run
final class ClayPackTests: XCTestCase {
    static let repo: URL = URL(fileURLWithPath: #filePath)
        .deletingLastPathComponent().deletingLastPathComponent()
        .deletingLastPathComponent().deletingLastPathComponent().deletingLastPathComponent()
    /// (folder, file suffix) of every clay body
    static var bodies: [(URL, String)] {
        if let p = ProcessInfo.processInfo.environment["BODYX_CLAY"], !p.isEmpty { return [(URL(fileURLWithPath: p), "")] }
        return [("Assets/ClayStudio", ""), ("Assets/ClayFit", "_fit"), ("Assets/ClayFitWoman", "_woman")]
            .map { (repo.appendingPathComponent($0.0), $0.1) }
    }

    struct Body { let name: String; let catalog: AnatomyCatalog; let pack: BXMPack; let picker: MeshPicker }

    final class Cache: @unchecked Sendable {
        let lock = NSLock()
        var loaded: [Body]?
    }
    static let cache = Cache()

    func load() throws -> [Body] { try Self.loadBodies() }

    static func loadBodies() throws -> [Body] {
        let c = Self.cache
        c.lock.lock(); defer { c.lock.unlock() }
        if let x = c.loaded { return x }
        var out: [Body] = []
        for (folder, suffix) in Self.bodies {
            let cat = folder.appendingPathComponent("catalog_clay\(suffix).json")
            let bxm = folder.appendingPathComponent("body_clay\(suffix).bxm")
            guard FileManager.default.fileExists(atPath: cat.path), FileManager.default.fileExists(atPath: bxm.path) else { continue }
            let catalog = try AnatomyCatalog.load(Data(contentsOf: cat))
            let pack = try BXMDecoder.decode(Data(contentsOf: bxm))
            out.append(Body(name: folder.lastPathComponent, catalog: catalog, pack: pack, picker: MeshPicker(meshes: pack.meshes)))
        }
        guard !out.isEmpty else { throw XCTSkip("no clay pack (tools/muscle/clay_pack.py)") }
        c.loaded = out
        return out
    }

    func testEveryBodyIsInstalled() throws {
        guard ProcessInfo.processInfo.environment["BODYX_CLAY"] == nil else { throw XCTSkip("one folder given") }
        let names = try load().map(\.name)
        XCTAssertEqual(names, ["ClayStudio", "ClayFit", "ClayFitWoman"])
    }

    func testPackAndCatalogAgree() throws {
        for b in try load() {
            let (catalog, pack) = (b.catalog, b.pack)
            let ids = Set(catalog.structures.map(\.id))
            XCTAssertEqual(ids.count, catalog.structures.count, "\(b.name): duplicate structure ids")
            XCTAssertEqual(Set(pack.meshes.map(\.id)), ids)
            let byId = Dictionary(uniqueKeysWithValues: catalog.structures.map { ($0.id, $0) })
            for m in pack.meshes {
                XCTAssertEqual(m.indices.count / 3, byId[m.id]?.triangles, "\(b.name) \(m.id)")
                XCTAssertEqual(m.submeshes.map(\.material), ["clay"], "\(b.name) \(m.id)")
            }
        }
    }

    func testMuscleMapColours() throws {
        for b in try load() {
            let (catalog, pack) = (b.catalog, b.pack)
            let surface = catalog.structures.filter { $0.tissue == .muscle && $0.layer == 0 }
            let byId = Dictionary(uniqueKeysWithValues: surface.map { ($0.id, $0) })
            for s in surface {
                XCTAssertNotNil(Structure.hexValue(s.mapColor), "\(s.id): no muscle colour")
                XCTAssertNotNil(Structure.hexValue(s.groupColor), "\(s.id): no group colour")
                if s.id.hasSuffix("_l"), let r = byId[String(s.id.dropLast(2)) + "_r"] {
                    XCTAssertEqual(s.mapColor, r.mapColor, "\(s.id): the two sides differ")
                }
            }
            // touching: two meshes share a point (clay_pack.py doubles the points on a border, one copy per muscle)
            var owners: [SIMD3<Int32>: Set<String>] = [:]
            for m in pack.meshes where byId[m.id] != nil {
                for p in m.positions {
                    owners[SIMD3(Int32((p.x * 1e5).rounded()), Int32((p.y * 1e5).rounded()), Int32((p.z * 1e5).rounded())), default: []].insert(m.id)
                }
            }
            var pairs = Set<String>(), clashes: [String] = []
            for ids in owners.values where ids.count > 1 {
                let sorted = ids.sorted()
                for i in 0..<sorted.count { for j in (i + 1)..<sorted.count { pairs.insert(sorted[i] + "|" + sorted[j]) } }
            }
            for pair in pairs {
                let ab = pair.split(separator: "|").map(String.init)
                guard let a = byId[ab[0]], let b = byId[ab[1]] else { continue }
                if a.base != b.base && a.mapColor == b.mapColor { clashes.append("\(b.name) \(a.id) / \(b.id) (muscle)") }
                if a.group != b.group && a.groupColor == b.groupColor { clashes.append("\(b.name) \(a.id) / \(b.id) (group)") }
            }
            XCTAssertGreaterThan(pairs.count, 200, "\(b.name): the muscles should touch along their borders")
            XCTAssertEqual(clashes, [], "\(b.name): touching muscles share a map colour")
        }
    }

    func testFibreCoordinates() throws {
        for b in try load() {
            let byId = Dictionary(uniqueKeysWithValues: b.catalog.structures.map { ($0.id, $0) })
            var problems: [String] = []
            for m in b.pack.meshes {
                guard let s = byId[m.id], s.tissue == .muscle else { continue }
                if m.uvs.contains(where: { !$0.x.isFinite || !$0.y.isFinite }) { problems.append("\(m.id): a texture coordinate is not a number"); continue }
                let us = m.uvs.map(\.x), vs = m.uvs.map(\.y)
                let spanU = (us.max() ?? 0) - (us.min() ?? 0), spanV = (vs.max() ?? 0) - (vs.min() ?? 0)
                // a muscle spans some of the texture both across (u) and along (v) its fibres (a tile is 2.2 cm
                // across, 7 cm along; a muscle showing only a fingertip of skin is too small to tell)
                if s.radius > 0.02 && (spanU < 0.2 || spanV < 0.2) { problems.append("\(m.id): flat fibre coordinates (u \(spanU), v \(spanV) tiles)") }
                let weak = zip(m.tangents, m.normals).filter { t, n in
                    let t3 = Vec3(t.x, t.y, t.z)
                    return vlength(t3) < 0.5 || abs(vdot(vnormalize(t3), n)) > 0.2
                }.count
                if Float(weak) > 0.02 * Float(m.tangents.count) { problems.append("\(m.id): \(weak) tangents missing or off the surface") }
            }
            XCTAssertTrue(problems.isEmpty, "\(b.name):\n" + problems.prefix(20).joined(separator: "\n"))

            // the drawn fibre lines (where u stays the same, ∂P/∂v) of long straight muscles run up and down
            let meshes = Dictionary(uniqueKeysWithValues: b.pack.meshes.map { ($0.id, $0) })
            for id in ["rectus_femoris_muscle_l", "tibialis_anterior_muscle_r", "rectus_abdominis_muscle_l", "sartorius_muscle_r"] {
                guard let m = meshes[id] else { continue }
                var up: Float = 0, total: Float = 0
                for f in stride(from: 0, to: m.indices.count, by: 3) {
                    let (i0, i1, i2) = (Int(m.indices[f]), Int(m.indices[f + 1]), Int(m.indices[f + 2]))
                    let e1 = m.positions[i1] - m.positions[i0], e2 = m.positions[i2] - m.positions[i0]
                    let d1 = m.uvs[i1] - m.uvs[i0], d2 = m.uvs[i2] - m.uvs[i0]
                    let det = d1.x * d2.y - d2.x * d1.y
                    guard abs(det) > 1e-9 else { continue }
                    let along = (e2 * d1.x - e1 * d2.x) * (1 / det)
                    let area = vlength(vcross(e1, e2))
                    guard vlength(along) > 1e-9 else { continue }
                    up += abs(vnormalize(along).y) * area
                    total += area
                }
                XCTAssertGreaterThan(total, 0, "\(b.name) \(id)")
                // sartorius runs down and inward across the thigh, the others nearly straight down
                let least: Float = id.hasPrefix("sartorius") ? 0.6 : 0.8
                XCTAssertGreaterThan(up / max(total, 1e-9), least, "\(b.name) \(id): fibres do not run along the muscle")
            }
        }
        // the card's words: every muscle of every body says how its fibres run
        let contentURL = Self.repo.appendingPathComponent("Content/content.json")
        let library = try ContentLibrary.load(Data(contentsOf: contentURL))
        let silent = (library.bundle.muscles ?? []).filter { ($0.fibres ?? "").count < 20 }.map(\.base)
        XCTAssertEqual(silent, [], "muscles without a fibre description")
        for b in try load() {
            let missing = Set(b.catalog.structures.filter { $0.tissue == .muscle && library.muscle(forBase: $0.base)?.fibres == nil }.map(\.base))
            XCTAssertEqual(missing, [], "\(b.name): muscles the card cannot describe")
        }
    }

    func testMusclesMatchTheAnatomyCatalog() throws {
        for b in try load() {
            let catalog = b.catalog
            let anatomyURL = Self.repo.appendingPathComponent("Assets/Anatomy/catalog.json")
            guard FileManager.default.fileExists(atPath: anatomyURL.path) else { throw XCTSkip("no anatomy catalog") }
            let anatomy = StructureIndex(try AnatomyCatalog.load(Data(contentsOf: anatomyURL)))
            var shells = 0
            for s in catalog.structures {
                if s.tissue == .skin {
                    shells += 1
                    XCTAssertFalse(s.isSelectable, "\(b.name) \(s.id)")
                    XCTAssertFalse(s.isSkinPatch, "\(s.id) would open as a cutaway")
                    continue
                }
                XCTAssertEqual(s.tissue, .muscle, "\(b.name) \(s.id)")
                if s.layer > 0 {
                    XCTAssertGreaterThanOrEqual(s.layer, 2, "\(s.id): a deep muscle is layer 2 or more")
                    XCTAssertEqual(s.exposure, 0, "\(s.id): a deep muscle never reaches the skin")
                }
                guard let a = anatomy[s.id] else { XCTFail("\(s.id) is not in the anatomy catalog"); continue }
                XCTAssertEqual(s.name, a.name, "\(b.name) \(s.id)")
                XCTAssertEqual(s.group, a.group, "\(b.name) \(s.id)")
                XCTAssertEqual(s.side, a.side, "\(b.name) \(s.id)")
                XCTAssertEqual(s.base, a.base, "\(b.name) \(s.id)")
                if s.side != .c { XCTAssertEqual(s.center[0] > 0, s.side == .l, "\(s.id) lies on the wrong side") }
            }
            XCTAssertEqual(shells, 1, "\(b.name): one unlabelled skin structure")
        }
    }

    func testDeepMusclesLieInsideTheBody() throws {
        for b in try load() {
            let (catalog, pack, picker) = (b.catalog, b.pack, b.picker)
            let index = StructureIndex(catalog)
            let structures = pack.meshes.map { index[$0.id] }
            let deep = catalog.structures.filter { $0.tissue == .muscle && $0.layer > 0 }
            let meshes = Dictionary(uniqueKeysWithValues: pack.meshes.map { ($0.id, $0) })
            var problems: [String] = []
            for s in deep {
                // horizontal rays from the muscle (its vertex nearest the box centre: a ring such as the anal
                // sphincter has an opening at its centre) must all meet the clay surface
                guard let m = meshes[s.id], let probe = m.positions.min(by: {
                    vlength($0 - s.centerVector) < vlength($1 - s.centerVector)
                }) else { problems.append("\(b.name) \(s.id): no mesh"); continue }
                for d in [Vec3(1, 0, 0), Vec3(-1, 0, 0), Vec3(0, 0, 1), Vec3(0, 0, -1)] {
                    let hit = picker.pick(origin: probe, direction: d) { i, _ in
                        guard i < structures.count, let t = structures[i] else { return false }
                        return t.layer == 0
                    }
                    if hit == nil { problems.append("\(b.name) \(s.id): a ray toward \(d) leaves the body without crossing the surface") }
                }
            }
            XCTAssertTrue(problems.isEmpty, problems.prefix(20).joined(separator: "\n"))
        }
    }

    func testEveryReferencedMuscleIsShownWithExercises() throws {
        for b in try load() {
            let catalog = b.catalog
            let dataDir = Self.repo.appendingPathComponent("tools/muscle/data")
            let contentURL = Self.repo.appendingPathComponent("Content/content.json")
            let files = (try? FileManager.default.contentsOfDirectory(atPath: dataDir.path)) ?? []
            struct Reference: Decodable {
                struct Muscle: Decodable { let base: String; let name: String; let no_exercise: String? }
                let muscles: [Muscle]?
            }
            let refs = try files.filter { $0.hasSuffix(".json") }.compactMap { f -> [Reference.Muscle]? in
                try? JSONDecoder().decode(Reference.self, from: Data(contentsOf: dataDir.appendingPathComponent(f))).muscles
            }.flatMap { $0 }
            guard !refs.isEmpty else { throw XCTSkip("no region reference in tools/muscle/data") }
            let library = try ContentLibrary.load(Data(contentsOf: contentURL))
            var problems: [String] = []
            for m in refs {
                let shown = catalog.structures.filter { $0.base == m.base && $0.tissue == .muscle }
                guard let s = shown.first else { problems.append("\(b.name) \(m.name): not on the clay body and no deep mesh"); continue }
                if Set(shown.map(\.side)) != [.l, .r] && s.side != .c { problems.append("\(b.name) \(m.name): only one side") }
                if m.no_exercise != nil {   // shown, but no strength exercise trains it (the platysma)
                    if !library.targets(forBase: m.base).isEmpty { problems.append("\(b.name) \(m.name): marked no_exercise but has a target") }
                    continue
                }
                if library.targets(forBase: m.base).isEmpty { problems.append("\(b.name) \(m.name): no training target") }
                if library.exercises(forBase: m.base, group: s.group).isEmpty { problems.append("\(b.name) \(m.name): no exercise") }
            }
            XCTAssertTrue(problems.isEmpty, problems.joined(separator: "\n"))
        }
    }

    func testTrainingGroupsHaveMuscles() throws {
        for b in try load() {
            let catalog = b.catalog
            let groups = Set(catalog.structures.filter { $0.tissue == .muscle }.map(\.group))
            for g in ["chest", "shoulders", "biceps", "triceps", "forearms", "abs", "obliques", "lats", "traps", "glutes",
                      "quads", "hamstrings", "adductors", "calves"] {
                XCTAssertTrue(groups.contains(g), "\(b.name): no \(g) muscle")
            }
        }
    }

    /// The app's tap filter for this pack: muscles only, then the unlabelled skin blocks a hit behind it.
    func tap(_ picker: MeshPicker, _ structures: [Structure?], from origin: Vec3, to target: Vec3) -> String? {
        let d = vnormalize(target - origin)
        let hit = picker.pick(origin: origin, direction: d) { i, _ in
            i < structures.count && structures[i]?.tissue == .muscle
        }
        let skin = picker.pick(origin: origin, direction: d) { _, id in id == "clay_body" }
        if let h = hit, let s = skin, s.distance < h.distance { return nil }
        return hit?.id
    }

    func testTapsPickTheExpectedMuscles() throws {
        for b in try load() {
            let (catalog, pack, picker) = (b.catalog, b.pack, b.picker)
            let index = StructureIndex(catalog)
            let structures = pack.meshes.map { index[$0.id] }
            func centre(_ ids: [String]) -> Vec3? {
                let c = ids.compactMap { index[$0]?.centerVector }
                guard !c.isEmpty else { return nil }
                return c.reduce(Vec3(0, 0, 0), +) * (1 / Float(c.count))
            }
            struct Case { let label: String; let target: [String]; let from: Vec3; let expect: (String) -> Bool }
            let cases = [
                Case(label: "left chest", target: ["sternocostal_head_of_pectoralis_major_muscle_l"], from: Vec3(0, 0, 3),
                     expect: { $0.contains("pectoralis_major") && $0.hasSuffix("_l") }),
                Case(label: "right chest", target: ["sternocostal_head_of_pectoralis_major_muscle_r"], from: Vec3(0, 0, 3),
                     expect: { $0.contains("pectoralis_major") && $0.hasSuffix("_r") }),
                Case(label: "mid-back", target: ["latissimus_dorsi_muscle_l"], from: Vec3(0, 0, -3),
                     expect: { $0.contains("latissimus") || $0.contains("trapezius") }),
                Case(label: "front thigh", target: ["rectus_femoris_muscle_l"], from: Vec3(0, 0, 3),
                     expect: { $0.contains("rectus_femoris") || $0.contains("vastus") || $0.contains("sartorius") }),
            ]
            var checked = 0
            for c in cases {
                guard let t = centre(c.target) else { continue }
                let origin = Vec3(t.x + c.from.x, t.y + c.from.y, c.from.z)
                let id = tap(picker, structures, from: origin, to: t)
                XCTAssertNotNil(id, "\(b.name) \(c.label): nothing picked")
                if let id { XCTAssertTrue(c.expect(id), "\(b.name) \(c.label): picked \(id)") }
                checked += 1
            }
            XCTAssertGreaterThan(checked, 2)
            // the face: the unlabelled skin blocks the tap
            if let body = index["clay_body"] {
                let top = Vec3(0, body.max[1] - 0.12, 0)
                XCTAssertNil(tap(picker, structures, from: Vec3(0, top.y, 3), to: top), "\(b.name): a tap on the face picked a muscle")
            }
        }
    }
}
