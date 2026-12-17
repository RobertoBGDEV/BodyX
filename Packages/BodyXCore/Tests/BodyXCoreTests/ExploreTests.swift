import XCTest
import Foundation
@testable import BodyXCore

/// The explore view on the clay bodies, through the code the iOS app runs (BodyXCore/Explore.swift):
/// - the body's measurements: the trunk's middle, the hips at a human height, each leg's middle on its own side
/// - the circle lights what is in front of the camera: the chest from the front, the lats or traps from behind, the
///   side shoulder from the side, the calf from behind (the camera follows a leg below the hips), never a muscle
///   on the far side of the body
/// - hysteresis: a muscle comes in at 4.5% of the circle, stays down to 2.5%, and leaves below that
/// - colours in the circle are told apart, and a muscle keeps its colour while it stays
/// - tapping the arm makes the arm the line the camera turns round; tapping the chest keeps the trunk's middle
extension ClayPackTests {
    private func makeRig(_ b: Body) -> (ExploreRig, StructureIndex) {
        let index = StructureIndex(b.catalog)
        return (ExploreRig(meshes: b.pack.meshes, structure: { index[$0] }), index)
    }

    /// The app's samples: surface muscles count, the bare skin hides what is behind it.
    private func samples(_ b: Body, _ index: StructureIndex) -> ExploreSamples {
        ExploreSamples(meshes: b.pack.meshes) { id in
            guard let s = index[id], s.layer == 0 else { return nil }
            return s.tissue == .muscle
        }
    }

    /// What the circle holds for a camera state: with the app's samples, or with exact rays through the mesh (slow).
    private func probe(_ b: Body, _ rig: ExploreRig, _ index: StructureIndex, _ smp: ExploreSamples?, _ s: ExploreState) -> Set<String> {
        var st = s
        st.pivot = rig.pivot(for: s, auto: true, leg: ExploreRig.legSide(yaw: s.yaw, current: 1))
        let cam = rig.camera(st)
        let hits: [String?], rays: [ExploreProbe.Ray]
        if let smp {
            (hits, rays) = smp.probe(eye: cam.eye, target: cam.target, fovDegrees: 30, circle: 0.36)
        } else {
            rays = ExploreProbe.rays(eye: cam.eye, target: cam.target, fovDegrees: 30, circle: 0.36)
            let structures = b.pack.meshes.map { index[$0.id] }
            hits = rays.map { r in
                let h = b.picker.pick(origin: cam.eye, direction: r.direction) { i, _ in structures[i]?.layer == 0 }
                return h.flatMap { structures[$0.meshIndex]?.tissue == .muscle ? $0.id : nil }
            }
        }
        var f = ExploreFocus()
        f.update(hits: hits, rays: rays)
        return f.ids
    }

    func testExploreRigMeasuresTheBody() throws {
        for b in try load() {
            let (rig, _) = makeRig(b)
            XCTAssert(abs(rig.axis.x) < 0.03, "\(b.name): trunk middle x \(rig.axis.x)")
            let hip = (rig.hipY - rig.y0) / rig.height
            XCTAssert(hip > 0.4 && hip < 0.6, "\(b.name): hips at \(hip) of the height")
            for f: Float in [0.1, 0.25, 0.4] {
                let y = rig.y0 + f * rig.height
                guard let l = rig.leg(1, at: y), let r = rig.leg(-1, at: y) else { return XCTFail("\(b.name): no leg at \(f)") }
                XCTAssert(l.x > rig.axis.x + 0.03 && r.x < rig.axis.x - 0.03, "\(b.name): legs at \(f): \(l) \(r)")
                XCTAssert(abs(l.y - rig.axis.y) < 0.2 && abs(r.y - rig.axis.y) < 0.2, "\(b.name): legs at \(f) off the body: \(l) \(r)")
            }
            // the default distance holds about 20 cm of the body in the circle, within the allowed range
            let d = rig.defaultDistance(circle: 0.36, fovDegrees: 30)
            XCTAssert(d > 0.8 && d < 1.6, "\(b.name): default distance \(d)")
        }
    }

