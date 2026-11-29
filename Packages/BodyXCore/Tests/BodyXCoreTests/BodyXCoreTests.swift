import XCTest
@testable import BodyXCore

final class BXMTests: XCTestCase {
    /// Builds a one-triangle pack in memory using the same layout as build_model.py.
    func makePack() -> Data {
        var blob = Data()
        func align() { while blob.count % 4 != 0 { blob.append(0) } }
        func u16(_ v: UInt16) { var x = v.littleEndian; blob.append(Data(bytes: &x, count: 2)) }
        func i16(_ v: Int16) { var x = v.littleEndian; blob.append(Data(bytes: &x, count: 2)) }

        align(); let pos = blob.count
        for p: [UInt16] in [[0, 0, 0], [65535, 0, 0], [0, 65535, 0]] { p.forEach(u16) }
        align(); let nrm = blob.count
        for _ in 0..<3 { i16(0); i16(0) }                 // +Z
        align(); let uvs = blob.count
        for h: [UInt16] in [[0x0000, 0x0000], [0x3C00, 0x0000], [0x0000, 0x3C00]] { h.forEach(u16) } // 0 / 1.0
        align(); let tan = blob.count
        for _ in 0..<3 { i16(32767); i16(0); i16(1) }     // +X, right handed
        align(); let idx = blob.count
        [0, 1, 2].forEach { u16(UInt16($0)) }

        let header = """
        {"format":"BXM","version":1,"bounds":{"min":[0,0,0],"max":[2,4,0]},"meshes":[{"id":"test_muscle_l","vertexCount":3,"indexCount":3,"index32":false,"positions":\(pos),"normals":\(nrm),"uvs":\(uvs),"tangents":\(tan),"indices":\(idx),"submeshes":[{"material":"muscle","start":0,"count":3}]}]}
        """
        var h = Data(header.utf8)
        while (8 + h.count) % 4 != 0 { h.append(0x20) }
        var out = Data("BXM1".utf8)
        var len = UInt32(h.count).littleEndian
        out.append(Data(bytes: &len, count: 4))
        out.append(h)
        out.append(blob)
        return out
    }

    func testDecodesPositionsNormalsUVs() throws {
        let pack = try BXMDecoder.decode(makePack())
        XCTAssertEqual(pack.meshes.count, 1)
        let m = pack.meshes[0]
        XCTAssertEqual(m.id, "test_muscle_l")
        XCTAssertEqual(m.positions[1].x, 2, accuracy: 1e-4)
        XCTAssertEqual(m.positions[2].y, 4, accuracy: 1e-4)
        XCTAssertEqual(m.normals[0].z, 1, accuracy: 1e-4)
        XCTAssertEqual(m.uvs[1].x, 1, accuracy: 1e-4)
        XCTAssertEqual(m.tangents[0].x, 1, accuracy: 1e-3)
        XCTAssertEqual(m.indices, [0, 1, 2])
        XCTAssertEqual(m.submeshes.first?.material, "muscle")
    }

    func testRejectsBadMagic() {
        XCTAssertThrowsError(try BXMDecoder.decode(Data("NOPE0000".utf8)))
    }

    func testHalfFloat() {
        XCTAssertEqual(BXMDecoder.halfToFloat(0x3C00), 1)
        XCTAssertEqual(BXMDecoder.halfToFloat(0xC000), -2)
        XCTAssertEqual(BXMDecoder.halfToFloat(0x3800), 0.5)
        XCTAssertEqual(BXMDecoder.halfToFloat(0x0000), 0)
    }

    func testPickerHitsTriangle() throws {
        let pack = try BXMDecoder.decode(makePack())
        let picker = MeshPicker(meshes: pack.meshes)
        let hit = picker.pick(origin: Vec3(0.4, 0.4, 5), direction: Vec3(0, 0, -1)) { _, _ in true }
        XCTAssertEqual(hit?.id, "test_muscle_l")
        XCTAssertEqual(hit?.distance ?? 0, 5, accuracy: 1e-4)
        let miss = picker.pick(origin: Vec3(3, 3, 5), direction: Vec3(0, 0, -1)) { _, _ in true }
        XCTAssertNil(miss)
        let hidden = picker.pick(origin: Vec3(0.4, 0.4, 5), direction: Vec3(0, 0, -1)) { _, _ in false }
        XCTAssertNil(hidden)
    }
}

final class OrbitTests: XCTestCase {
    func testLerpTakesShortestYawPath() {
        let a = OrbitState(target: .zero, yaw: 3.0, pitch: 0, distance: 1)
        let b = OrbitState(target: .zero, yaw: -3.0, pitch: 0, distance: 1)
        let mid = OrbitState.lerp(a, b, 0.5)
        XCTAssertGreaterThan(abs(mid.yaw), 3.0)
    }

