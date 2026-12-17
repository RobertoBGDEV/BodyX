import XCTest
import Foundation
@testable import BodyXCore

/// Validation of the shipped anatomy assets (Assets/Anatomy) through the code the iOS app runs on them:
/// the BXM decoder, the catalog model, the cutaway planner, step-aside and the tap picker.
///
/// - pack ↔ catalog: one mesh per catalog structure, same ids, bounds that agree
/// - left/right: the id suffix, the `side` field and the geometry agree; every left has its right twin
///   with the same name, group and tissue, mirrored in place
/// - groups and targets: every muscle group is one the app knows, every target exists in content.json
/// - cutaways: every selectable structure opens skin patches on its own side, the same patches the web
///   app opens (tools/validate/fixtures/tap_rays_<model>.json, written by tools/validate/app_audit.cjs)
/// - step-aside: what covers a muscle exists, is selectable and lies on its side
/// - taps: the web app's audit taps, replayed as rays through MeshPicker with the app's tap filter,
///   select the same structure as on the web
///
/// BODYX_ASSETS points the tests at another pack folder (a candidate build before it is installed);
/// BODYX_FIXTURES at another folder of tap fixtures. Without a fixture the parity checks are skipped.
final class AssetValidationTests: XCTestCase {
    struct Model {
        let name: String
        let catalog: String
        let bxm: String
    }
    static let models = [
        Model(name: "athlete", catalog: "catalog_athlete", bxm: "body_athlete"),
        Model(name: "anatomical", catalog: "catalog", bxm: "body"),
    ]

