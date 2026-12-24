import XCTest
import Foundation
@testable import BodyXCore

/// The rep's timing, effort and joint figures: the same values as web/rep.test.mjs, so that the app and the web
/// viewer move alike. And the muscles' borders (Borders.swift).
final class RepTests: XCTestCase {
    static let library: ContentLibrary = {
        let url = ClayPackTests.repo.appendingPathComponent("Content/content.json")
        return try! ContentLibrary.load(Data(contentsOf: url))
    }()

    func near(_ a: Double?, _ b: Double, _ message: String = "", line: UInt = #line) {
        guard let a else { return XCTFail("nil is not \(b) \(message)", line: line) }
        XCTAssertEqual(a, b, accuracy: 1e-6, message, line: line)
    }

    func testTheBeatGoesOutAndComesBack() {
        near(Rep.travel(.positions, 0), 0); near(Rep.travel(.positions, 0.25), 0.5); near(Rep.travel(.directions, 0.5), 1)
        near(Rep.travel(.positions, 0.75), 0.5); near(Rep.travel(.positions, 1), 0); near(Rep.travel(.positions, 1.25), 0.5)
        near(Rep.travel(.hold, 0.1), 1)
        for p in [0, 0.2, 0.5, 0.9, 1] { near(Rep.travel(.positions, Rep.time(at: p)), p) }
        XCTAssertEqual(Rep.now(Date(timeIntervalSinceReferenceDate: 8 * 1000 + 2)), 0.25, accuracy: 1e-9)
    }

    func testPlacesAlongTheWay() {
        near(Rep.along(.positions, phases: 3, 0), 0); near(Rep.along(.positions, phases: 3, 0.25), 1)
        near(Rep.along(.positions, phases: 3, 0.5), 2); near(Rep.along(.positions, phases: 3, 0.75), 1)
        XCTAssertEqual([0, 0.25, 0.5, 0.75].map { Rep.phase(.positions, phases: 3, $0) }, [0, 1, 2, 1])
        XCTAssertEqual((0..<3).map { Rep.place(.positions, phases: 3, of: $0) }, [0, 0.5, 1])
    }

    func testTheWayOutAndTheWayBack() {
        XCTAssertEqual([0, 0.49, 0.51, 0.99].map { Rep.phase(.directions, phases: 2, $0) }, [0, 0, 1, 1])
        near(Rep.along(.directions, phases: 2, 0.25), 0); near(Rep.along(.directions, phases: 2, 0.5), 0.5)
        near(Rep.along(.directions, phases: 2, 0.75), 1)
        XCTAssertEqual(Rep.phase(.hold, phases: 1, 0.7), 0)
        XCTAssertEqual((0..<2).map { Rep.place(.directions, phases: 2, of: $0) }, [0.25, 0.75])
    }

    func testEffortMovesBetweenKnownPhases() {
        func level(_ l: String?, _ phase: String? = nil) -> ActivationLevel {
            ActivationLevel(phase: phase, level: l, value: nil, unit: nil, evidence: "measured", studies: [])
        }
        func muscle(_ overall: ActivationLevel?, _ phases: [ActivationLevel]) -> ResearchMuscle {
            ResearchMuscle(name: "m", anatomical: nil, target: "t", role: .primary, phases: phases, overall: overall)
        }
        let r = ExerciseResearch(confidence: "high", summary: nil, rom: [],
                                 phases: ["a", "b", "c"].map { ResearchPhase(id: $0, name: $0) }, rep: .positions,
                                 muscles: [], hardest: nil, findings: [], tips: [], evidence: nil, studies: [])
        let m = muscle(level("moderate"), [level("low", "a"), level(nil, "b"), level("high", "c")])
        near(Rep.effort(of: m, in: r, at: 0), 0.35); near(Rep.effort(of: m, in: r, at: 0.25), 0.62)
        near(Rep.effort(of: m, in: r, at: 0.5), 0.92)
        near(Rep.effort(of: muscle(level("low"), []), in: r, at: 0.3), 0.35)
        XCTAssertNil(Rep.effort(of: muscle(nil, []), in: r, at: 0.3))
    }

    func testTheJointsTurnTheWayABodyDoes() {
        let elbow = JointDial.elbow.figure.at, bent = JointDial.elbow.tip(90, 10)
        XCTAssertTrue(bent.x > elbow.x + 9 && abs(bent.y - elbow.y) < 1e-6, "a bent elbow points forward")
        XCTAssertLessThan(JointDial.shoulder.tip(170, 10).y, JointDial.shoulder.figure.at.y, "a raised arm is above the shoulder")
        XCTAssertLessThan(JointDial.knee.tip(90, 10).x, JointDial.knee.figure.at.x, "a bent knee takes the shin back")
        XCTAssertLessThan(JointDial.ankle.tip(20, 10).y, JointDial.ankle.figure.at.y, "lifted toes go up")
        XCTAssertGreaterThan(JointDial.lean.tip(60, 10).x, JointDial.lean.figure.at.x, "the body leans forward")
        let start = JointDial.elbow.tip(0, 26)
        near(start.x, 46); near(start.y, 82)
    }

