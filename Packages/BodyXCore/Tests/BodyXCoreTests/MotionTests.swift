import Foundation
import XCTest
@testable import BodyXCore

/// The movements the bodies perform (tools/motion), through the code the iOS app runs on. web/motion.test.mjs checks the
/// same files for the web atlas.
final class MotionTests: XCTestCase {
    private static let root = URL(fileURLWithPath: #filePath).deletingLastPathComponent().deletingLastPathComponent()
        .deletingLastPathComponent().deletingLastPathComponent().deletingLastPathComponent()
    private static let bodies = [("ClayStudio", "clay"), ("ClayFit", "clay_fit"), ("ClayFitWoman", "clay_woman")]

    private func file(_ path: String) throws -> Data {
        let url = Self.root.appendingPathComponent(path)
        guard FileManager.default.fileExists(atPath: url.path) else { throw XCTSkip("\(path) is not here") }
        return try Data(contentsOf: url)
    }
    private func length(_ pose: [MotionPlace], _ pack: MotionPack, _ a: String, _ b: String) -> Float {
        vlength(pose[pack.bones.firstIndex(of: a)!].place - pose[pack.bones.firstIndex(of: b)!].place)
    }

    func testEveryExerciseHasItsMovement() throws {
        let library = try ContentLibrary.load(file("Content/content.json"))
        let kit = Set(try BXMDecoder.decode(file("Assets/Motion/props.bxm")).meshes.map(\.id))
        for (folder, name) in Self.bodies {
            let pack = try MotionPack(file("Assets/\(folder)/motion_\(name).bin"))
            XCTAssertEqual(Set(pack.moves.keys), Set(library.exercises.map(\.id)))
            for (id, m) in pack.moves { XCTAssertTrue(Set(m.props).isSubset(of: kit), "\(folder) \(id)") }
        }
    }

    func testMovementsHoldTogether() throws {
        let limbs = ["_l", "_r"].flatMap { s in [("arm", "fore"), ("fore", "hand"), ("thigh", "shin"), ("shin", "foot")].map { ($0.0 + s, $0.1 + s) } }
        for (folder, name) in Self.bodies {
            let pack = try MotionPack(file("Assets/\(folder)/motion_\(name).bin"))
            for (id, m) in pack.moves {
                var player = MotionPlayer(pack: pack)
                XCTAssertTrue(player.perform(id))
                for (k, dt) in [0, 0.4, 0.5, 0.6].enumerated() {
                    player.step(Float(dt), at: 0.1 + 0.2 * Double(k))
                    for (a, b) in limbs {
                        XCTAssertEqual(length(player.pose, pack, a, b), length(pack.standing, pack, a, b), accuracy: 0.012, "\(folder) \(id) \(a) at \(player.arrived)")
                    }
                }
                XCTAssertEqual(player.arrived, 1)
                XCTAssertEqual(player.kitShown, 1)
                XCTAssertEqual(player.kit.count, m.props.count)
                if m.loop > 0 {
                    for (a, b) in zip(pack.pose(m, at: 0).body, pack.pose(m, at: 1).body) { XCTAssertLessThan(vlength(a.place - b.place), 0.002, id) }
                }
            }
        }
    }

    func testStandingStaysAndComesBack() throws {
        let pack = try MotionPack(file("Assets/ClayFitWoman/motion_clay_woman.bin"))
        var player = MotionPlayer(pack: pack)
        XCTAssertTrue(player.resting)
        XCTAssertFalse(player.perform(nil))
        XCTAssertFalse(player.perform("no-such-exercise"))
        XCTAssertTrue(player.perform("back-squat"))
        player.step(2, at: 0)
        let low = player.pose[0].place.y
        XCTAssertLessThan(low, pack.standing[0].place.y - 0.2)
        XCTAssertTrue(player.perform(nil))
        player.step(0.001, at: 0)
        XCTAssertEqual(player.pose[0].place.y, low, accuracy: 0.001)       // it leaves from where it is
        player.step(2, at: 0)
        XCTAssertTrue(player.resting)
        XCTAssertEqual(player.pose, pack.standing)
    }

    func testLooseAndFastenedAgain() throws {
        let pack = try MotionPack(file("Assets/ClayStudio/motion_clay.bin")), m = pack.moves["back-squat"]!
        let pose = pack.pose(m, at: 0.7).body, again = pack.fasten(pack.loosen(pose)), x = Vec3(0.1, 0.5, 0.05)
        for i in pose.indices { XCTAssertLessThan(vlength(pack.moved(x, bone: i, pose) - pack.moved(x, bone: i, again)), 1e-4) }
    }

    /// The weights belong to the app's body pack, and a tap finds the moved muscle.
    func testSkinAndPicking() throws {
        for (folder, name) in Self.bodies {
            let body = try BXMDecoder.decode(file("Assets/\(folder)/body_\(name).bxm")), skin = MotionSkin(try file("Assets/\(folder)/skin_\(name).bin"))
            let pack = try MotionPack(file("Assets/\(folder)/motion_\(name).bin"))
            XCTAssertEqual(skin.count, body.meshes.reduce(0) { $0 + $1.positions.count })
            for v in stride(from: 0, to: skin.count, by: 97) { XCTAssertEqual((0..<4).reduce(0) { $0 + skin.weight(v, $1) }, 1, accuracy: 1e-5) }
            // each mesh's own few bones say the same as the whole list
            var start = 0
            for m in body.meshes.prefix(60) {
                let j = skin.joints(of: start..<(start + m.positions.count))
                XCTAssertEqual(j.follows.count, m.positions.count * j.each)
                for v in stride(from: 0, to: m.positions.count, by: 53) {
                    var want: [Int: Float] = [:], got: [Int: Float] = [:]
                    for k in 0..<4 where skin.weight(start + v, k) > 0 { want[skin.bone(start + v, k), default: 0] += skin.weight(start + v, k) }
                    for f in j.follows[(v * j.each)..<((v + 1) * j.each)] where f.weight > 0 { got[j.bones[f.joint], default: 0] += f.weight }
                    XCTAssertEqual(want, got, m.id)
                }
                start += m.positions.count
            }
            XCTAssertNotNil(BodyMotion(motion: try file("Assets/\(folder)/motion_\(name).bin"), skin: Data(skin.bytes), props: try file("Assets/Motion/props.bxm"), body: body))
            XCTAssertNil(BodyMotion(motion: try file("Assets/\(folder)/motion_\(name).bin"), skin: Data(skin.bytes.dropLast(8)), props: try file("Assets/Motion/props.bxm"), body: body))
            // the outer quad of a deep squat, tapped from the front
            let pose = pack.pose(pack.moves["back-squat"]!, at: 0).body
            let posed = PosedPicker(meshes: body.meshes, skin: skin, pack: pack, pose: pose)
            let i = body.meshes.firstIndex { $0.id == "vastus_lateralis_muscle_l" }!
            let first = body.meshes[..<i].reduce(0) { $0 + $1.positions.count }
            let points = skin.moved(body.meshes[i].positions, from: first, pack: pack, pose: pose)
            let front = points.max { $0.z < $1.z }!
            let hit = posed.pick(origin: front + Vec3(0, 0, 2), direction: Vec3(0, 0, -1)) { _, id in !id.isEmpty }
            XCTAssertNotNil(hit)
            XCTAssertEqual(hit!.point.z, front.z, accuracy: 0.03, folder)
            XCTAssertNil(posed.pick(origin: Vec3(0, 1.6, 2), direction: Vec3(0, 0, -1)) { _, _ in true }, "\(folder): the head has gone down")
        }
    }

    func testCameraHoldsTheMovement() throws {
        let pack = try MotionPack(file("Assets/ClayStudio/motion_clay.bin"))
        for (id, m) in pack.moves {
            let phone = m.camera(fovDegrees: 30, aspect: 0.5, free: 0.6), wide = m.camera(fovDegrees: 30, aspect: 1.2)
            XCTAssertGreaterThanOrEqual(phone.distance, wide.distance, id)
            let k = tan(Float.pi / 12)
            XCTAssertGreaterThan(wide.distance * k, m.half[1], id)
            XCTAssertGreaterThan(wide.distance * k * 1.2, m.half[0], id)
        }
    }
}