    static let repo: URL = URL(fileURLWithPath: #filePath)
        .deletingLastPathComponent().deletingLastPathComponent()
        .deletingLastPathComponent().deletingLastPathComponent().deletingLastPathComponent()
    static var assets: URL {
        if let p = ProcessInfo.processInfo.environment["BODYX_ASSETS"], !p.isEmpty { return URL(fileURLWithPath: p) }
        return repo.appendingPathComponent("Assets/Anatomy")
    }
    static var fixtures: URL {
        if let p = ProcessInfo.processInfo.environment["BODYX_FIXTURES"], !p.isEmpty { return URL(fileURLWithPath: p) }
        return repo.appendingPathComponent("tools/validate/fixtures")
    }

    // Decoding a pack takes a while; each is decoded once for the whole suite.
    final class Cache: @unchecked Sendable {
        let lock = NSLock()
        var catalogs: [String: AnatomyCatalog] = [:]
        var packs: [String: BXMPack] = [:]
        var pickers: [String: MeshPicker] = [:]
        var library: ContentLibrary?
    }
    static let cache = Cache()

    func catalog(_ m: Model) throws -> AnatomyCatalog {
        let c = Self.cache
        c.lock.lock(); defer { c.lock.unlock() }
        if let x = c.catalogs[m.name] { return x }
        let url = Self.assets.appendingPathComponent("\(m.catalog).json")
        guard FileManager.default.fileExists(atPath: url.path) else { throw XCTSkip("no \(url.path)") }
        let x = try AnatomyCatalog.load(Data(contentsOf: url))
        c.catalogs[m.name] = x
        return x
    }

    func pack(_ m: Model) throws -> BXMPack {
        let c = Self.cache
        c.lock.lock(); defer { c.lock.unlock() }
        if let x = c.packs[m.name] { return x }
        let url = Self.assets.appendingPathComponent("\(m.bxm).bxm")
        guard FileManager.default.fileExists(atPath: url.path) else { throw XCTSkip("no \(url.path)") }
        let x = try BXMDecoder.decode(Data(contentsOf: url))
        c.packs[m.name] = x
        return x
    }

    func picker(_ m: Model) throws -> MeshPicker {
        let p = try pack(m)
        let c = Self.cache
        c.lock.lock(); defer { c.lock.unlock() }
        if let x = c.pickers[m.name] { return x }
        let x = MeshPicker(meshes: p.meshes)
        c.pickers[m.name] = x
        return x
    }

    func library() throws -> ContentLibrary {
        let c = Self.cache
        c.lock.lock(); defer { c.lock.unlock() }
        if let x = c.library { return x }
        let x = try ContentLibrary.load(Data(contentsOf: Self.repo.appendingPathComponent("Content/content.json")))
        c.library = x
        return x
    }

    struct Fixture: Decodable {
        struct Tap: Decodable {
            let id: String
            let selected: String?
            let origin: [Float]
            let direction: [Float]
            let peel: Int
        }
        let model: String
        let taps: [Tap]
        let cutaways: [String: [String]]?
    }

    func fixture(_ m: Model) throws -> Fixture {
        let url = Self.fixtures.appendingPathComponent("tap_rays_\(m.name).json")
        guard FileManager.default.fileExists(atPath: url.path) else {
            throw XCTSkip("no tap fixture \(url.path) (run tools/validate/app_audit.cjs --rays)")
        }
        return try JSONDecoder().decode(Fixture.self, from: Data(contentsOf: url))
    }

    /// Lists every problem (up to a point) before failing, so one run shows the whole picture.
    func report(_ problems: [String], _ what: String, file: StaticString = #filePath, line: UInt = #line) {
        guard !problems.isEmpty else { return }
        let shown = problems.prefix(40).joined(separator: "\n  ")
        XCTFail("\(problems.count) \(what):\n  \(shown)\(problems.count > 40 ? "\n  …" : "")", file: file, line: line)
    }

    // MARK: - pack ↔ catalog

    func testPackAndCatalogAgree() throws {
        for m in Self.models {
            let cat = try catalog(m)
            let p = try pack(m)
            var problems: [String] = []
            let meshIds = p.meshes.map(\.id)
            let structIds = cat.structures.map(\.id)
            if Set(meshIds).count != meshIds.count { problems.append("\(m.name): duplicate mesh ids") }
            if Set(structIds).count != structIds.count { problems.append("\(m.name): duplicate catalog ids") }
            for id in Set(meshIds).subtracting(structIds).sorted() { problems.append("\(m.name): mesh \(id) has no catalog entry") }
            for id in Set(structIds).subtracting(meshIds).sorted() { problems.append("\(m.name): \(id) has no mesh") }
            let byId = Dictionary(cat.structures.map { ($0.id, $0) }, uniquingKeysWith: { a, _ in a })
            for mesh in p.meshes {
                guard let s = byId[mesh.id] else { continue }
                if mesh.triangleCount == 0 { problems.append("\(m.name): \(mesh.id) has no triangles"); continue }
                // the catalog's box is the mesh's own box (positions are quantised to 16 bits of the pack)
                let d = max(vlength(mesh.bounds.min - s.bounds.min), vlength(mesh.bounds.max - s.bounds.max))
                if d > 0.004 { problems.append("\(m.name): \(mesh.id) mesh box differs from the catalog's by \(Int(d * 1000)) mm") }
                if s.isSelectable && !s.bounds.expanded(by: 0.002).contains(s.centerVector) {
                    problems.append("\(m.name): \(s.id) centre outside its box")
                }
            }
            report(problems, "pack/catalog mismatches")
        }
    }

    // MARK: - left / right

    func testSidesMatchIdsAndGeometry() throws {
        for m in Self.models {
            let cat = try catalog(m)
            let p = try pack(m)
            let meshes = Dictionary(p.meshes.map { ($0.id, $0) }, uniquingKeysWith: { a, _ in a })
            var problems: [String] = []
            for s in cat.structures where s.tissue != .bone || s.side != .c {
                let suffix = s.id.hasSuffix("_l") ? Side.l : s.id.hasSuffix("_r") ? Side.r : Side.c
                if suffix != s.side { problems.append("\(m.name): \(s.id) is side \(s.side.rawValue)"); continue }
                guard s.side != .c, let mesh = meshes[s.id] else { continue }
                // the catalog's +x is the subject's left: nearly all of a left structure lies at x > 0
                let sign: Float = s.side == .l ? 1 : -1
                let wrong = mesh.positions.filter { $0.x * sign < -0.005 }.count
                if Double(wrong) > 0.1 * Double(mesh.positions.count) {
                    problems.append("\(m.name): \(s.id) has \(wrong * 100 / max(mesh.positions.count, 1))% of its vertices on the other side")
                }
            }
            // a central structure that lies entirely on one side is a left or right one carrying a central id
            for s in cat.structures where s.side == .c && s.tissue != .bone && s.tissue != .skin && s.tissue != .eye {
                if s.min[0] > 0.005 || s.max[0] < -0.005 { problems.append("\(m.name): central \(s.id) lies entirely on one side") }
            }
            report(problems, "side errors")
        }
    }

    func testMirrorPairs() throws {
        for m in Self.models {
            let cat = try catalog(m)
            let byId = Dictionary(cat.structures.map { ($0.id, $0) }, uniquingKeysWith: { a, _ in a })
            var problems: [String] = []
            for s in cat.structures where s.side != .c {
                guard let mid = CutawayPlanner.mirrorId(of: s), let t = byId[mid] else {
                    problems.append("\(m.name): \(s.id) has no other-side twin"); continue
                }
                guard s.side == .l else { continue }
                for (k, a, b) in [("name", s.name, t.name), ("base", s.base, t.base), ("group", s.group, t.group),
                                  ("tissue", s.tissue.rawValue, t.tissue.rawValue), ("target", s.target ?? "-", t.target ?? "-")] where a != b {
                    problems.append("\(m.name): \(s.id) \(k) \(a) vs \(b)")
                }
                // mirrored in place: centres reflect across the midline (skin patches are cut per side and
                // may differ more)
                let tol: Float = s.tissue == .skin ? 0.05 : 0.015
                let c = s.centerVector, d = t.centerVector
                let e = vlength(Vec3(c.x + d.x, c.y - d.y, c.z - d.z))
                if e > tol { problems.append("\(m.name): \(s.id) and its twin are \(Int(e * 1000)) mm from mirror images") }
            }
            report(problems, "mirror-pair errors")
        }
    }

    // MARK: - groups and training targets

    func testGroupsAndTargetsAreKnown() throws {
        let lib = try library()
        for m in Self.models {
            let cat = try catalog(m)
            var problems: [String] = []
            for s in cat.structures where s.isSelectable {
                if BodyGroup.byId[s.group] == nil { problems.append("\(m.name): \(s.id) in unknown group \(s.group)") }
            }
            for s in cat.structures {
                if let t = s.target, lib.targetsById[t] == nil { problems.append("\(m.name): \(s.id) has unknown target \(t)") }
                if s.isSelectable, let t = lib.cutawayTarget(for: s), lib.targetsById[t] == nil {
                    problems.append("\(m.name): \(s.id) resolves to unknown target \(t)")
                }
            }
            report(problems, "group/target errors")
        }
        var problems: [String] = []
        for e in lib.exercises { for mu in e.muscles where lib.targetsById[mu.target] == nil { problems.append("\(e.id) uses unknown target \(mu.target)") } }
        // every target is made of structures of the full (anatomical) model
        let full = try catalog(Self.models[1])
        let bases = Set(full.structures.map(\.base))
        for t in lib.targets { for b in t.bases where !bases.contains(b) && !bases.contains(b.replacingOccurrences(of: "(", with: "").replacingOccurrences(of: ")", with: "")) {
            problems.append("target \(t.id): no structure with base \(b)")
        } }
        report(problems, "content errors")
    }

    /// Plain words reach the trunk's deeper content: the breathing muscles, the throat, the deep spine.
    func testSearchFindsTheTrunkContent() throws {
        let index = SearchIndex(catalog: nil, library: try library())
        func keys(_ q: String) -> [String] { index.search(q, limit: 8).map(\.key) }
        XCTAssertTrue(keys("breathe").contains("breathing"), "breathe: \(keys("breathe"))")
        XCTAssertTrue(keys("diaphragm").contains("diaphragm"), "diaphragm: \(keys("diaphragm"))")
        XCTAssertTrue(keys("swallow").contains("hyoid"), "swallow: \(keys("swallow"))")
        XCTAssertTrue(keys("chin tuck").contains("chin-tuck"), "chin tuck: \(keys("chin tuck"))")
        XCTAssertTrue(keys("deep spine").contains("deep_spine"), "deep spine: \(keys("deep spine"))")
    }

    func testSearchFindsTheArmContent() throws {
        let index = SearchIndex(catalog: nil, library: try library())
        func keys(_ q: String) -> [String] { index.search(q, limit: 8).map(\.key) }
        XCTAssertTrue(keys("pinch").contains("plate-pinch"), "pinch: \(keys("pinch"))")
        XCTAssertTrue(keys("thumb").contains("thenar"), "thumb: \(keys("thumb"))")
        XCTAssertTrue(keys("pronation").contains("dumbbell-pronation-supination"), "pronation: \(keys("pronation"))")
        XCTAssertTrue(keys("supinator").contains("forearm_rotators"), "supinator: \(keys("supinator"))")
        XCTAssertTrue(keys("hand").contains("hands"), "hand: \(keys("hand"))")
        XCTAssertTrue(keys("gripper").contains("hand-gripper"), "gripper: \(keys("gripper"))")
    }

    // MARK: - research

    func testResearchDecodesAndCitesKnownStudies() throws {
        let lib = try library()
        let withResearch = lib.exercises.filter { $0.research != nil }
        XCTAssertGreaterThanOrEqual(withResearch.count, 50)
        for e in withResearch {
            let r = e.research!
            XCTAssertFalse(r.phases.isEmpty, "\(e.id): no phases")
            XCTAssertFalse(r.muscles.isEmpty, "\(e.id): no muscles")
            let phaseIds = Set(r.phases.map(\.id))
            var cited = r.studies + r.findings.flatMap(\.studies) + r.tips.flatMap(\.studies) + r.rom.flatMap(\.studies)
                + (r.hardest?.studies ?? [])
            for m in r.muscles {
                XCTAssertNotNil(lib.targetsById[m.target], "\(e.id): unknown target \(m.target)")
                for p in m.phases { XCTAssertTrue(phaseIds.contains(p.phase ?? ""), "\(e.id): \(m.name) in unknown phase \(p.phase ?? "-")") }
                cited += m.phases.flatMap(\.studies) + (m.overall?.studies ?? [])
            }
            for id in cited { XCTAssertNotNil(lib.studiesById[id], "\(e.id) cites unknown study \(id)") }
        }
        // the overhead press: the studies' own numbers, front and side delt both prime movers, rear delt far behind
        let ohp = try XCTUnwrap(lib.exercisesById["overhead-press"]?.research)
        let bars = try XCTUnwrap(ohp.measured)
        XCTAssertEqual(bars.unit, "% of max effort")
        let v = Dictionary(bars.muscles.map { ($0.muscle.target, $0.level.value ?? 0) }, uniquingKeysWith: max)
        XCTAssertEqual(v["delt_front"] ?? 0, 33.3, accuracy: 0.05)
        XCTAssertEqual(v["delt_side"] ?? 0, 27.9, accuracy: 0.05)
        XCTAssertLessThan(v["delt_rear"] ?? 99, 15)
        XCTAssertTrue(ohp.hardest?.studies.contains("hernandez-belmonte-2021") ?? false)
        // a study with a PMID links to its own PubMed page
        XCTAssertEqual(lib.studiesById["campos-2020"]?.link?.absoluteString, "https://pubmed.ncbi.nlm.nih.gov/33312291/")
        XCTAssertEqual(lib.studiesById["campos-2020"]?.shortCite, "Campos et al. 2020")
        XCTAssertEqual(lib.studiesById["van-den-tillaar-2013"]?.shortCite.hasPrefix("van den Tillaar"), true)
        // labs are drawn from the research: no share bars, every curve a muscle the research rates per phase
        for lab in lib.bundle.labs {
            XCTAssertTrue(lab.share.isEmpty, "\(lab.id) still has share bars")
            XCTAssertFalse(lab.activation.series.isEmpty, "\(lab.id) has no curves")
        }
    }

    // MARK: - everyday language

    /// BodyX is for everyone: what the app shows about exercises and muscles stays in everyday words. The technical
    /// detail lives in tools/content/research and the anatomical names, which the app shows only as small subtitles.
    func testShownTextIsInEverydayWords() throws {
        let lib = try library()
        let jargon = try NSRegularExpression(pattern: #"\b(EMG|MVIC|MVC|concentric|eccentric|isometric|moment arm|torque|biomechanics?|activation|kinematics?|1RM|sagittal|flexion|extension|abduction|adduction|proximal|distal|anterior|posterior|deltoid|pectoralis|vastus|gluteus|latissimus|sternocostal|lockout|et al)\b"#, options: [.caseInsensitive])
        func check(_ text: String, _ where_: String, _ problems: inout [String]) {
            let r = NSRange(text.startIndex..., in: text)
            if let m = jargon.firstMatch(in: text, range: r), let rr = Range(m.range, in: text) {
                problems.append("\(where_): \"\(text[rr])\" in \"\(text.prefix(90))\"")
            }
        }
        var problems: [String] = []
        for e in lib.exercises {
            check(e.summary, "\(e.id) summary", &problems)
            for c in e.cues { check(c, "\(e.id) cue", &problems) }
            guard let r = e.research else { continue }
            for x in r.rom { check(x.joint + " " + x.text, "\(e.id) movement", &problems) }
            for p in r.phases { check(p.name, "\(e.id) phase", &problems) }
            for m in r.muscles { check(m.name, "\(e.id) muscle", &problems) }
            if let h = r.hardest { check(h.text, "\(e.id) hardest part", &problems) }
            for f in r.findings { check(f.text, "\(e.id) finding", &problems) }
            for t in r.tips { check(t.change + ": " + t.effect, "\(e.id) tip", &problems) }
            if let ev = r.evidence { check(ev, "\(e.id) evidence", &problems) }
        }
        for t in lib.targets {
            check(t.name, "target \(t.id)", &problems)
            if let n = t.note { check(n, "target \(t.id) note", &problems) }
        }
        for lab in lib.bundle.labs {
            check(lab.axisLabel + " " + lab.evidence.summary + " " + lab.activation.method, "lab \(lab.id)", &problems)
            for p in lab.phases { for n in p.notes { check(p.name + " " + p.caption + " " + n.text, "lab \(lab.id)", &problems) } }
        }
        // every muscle of the sculpture has an everyday name and action
        let muscles = lib.bundle.muscles ?? []
        XCTAssertGreaterThanOrEqual(muscles.count, 180)
        for m in muscles { check(m.name + " " + m.does, "muscle \(m.base)", &problems) }
        XCTAssertEqual(lib.muscle(forBase: "Acromial part of deltoid muscle")?.name, "Side shoulder")
        XCTAssertEqual(lib.targetsById["delt_front"]?.name, "Front shoulder")
        XCTAssertEqual(lib.targetsById["delt_front"]?.aka, "Front delt")
        XCTAssertEqual(lib.exercisesById["overhead-press"]?.movement, "Push overhead")
        XCTAssertTrue(problems.isEmpty, problems.prefix(30).joined(separator: "\n"))
    }

    // MARK: - cutaways

    func planner(_ cat: AnatomyCatalog, _ lib: ContentLibrary) -> CutawayPlanner {
        // built as the app builds it (SculptureController.load)
        CutawayPlanner(structures: cat.structures, targetOf: { lib.cutawayTarget(for: $0) })
    }

    func testEverySelectableStructureOpensACutawayOnItsSide() throws {
        let lib = try library()
        for m in Self.models {
            let cat = try catalog(m)
            let plan = planner(cat, lib)
            guard plan.hasSkin else { continue }
            let byId = Dictionary(cat.structures.map { ($0.id, $0) }, uniquingKeysWith: { a, _ in a })
            var problems: [String] = []
            for s in cat.structures where s.isSelectable {
                let cuts = plan.patches(over: s)
                if cuts.isEmpty && s.group != "head" && s.group != "jaw" {
                    problems.append("\(m.name): \(s.id) (\(s.group), layer \(s.layer)) opens no skin patch")
                }
                for c in cuts {
                    guard let p = byId[c], p.isSkinPatch else { problems.append("\(m.name): \(s.id) opens \(c), not a skin patch"); continue }
                    if s.side != .c && p.side != s.side { problems.append("\(m.name): \(s.id) opens \(c) on the other side") }
                }
            }
            report(problems, "cutaway errors")
        }
    }

    func testCutawaysMatchTheWebApp() throws {
        let lib = try library()
        var checked = 0
        for m in Self.models {
            let fx: Fixture
            do { fx = try fixture(m) } catch is XCTSkip { continue }
            guard let web = fx.cutaways else { continue }
            let cat = try catalog(m)
            let plan = planner(cat, lib)
            let byId = Dictionary(cat.structures.map { ($0.id, $0) }, uniquingKeysWith: { a, _ in a })
            var problems: [String] = []
            for (id, cuts) in web.sorted(by: { $0.key < $1.key }) {
                guard let s = byId[id] else { problems.append("\(m.name): fixture names \(id), not in the catalog"); continue }
                let mine = plan.patches(over: s)
                checked += 1
                if mine != Set(cuts) {
                    problems.append("\(m.name): \(id) iOS opens \(mine.sorted()) but the web \(cuts)")
                }
            }
            report(problems, "cutaway differences between iOS and the web")
        }
        if checked == 0 { throw XCTSkip("no cutaway fixture") }
    }

    func testStepAsideListsCoveringStructuresOnTheSameSide() throws {
        for m in Self.models {
            let cat = try catalog(m)
            let byId = Dictionary(cat.structures.map { ($0.id, $0) }, uniquingKeysWith: { a, _ in a })
            var problems: [String] = []
            for s in cat.structures where s.isSelectable {
                let cov = s.covered ?? 0
                if cov < 0 || cov > 1 { problems.append("\(m.name): \(s.id) covered \(cov)") }
                for id in s.covered_by ?? [] {
                    guard let o = byId[id] else { problems.append("\(m.name): \(s.id) covered by unknown \(id)"); continue }
                    if id == s.id { problems.append("\(m.name): \(s.id) covers itself") }
                    if !o.isSelectable { problems.append("\(m.name): \(s.id) covered by \(id), a \(o.tissue.rawValue)") }
                    if s.side != .c && o.side != .c && o.side != s.side { problems.append("\(m.name): \(s.id) covered by \(id) on the other side") }
                }
                if !s.stepAside.isEmpty && s.stepAside.contains(s.id) { problems.append("\(m.name): \(s.id) steps itself aside") }
            }
            report(problems, "step-aside errors")
        }
    }

    // MARK: - taps

    /// The app's tap with nothing selected, Anatomy mode, everything revealed, bones hidden
    /// (SculptureController.handleTap): the first muscle or connective structure at the current depth;
    /// the sculpted head in front blocks it.
    func appTap(_ picker: MeshPicker, _ structs: [Structure?], origin: Vec3, direction: Vec3, peel: Int) -> String? {
        let hit = picker.pick(origin: origin, direction: direction) { i, _ in
            guard i < structs.count, let s = structs[i] else { return false }
            switch s.tissue {
            case .muscle, .connective: return s.layer == 0 || s.layer > peel
            default: return false
            }
        }
        let head = picker.pick(origin: origin, direction: direction) { _, id in id == "head" }
        if let h = hit, let hd = head, hd.distance < h.distance { return nil }
        return hit?.id
    }

    func testWebTapsReplayOnThePicker() throws {
        var replayed = 0
        for m in Self.models {
            let fx: Fixture
            do { fx = try fixture(m) } catch is XCTSkip { continue }
            let cat = try catalog(m)
            let p = try pack(m)
            let pk = try picker(m)
            let index = StructureIndex(cat)
            let structs = p.meshes.map { index.byId[$0.id] }
            var problems: [String] = []
            var wrongOnBoth = 0
            for t in fx.taps {
                let o = Vec3(t.origin[0], t.origin[1], t.origin[2])
                let d = vnormalize(Vec3(t.direction[0], t.direction[1], t.direction[2]))
                let got = appTap(pk, structs, origin: o, direction: d, peel: t.peel)
                replayed += 1
                if got != t.selected { problems.append("\(m.name): tap for \(t.id) selects \(got ?? "nothing") on iOS, \(t.selected ?? "nothing") on the web") }
                if got != t.id { wrongOnBoth += 1 }
            }
            report(problems, "taps that differ between iOS and the web")
            // the web audit already fails on its own wrong taps; here the picker must match it
            print("\(m.name): \(fx.taps.count) taps replayed, \(fx.taps.count - wrongOnBoth) select the tapped structure")
        }
        if replayed == 0 { throw XCTSkip("no tap fixture") }
    }

    func testFixturesNameCurrentStructures() throws {
        for m in Self.models {
            let fx: Fixture
            do { fx = try fixture(m) } catch is XCTSkip { continue }
            let cat = try catalog(m)
            let ids = Set(cat.structures.map(\.id))
            let stale = fx.taps.map(\.id).filter { !ids.contains($0) }
            XCTAssert(stale.isEmpty, "\(m.name) fixture is stale (regenerate with app_audit.cjs --rays): \(stale.prefix(10))")
            XCTAssertEqual(fx.model, m.name)
        }
    }
}
