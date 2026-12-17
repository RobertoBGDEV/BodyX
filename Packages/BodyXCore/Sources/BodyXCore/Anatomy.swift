import Foundation

public enum Tissue: String, Codable, Sendable, CaseIterable {
    case muscle, connective, bone, eye, skin
}

public enum Side: String, Codable, Sendable {
    case l, r, c

    public var label: String {
        switch self {
        case .l: return "Left"
        case .r: return "Right"
        case .c: return ""
        }
    }
}

/// One anatomical structure in the sculpture (catalog.json → structures[]).
public struct Structure: Codable, Identifiable, Hashable, Sendable {
    public var id: String
    public var name: String
    public var base: String
    public var side: Side
    public var tissue: Tissue
    public var group: String
    public var layer: Int
    public var exposure: Double
    public var function: String?
    public var center: [Float]
    public var radius: Float
    public var min: [Float]
    public var max: [Float]
    public var triangles: Int
    /// Skin patches: the training target whose muscles they cover, and the structures right under them.
    public var target: String?
    public var under: [String]?
    /// Muscles: share of the outer surface that other muscles cover, and those muscles (annotate_cover.py).
    /// Named as in the JSON; optional, so older packs still decode.
    public var covered: Double?
    public var covered_by: [String]?
    /// Clay athlete: the muscle map's chart colours ("#rrggbb", clay_pack.py): the muscle's own (both sides share
    /// it, muscles that touch never do) and its training group's. Optional, so other packs still decode.
    public var mapColor: String?
    public var groupColor: String?

    /// A chart colour as 0xRRGGBB (nil if absent or malformed).
    public static func hexValue(_ s: String?) -> UInt32? {
        guard let s, s.count == 7, s.first == "#" else { return nil }
        return UInt32(s.dropFirst(), radix: 16)
    }

    /// What steps aside when this structure is selected: the muscles lying over a mostly covered one
    /// (the medial head of the triceps under the long and lateral heads), so the user sees what they chose.
    public var stepAside: Set<String> { (covered ?? 0) >= 0.4 ? Set(covered_by ?? []) : [] }

    public var centerVector: Vec3 { Vec3(center[0], center[1], center[2]) }
    /// A removable piece of the body skin (one per training target and side, see make_skin.py).
    public var isSkinPatch: Bool { tissue == .skin && id.hasPrefix("skin_") }
    public var bounds: AABB { AABB(min: Vec3(min[0], min[1], min[2]), max: Vec3(max[0], max[1], max[2])) }
    public var isSelectable: Bool { tissue == .muscle || tissue == .connective }
    /// Name with side, e.g. "Gluteus maximus · Left"
    public var fullName: String { side == .c ? name : "\(name) · \(side.label)" }
    /// Back-facing structures should be approached from behind.
    public var facesBack: Bool { (center[2]) < -0.02 }
}

public struct AnatomyCatalog: Codable, Sendable {
    public var source: String
    public var attribution: [String]
    public var structures: [Structure]
    public var definitions: [String: String]

    public init(source: String, attribution: [String], structures: [Structure], definitions: [String: String]) {
        self.source = source
        self.attribution = attribution
        self.structures = structures
        self.definitions = definitions
    }

    public static func load(_ data: Data) throws -> AnatomyCatalog {
        try JSONDecoder().decode(AnatomyCatalog.self, from: data)
    }

    public func structure(_ id: String) -> Structure? { index[id] }

    public func structures(inGroup group: String) -> [Structure] {
        structures.filter { $0.group == group }
    }

    public func structures(withBases bases: Set<String>) -> [Structure] {
        structures.filter { bases.contains($0.base) }
    }

    public func definition(for structure: Structure) -> String? {
        definitions[structure.base] ?? definitions[structure.base.trimmingCharacters(in: CharacterSet(charactersIn: "()"))]
    }

    public var deepestLayer: Int { structures.map(\.layer).max() ?? 1 }

    private var index: [String: Structure] {
        // Built lazily per call site; catalogs are small (≈1k entries) so a dictionary build is cheap,
        // but callers that look up often should use `StructureIndex`.
        Dictionary(structures.map { ($0.id, $0) }, uniquingKeysWith: { a, _ in a })
    }
}

/// Fast id → structure lookup for hot paths (picking, painting).
public struct StructureIndex: Sendable {
    public let byId: [String: Structure]
    public let byGroup: [String: [Structure]]
    public let byBase: [String: [Structure]]

    public init(_ catalog: AnatomyCatalog) {
        byId = Dictionary(catalog.structures.map { ($0.id, $0) }, uniquingKeysWith: { a, _ in a })
        byGroup = Dictionary(grouping: catalog.structures, by: \.group)
        byBase = Dictionary(grouping: catalog.structures, by: \.base)
    }

    public subscript(id: String) -> Structure? { byId[id] }
}

/// User-facing muscle groups (the ids used in catalog.json `group`).
public struct BodyGroup: Identifiable, Hashable, Sendable {
    public enum Region: String, Sendable { case front, back, both }