    func testExploreCircleLightsWhatIsInFront() throws {
        for b in try load() {
            let (rig, index) = makeRig(b)
            let t00 = Date()
            let smp = samples(b, index)
            let sampleTime = Date().timeIntervalSince(t00)
            let h = rig.height, y0 = rig.y0
            func at(_ yaw: Float, _ f: Float) -> ExploreState { ExploreState(yaw: yaw, y: y0 + f * h, distance: 1.15, pivot: rig.axis) }
            let t0 = Date()
            let chest = probe(b, rig, index, smp, at(0, 0.72))
            let probeTime = Date().timeIntervalSince(t0)
            // the samples agree with exact rays through the mesh on the big muscles in front
            let exact = probe(b, rig, index, nil, at(0, 0.72))
            XCTAssert(exact.contains { $0.contains("pectoralis_major") }, "\(b.name) exact chest: \(exact.sorted())")
            XCTAssertGreaterThanOrEqual(Double(chest.intersection(exact).count), 0.6 * Double(max(chest.count, exact.count)),
                                        "\(b.name): samples \(chest.sorted()) vs exact \(exact.sorted())")
            XCTAssert(chest.contains { $0.contains("pectoralis_major") }, "\(b.name) chest: \(chest.sorted())")
            XCTAssertFalse(chest.contains { $0.contains("latissimus") || $0.contains("transverse_part_of_trapezius") }, "\(b.name) chest sees the back: \(chest.sorted())")
            let back = probe(b, rig, index, smp, at(.pi, 0.70))
            XCTAssert(back.contains { $0.contains("latissimus") || $0.contains("trapezius") }, "\(b.name) back: \(back.sorted())")
            XCTAssertFalse(back.contains { $0.contains("pectoralis") || $0.contains("rectus_abdominis") }, "\(b.name) back sees the front: \(back.sorted())")
            let side = probe(b, rig, index, smp, at(.pi / 2, 0.79))
            XCTAssert(side.contains("acromial_part_of_deltoid_muscle_l"), "\(b.name) left side: \(side.sorted())")
            XCTAssertFalse(side.contains { $0.hasSuffix("_r") && ($0.contains("deltoid") || $0.contains("trapezius") || $0.contains("latissimus")) },
                           "\(b.name) left side sees the right shoulder or back: \(side.sorted())")
            // below the hips the camera follows the leg on its side: the back of the left calf
            let calf = probe(b, rig, index, smp, at(2.9, 0.16))
            XCTAssert(calf.contains { $0.contains("gastrocnemius") && $0.hasSuffix("_l") }, "\(b.name) calf: \(calf.sorted())")
            XCTAssert(!chest.isEmpty && chest.count <= 8 && back.count <= 8)
            print("\(b.name): chest \(chest.count), back \(back.count), side \(side.count), calf \(calf.count) muscles; \(smp.points.count) samples in \(Int(sampleTime * 1000)) ms, one probe \(Int(probeTime * 1000)) ms")
        }
    }

    func testExploreFocusHysteresis() {
        // 100 rays in the circle and 100 around it; muscle "a" covers k of the circle's rays
        let rays = (0..<200).map { ExploreProbe.Ray(direction: Vec3(0, 0, -1), inside: $0 < 100) }
        func hits(_ k: Int, outside: Int = 50) -> [String?] { (0..<200).map { i in i < k || (i >= 100 && i < 100 + outside) ? "a" : nil } }
        var f = ExploreFocus()
        XCTAssertFalse(f.update(hits: hits(3), rays: rays))
        XCTAssertTrue(f.ids.isEmpty, "3% of the circle is not enough to come in")
        XCTAssertTrue(f.update(hits: hits(5), rays: rays))
        XCTAssertEqual(f.ids, ["a"])
        f.update(hits: hits(3), rays: rays)
        XCTAssertEqual(f.ids, ["a"], "at 3% a muscle already in stays")
        f.update(hits: hits(2), rays: rays)
        XCTAssertTrue(f.ids.isEmpty, "below 2.5% it leaves")
        // a small muscle mostly inside the circle comes in at 1%
        f.update(hits: hits(2, outside: 0), rays: rays)
        XCTAssertEqual(f.ids, ["a"])
        // at most `limit`, the biggest first
        var g = ExploreFocus()
        g.limit = 2
        g.update(hits: (0..<200).map { i in i < 30 ? "x" : i < 60 ? "y" : i < 100 ? "z" : nil }, rays: rays)
        XCTAssertEqual(g.ids, ["z", "x"])
    }

    func testExploreColoursAreToldApart() {
        var c = ExploreColours()
        let lime: UInt32 = 0xA2C83A
        let first = c.assign([(key: "Obliques", preferred: lime), (key: "Brachialis", preferred: lime), (key: "Middle chest", preferred: 0x8B2F3C)])
        XCTAssertEqual(first["Obliques"], lime, "the biggest keeps its map colour")
        XCTAssertGreaterThan(ExploreColours.distance(first["Obliques"]!, first["Brachialis"]!), 95)
        let vals = Array(first.values)
        for i in vals.indices { for j in vals.indices where j > i { XCTAssertGreaterThan(ExploreColours.distance(vals[i], vals[j]), 60) } }
        // a muscle that stays keeps its colour, even when a bigger one with the same map colour comes in
        let second = c.assign([(key: "Lats", preferred: first["Brachialis"]!), (key: "Brachialis", preferred: lime)])
        XCTAssertEqual(second["Brachialis"], first["Brachialis"])
        XCTAssertNotEqual(second["Lats"], second["Brachialis"])
    }

    func testExploreTapCentresTheCircle() throws {
        for b in try load() {
            let (rig, index) = makeRig(b)
            let goal = rig.start(yaw: 0, circle: 0.36, fovDegrees: 30)
            // the arm: the camera now turns round the arm, square on to the tapped side
            if let biceps = index["long_head_of_biceps_brachii_l"] {
                let p = biceps.centerVector + Vec3(0, 0, 0.02)
                let (g, auto) = rig.centre(on: p, normal: Vec3(0, 0, 1), group: biceps.group, from: goal, currentYaw: 0.4)
                XCTAssertFalse(auto)
                XCTAssert(g.pivot.x > rig.axis.x + 0.1, "\(b.name): arm pivot \(g.pivot)")
                XCTAssertEqual(g.yaw, 0, accuracy: 1e-4)
                XCTAssertEqual(g.y, p.y, accuracy: 1e-4)
            }
            // the chest: the line stays inside the trunk, behind the point
            if let pec = index["sternocostal_head_of_pectoralis_major_muscle_l"] {
                let (g, auto) = rig.centre(on: pec.centerVector, normal: Vec3(0.1, 0, 1), group: pec.group, from: goal, currentYaw: 0)
                XCTAssertTrue(auto)
                XCTAssert(g.pivot.y < pec.centerVector.z - 0.02, "\(b.name): chest pivot \(g.pivot) not behind the chest")
            }
        }
    }
}