    func testFocusLooksFromNormalSide() {
        let back = OrbitState.focus(on: Vec3(0, 1.2, -0.1), radius: 0.1, normal: Vec3(0, 0, -1))
        XCTAssertLessThan(back.eye.z, -0.1)
        XCTAssertGreaterThan(back.distance, 0.2)
    }
}

final class ContentTests: XCTestCase {
    func library() -> ContentLibrary {
        let targets = [
            TrainingTarget(id: "delt_side", name: "Side delt", anatomical: "Acromial part", group: "shoulders", bases: ["Acromial part of deltoid muscle"], note: nil),
            TrainingTarget(id: "delt_front", name: "Front delt", anatomical: "Clavicular part", group: "shoulders", bases: ["Clavicular part of deltoid muscle"], note: nil),
            TrainingTarget(id: "triceps_short", name: "Triceps", anatomical: "Lateral head", group: "triceps", bases: ["Lateral head of triceps brachii"], note: nil)
        ]
        let ohp = Exercise(id: "ohp", name: "Overhead Press", aliases: ["ohp"], equipment: ["barbell"], pattern: "vertical_push",
                           mechanic: "compound", level: "intermediate",
                           muscles: [.init(target: "delt_front", role: .primary), .init(target: "delt_side", role: .primary), .init(target: "triceps_short", role: .secondary)],
                           cues: [], summary: "", lab: "ohp-lab")
        let raise = Exercise(id: "raise", name: "Lateral Raise", aliases: [], equipment: ["dumbbells"], pattern: "abduction",
                             mechanic: "isolation", level: "beginner",
                             muscles: [.init(target: "delt_side", role: .primary), .init(target: "delt_front", role: .secondary)],
                             cues: [], summary: "", lab: nil)
        let lab = ExerciseLab(id: "ohp-lab", axisLabel: "Shoulder elevation", unit: "°",
                              phases: [LabPhase(id: "a", name: "A", start: 0, end: 90, focus: 45, caption: "", notes: []),
                                       LabPhase(id: "b", name: "B", start: 90, end: 180, focus: 135, caption: "", notes: [])],
                              activation: Activation(x: [0, 90, 180], series: [ActivationSeries(target: "delt_side", values: [10, 50, 90])], method: "synthesised", confidence: "moderate"),
                              share: [], shareConfidence: "low", evidence: Evidence(grade: "B", studies: [], summary: ""))
        return ContentLibrary(bundle: ContentBundle(version: 1, targets: targets, exercises: [ohp, raise], labs: [lab], studies: []))
    }

    func testRankingPutsPrimaryAndLabFirst() {
        let ranked = library().exercises(forTargets: ["delt_side"])
        XCTAssertEqual(ranked.first?.exercise.id, "ohp")
        XCTAssertEqual(ranked.first?.role, .primary)
    }

    func testActivationInterpolation() {
        let lab = library().labsById["ohp-lab"]!
        XCTAssertEqual(lab.activation.value(target: "delt_side", at: 90) ?? 0, 50, accuracy: 0.01)
        let mid = lab.activation.value(target: "delt_side", at: 45) ?? 0
        XCTAssertGreaterThan(mid, 10)
        XCTAssertLessThan(mid, 50)
        XCTAssertEqual(lab.phase(at: 120)?.id, "b")
    }

    func testWeeklySetsAndInsights() {
        let lib = library()
        let now = Date()
        let session = LoggedSession(date: now.addingTimeInterval(-3600), exercises: [
            LoggedExercise(exerciseId: "ohp", sets: Array(repeating: LoggedSet(weight: 40, reps: 8), count: 4)),
            LoggedExercise(exerciseId: "raise", sets: [LoggedSet(weight: 8, reps: 15), LoggedSet(weight: 8, reps: 15, completed: false)])
        ])
        let byTarget = TrainingAnalytics.setsByTarget(sessions: [session], library: lib, now: now)
        XCTAssertEqual(byTarget["delt_side"] ?? 0, 5, accuracy: 1e-9)   // 4 primary + 1 primary
        XCTAssertEqual(byTarget["triceps_short"] ?? 0, 2, accuracy: 1e-9) // 4 × 0.5
        let byGroup = TrainingAnalytics.setsByGroup(sessions: [session], library: lib, now: now)
        XCTAssertEqual(byGroup["shoulders"] ?? 0, 5, accuracy: 1e-9)     // counted once per set
        let recovery = TrainingAnalytics.recovery(sessions: [session], library: lib, now: now)
        XCTAssertLessThan(recovery["shoulders"] ?? 1, 1)
        XCTAssertEqual(recovery["calves"] ?? 0, 1, accuracy: 1e-9)
    }

    func testSearchUnderstandsSlang() {
        let index = SearchIndex(catalog: nil, library: library())
        XCTAssertEqual(index.search("ohp").first?.key, "ohp")
        XCTAssertTrue(index.search("delts").contains { $0.kind == .group && $0.key == "shoulders" })
    }
}