    func testEveryJointRangeInTheContentCanBeDrawn() {
        var n = 0
        for e in Self.library.exercises {
            for q in e.research?.rom ?? [] {
                guard let d = q.drawing else { XCTAssertNil(q.dial, e.id); XCTAssertNil(q.swing, e.id); continue }
                n += 1
                XCTAssertTrue(q.movement! <= 180 && abs(d.from) <= 180 && abs(d.to) <= 180, "\(e.id) \(q.joint)")
                XCTAssertTrue(q.heldAt != nil || q.movement! >= 5, "\(e.id) \(q.joint) hardly moves")
                near(q.angle(at: 0), d.from); near(q.angle(at: 1), d.to)
            }
        }
        XCTAssertEqual(n, 37)
    }

    func testEveryExerciseSaysHowItsRepRuns() {
        for e in Self.library.exercises {
            guard let r = e.research, let rep = r.rep else { XCTFail("\(e.id): no rep"); continue }
            XCTAssertEqual(rep == .hold, r.phases.count < 2, e.id)
            if let h = r.hardest { XCTAssertTrue(r.phases.contains { $0.id == h.phase }, e.id) }
            for m in r.muscles {
                for t in stride(from: 0.0, to: 1, by: 0.05) {
                    if let x = Rep.effort(of: m, in: r, at: t) { XCTAssertTrue(x >= 0.1 && x <= 1, "\(e.id) \(m.name) \(x)") }
                }
            }
        }
    }

    // MARK: - Borders

    func testLightFollowsEffort() {
        near(Rep.bright(nil), 0.62); near(Rep.bright(0), 0.16); near(Rep.bright(0.92), 1.0616)
    }

    /// The exercises listed on a muscle's page, with how hard they make it work.
    func testExercisesOfAMuscle() throws {
        let hits = Self.library.hits(forBases: ["Latissimus dorsi muscle"], named: "Lats")
        XCTAssertGreaterThan(hits.count, 8)
        XCTAssertEqual(hits.first?.role, .primary)
        XCTAssertNotNil(hits.first { $0.id == "pull-up" }?.level)
        for (a, b) in zip(hits, hits.dropFirst()) {
            XCTAssertTrue(a.role < b.role || (a.role == b.role && (a.level?.strength ?? 0) >= (b.level?.strength ?? 0)), "\(a.id) before \(b.id)")
        }
        XCTAssertTrue(Self.library.hits(forBases: ["No such muscle"], named: "x").isEmpty)
    }

    func testBorderOfASquareSheet() {
        // 5 by 5 points a centimetre apart: the rim is the border, its neighbours are a centimetre in, the middle is far
        var p: [Vec3] = [], ix: [UInt32] = []
        for y in 0..<5 { for x in 0..<5 { p.append(Vec3(Float(x), Float(y), 0) * 0.01) } }
        for y in 0..<4 { for x in 0..<4 {
            let a = UInt32(y * 5 + x)
            ix += [a, a + 1, a + 6, a, a + 6, a + 5]
        } }
        let d = MeshBorder.distances(positions: p, indices: ix)
        XCTAssertEqual(d[0], 0); XCTAssertEqual(d[2], 0); XCTAssertEqual(d[14], 0)
        XCTAssertEqual(d[6], 0.01, accuracy: 1e-6); XCTAssertEqual(d[8], 0.01, accuracy: 1e-6)
        XCTAssertEqual(d[12], MeshBorder.far)
    }

    func testAClosedMeshHasNoBorder() {
        let p = [Vec3(0, 0, 0), Vec3(1, 0, 0), Vec3(0, 1, 0), Vec3(0, 0, 1)]
        let d = MeshBorder.distances(positions: p, indices: [0, 2, 1, 0, 1, 3, 1, 2, 3, 2, 0, 3])
        XCTAssertEqual(d, [Float](repeating: MeshBorder.far, count: 4))
    }

    func testEverySurfaceMuscleOfEveryBodyHasABorder() throws {
        for b in try ClayPackTests.loadBodies() {
            let start = Date()
            for m in b.pack.meshes {
                guard let s = b.catalog.structures.first(where: { $0.id == m.id }), s.tissue == .muscle, s.layer == 0 else { continue }
                let d = MeshBorder.distances(m)
                XCTAssertTrue(d.contains(0), "\(b.name) \(m.id): no border")
                XCTAssertTrue(d.allSatisfy { $0 >= 0 && $0 <= MeshBorder.far }, "\(b.name) \(m.id)")
            }
            print("borders \(b.name): \(Date().timeIntervalSince(start)) s")
        }
    }
}