    public let id: String
    public let name: String
    public let region: Region
    public let trainable: Bool
    public let blurb: String

    public static let all: [BodyGroup] = [
        .init(id: "chest", name: "Chest", region: .front, trainable: true, blurb: "Pushes the arms forward and brings them across the body."),
        .init(id: "shoulders", name: "Shoulders", region: .both, trainable: true, blurb: "The front, side and rear of the shoulder lift the arm forward, out to the side and back."),
        .init(id: "biceps", name: "Biceps", region: .front, trainable: true, blurb: "Bend the elbow and turn the palm up."),
        .init(id: "triceps", name: "Triceps", region: .back, trainable: true, blurb: "Straighten the elbow; the long part also pulls the arm down."),
        .init(id: "forearms", name: "Forearms", region: .both, trainable: true, blurb: "Grip, and control the wrist and fingers."),
        .init(id: "abs", name: "Abs", region: .front, trainable: true, blurb: "Curl the trunk and brace the belly."),
        .init(id: "obliques", name: "Obliques", region: .front, trainable: true, blurb: "The sides of the waist: twist and bend the trunk, and stop it twisting."),
        .init(id: "serratus", name: "Side of the ribs", region: .front, trainable: true, blurb: "Wraps around the ribs and swings the shoulder blade so the arm can go overhead."),
        .init(id: "traps", name: "Traps", region: .back, trainable: true, blurb: "Shrug, squeeze and tip the shoulder blades."),
        .init(id: "lats", name: "Lats", region: .back, trainable: true, blurb: "Pull the arms down and back: the widest muscles of the back."),
        .init(id: "upper_back", name: "Upper back", region: .back, trainable: true, blurb: "Hold the shoulder blades back and help you pull."),
        .init(id: "rotator_cuff", name: "Rotator cuff", region: .back, trainable: true, blurb: "Four small muscles that keep the shoulder joint centred and turn the arm."),
        .init(id: "lower_back", name: "Lower back", region: .back, trainable: true, blurb: "Keep the spine straight when you lift and bend."),
        .init(id: "glutes", name: "Glutes", region: .back, trainable: true, blurb: "Push the hips forward, lift the leg out to the side and turn it out."),
        .init(id: "deep_hip", name: "Deep hip muscles", region: .back, trainable: true, blurb: "Small muscles under the glutes that turn the leg out and steady the hip."),
        .init(id: "hip_flexors", name: "Hip flexors", region: .front, trainable: true, blurb: "Lift the knee toward the chest."),
        .init(id: "quads", name: "Quads", region: .front, trainable: true, blurb: "Straighten the knee; the middle quad also helps lift the leg."),
        .init(id: "hamstrings", name: "Hamstrings", region: .back, trainable: true, blurb: "Bend the knee and swing the leg back."),
        .init(id: "adductors", name: "Inner thighs", region: .front, trainable: true, blurb: "Pull the legs together and steady the pelvis."),
        .init(id: "calves", name: "Calves", region: .back, trainable: true, blurb: "Push you up onto your toes; the lower calf works most with the knee bent."),
        .init(id: "shins", name: "Shins", region: .front, trainable: true, blurb: "Lift the front of the foot and steady the ankle."),
        .init(id: "neck", name: "Neck", region: .both, trainable: true, blurb: "Move and hold up the head."),
        .init(id: "deep_core", name: "Deep core", region: .both, trainable: true, blurb: "Brace the trunk from the inside, like a corset."),
        .init(id: "breathing", name: "Breathing muscles", region: .both, trainable: true, blurb: "Move the ribs to breathe; a breathing trainer can strengthen them."),
        .init(id: "jaw", name: "Jaw", region: .front, trainable: false, blurb: "Close the jaw and chew."),
        .init(id: "head", name: "Head & face", region: .front, trainable: false, blurb: "Facial expression, eye, tongue and throat muscles."),
        .init(id: "hands", name: "Hands", region: .both, trainable: true, blurb: "The small muscles of the thumb and fingers that shape your grip and pinch."),
        .init(id: "feet", name: "Feet", region: .both, trainable: true, blurb: "Small muscles of the foot that shape the arch and move the toes."),
        .init(id: "pelvic_floor", name: "Pelvic floor", region: .both, trainable: true, blurb: "Hold up the pelvic organs and control the bladder and bowel."),
        .init(id: "bone", name: "Skeleton", region: .both, trainable: false, blurb: "Bones and cartilage."),
        .init(id: "eye", name: "Eyes", region: .front, trainable: false, blurb: "Eyeballs.")
    ]

    public static let byId: [String: BodyGroup] = Dictionary(all.map { ($0.id, $0) }, uniquingKeysWith: { a, _ in a })

    public static func named(_ id: String) -> BodyGroup {
        byId[id] ?? BodyGroup(id: id, name: id.replacingOccurrences(of: "_", with: " ").capitalized, region: .both, trainable: false, blurb: "")
    }

    public init(id: String, name: String, region: Region, trainable: Bool, blurb: String) {
        self.id = id
        self.name = name
        self.region = region
        self.trainable = trainable
        self.blurb = blurb
    }
}
