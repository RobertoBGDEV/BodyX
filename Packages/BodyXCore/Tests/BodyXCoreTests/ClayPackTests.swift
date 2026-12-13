import XCTest
import Foundation
@testable import BodyXCore

/// The clay athlete pack (tools/muscle/clay_pack.py → Assets/ClayStudio/body_clay.bxm + catalog_clay.json),
/// through the code the iOS app runs on it. Without the pack every test skips. BODYX_CLAY points the tests at
/// another folder.
///
/// - pack ↔ catalog: one mesh per structure, same ids, triangle counts that agree
/// - every muscle is an anatomy-catalog muscle with the same name, group and side; the unlabelled skin is
///   one non-selectable structure
/// - the training groups the app paints (chest, lats, quads, ...) all have muscles on the clay body
/// - taps: rays at the chest, the mid-back and the thigh pick the expected muscles with the app's filter;
///   a ray at the face is blocked by the unlabelled skin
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
            XCTAssertEqual(s.layer, 0, s.id)
            guard let a = anatomy[s.id] else { XCTFail("\(s.id) is not in the anatomy catalog"); continue }
            XCTAssertEqual(s.name, a.name, s.id)
            XCTAssertEqual(s.group, a.group, s.id)
            XCTAssertEqual(s.side, a.side, s.id)
            XCTAssertEqual(s.base, a.base, s.id)
            if s.side != .c { XCTAssertEqual(s.center[0] > 0, s.side == .l, "\(s.id) lies on the wrong side") }
        }
        XCTAssertEqual(shells, 1, "one unlabelled skin structure")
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
