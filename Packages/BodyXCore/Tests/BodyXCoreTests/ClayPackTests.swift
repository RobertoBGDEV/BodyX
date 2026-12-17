import XCTest
import Foundation
@testable import BodyXCore

/// The clay athlete pack (tools/muscle/clay_pack.py → Assets/ClayStudio/body_clay.bxm + catalog_clay.json),
/// through the code the iOS app runs on it. Without the pack every test skips. BODYX_CLAY points the tests at
/// another folder.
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
final class ClayPackTests: XCTestCase {
    static let repo: URL = URL(fileURLWithPath: #filePath)
        .deletingLastPathComponent().deletingLastPathComponent()
        .deletingLastPathComponent().deletingLastPathComponent().deletingLastPathComponent()
    static var folder: URL {
        if let p = ProcessInfo.processInfo.environment["BODYX_CLAY"], !p.isEmpty { return URL(fileURLWithPath: p) }
        return repo.appendingPathComponent("Assets/ClayStudio")
    }

    final class Cache: @unchecked Sendable {
        let lock = NSLock()
        var loaded: (AnatomyCatalog, BXMPack, MeshPicker)?
    }
    static let cache = Cache()

    func load() throws -> (AnatomyCatalog, BXMPack, MeshPicker) {
        let c = Self.cache
        c.lock.lock(); defer { c.lock.unlock() }
        if let x = c.loaded { return x }
        let cat = Self.folder.appendingPathComponent("catalog_clay.json")
        let bxm = Self.folder.appendingPathComponent("body_clay.bxm")
        guard FileManager.default.fileExists(atPath: cat.path), FileManager.default.fileExists(atPath: bxm.path) else {
            throw XCTSkip("no clay pack in \(Self.folder.path) (tools/muscle/clay_pack.py)")
        }
        let catalog = try AnatomyCatalog.load(Data(contentsOf: cat))
        let pack = try BXMDecoder.decode(Data(contentsOf: bxm))
        let x = (catalog, pack, MeshPicker(meshes: pack.meshes))
        c.loaded = x
        return x
    }

    func testPackAndCatalogAgree() throws {
        let (catalog, pack, _) = try load()
        let ids = Set(catalog.structures.map(\.id))
        XCTAssertEqual(ids.count, catalog.structures.count, "duplicate structure ids")
        XCTAssertEqual(Set(pack.meshes.map(\.id)), ids)
        let byId = Dictionary(uniqueKeysWithValues: catalog.structures.map { ($0.id, $0) })
        for m in pack.meshes {
            XCTAssertEqual(m.indices.count / 3, byId[m.id]?.triangles, m.id)
            XCTAssertEqual(m.submeshes.map(\.material), ["clay"], m.id)
        }
    }

    func testMuscleMapColours() throws {
        let (catalog, pack, _) = try load()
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
            if a.base != b.base && a.mapColor == b.mapColor { clashes.append("\(a.id) / \(b.id) (muscle)") }
            if a.group != b.group && a.groupColor == b.groupColor { clashes.append("\(a.id) / \(b.id) (group)") }
        }
        XCTAssertGreaterThan(pairs.count, 200, "the muscles should touch along their borders")
        XCTAssertEqual(clashes, [], "touching muscles share a map colour")
    }

    func testMusclesMatchTheAnatomyCatalog() throws {
        let (catalog, _, _) = try load()
        let anatomyURL = Self.repo.appendingPathComponent("Assets/Anatomy/catalog.json")
        guard FileManager.default.fileExists(atPath: anatomyURL.path) else { throw XCTSkip("no anatomy catalog") }
        let anatomy = StructureIndex(try AnatomyCatalog.load(Data(contentsOf: anatomyURL)))
        var shells = 0
        for s in catalog.structures {
            if s.tissue == .skin {
                shells += 1
                XCTAssertFalse(s.isSelectable, s.id)
                XCTAssertFalse(s.isSkinPatch, "\(s.id) would open as a cutaway")
                continue
            }
            XCTAssertEqual(s.tissue, .muscle, s.id)
            if s.layer > 0 {
                XCTAssertGreaterThanOrEqual(s.layer, 2, "\(s.id): a deep muscle is layer 2 or more")
                XCTAssertEqual(s.exposure, 0, "\(s.id): a deep muscle never reaches the skin")
            }
            guard let a = anatomy[s.id] else { XCTFail("\(s.id) is not in the anatomy catalog"); continue }
            XCTAssertEqual(s.name, a.name, s.id)
            XCTAssertEqual(s.group, a.group, s.id)
            XCTAssertEqual(s.side, a.side, s.id)
            XCTAssertEqual(s.base, a.base, s.id)
            if s.side != .c { XCTAssertEqual(s.center[0] > 0, s.side == .l, "\(s.id) lies on the wrong side") }
        }
        XCTAssertEqual(shells, 1, "one unlabelled skin structure")
    }

    func testDeepMusclesLieInsideTheBody() throws {
        let (catalog, pack, picker) = try load()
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
            }) else { problems.append("\(s.id): no mesh"); continue }
            for d in [Vec3(1, 0, 0), Vec3(-1, 0, 0), Vec3(0, 0, 1), Vec3(0, 0, -1)] {
                let hit = picker.pick(origin: probe, direction: d) { i, _ in
                    guard i < structures.count, let t = structures[i] else { return false }
                    return t.layer == 0
                }
                if hit == nil { problems.append("\(s.id): a ray toward \(d) leaves the body without crossing the surface") }
            }
        }
        XCTAssertTrue(problems.isEmpty, problems.prefix(20).joined(separator: "\n"))
    }

    func testEveryReferencedMuscleIsShownWithExercises() throws {
        let (catalog, _, _) = try load()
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
            guard let s = shown.first else { problems.append("\(m.name): not on the clay body and no deep mesh"); continue }
            if Set(shown.map(\.side)) != [.l, .r] && s.side != .c { problems.append("\(m.name): only one side") }
            if m.no_exercise != nil {   // shown, but no strength exercise trains it (the platysma)
                if !library.targets(forBase: m.base).isEmpty { problems.append("\(m.name): marked no_exercise but has a target") }
                continue
            }
            if library.targets(forBase: m.base).isEmpty { problems.append("\(m.name): no training target") }
            if library.exercises(forBase: m.base, group: s.group).isEmpty { problems.append("\(m.name): no exercise") }
        }
        XCTAssertTrue(problems.isEmpty, problems.joined(separator: "\n"))
    }

    func testTrainingGroupsHaveMuscles() throws {
        let (catalog, _, _) = try load()
        let groups = Set(catalog.structures.filter { $0.tissue == .muscle }.map(\.group))
        for g in ["chest", "shoulders", "biceps", "triceps", "forearms", "abs", "obliques", "lats", "traps", "glutes",
                  "quads", "hamstrings", "adductors", "calves"] {
            XCTAssertTrue(groups.contains(g), "no \(g) muscle on the clay body")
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
        let (catalog, pack, picker) = try load()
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
            XCTAssertNotNil(id, "\(c.label): nothing picked")
            if let id { XCTAssertTrue(c.expect(id), "\(c.label): picked \(id)") }
            checked += 1
        }
        XCTAssertGreaterThan(checked, 2)
        // the face: the unlabelled skin blocks the tap
        if let body = index["clay_body"] {
            let top = Vec3(0, body.max[1] - 0.12, 0)
            XCTAssertNil(tap(picker, structures, from: Vec3(0, top.y, 3), to: top), "a tap on the face picked a muscle")
        }
    }
}
