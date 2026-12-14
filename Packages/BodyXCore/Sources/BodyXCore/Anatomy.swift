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
        .init(id: "chest", name: "Chest", region: .front, trainable: true, blurb: "Pushes the arm forward and draws it across the body."),
        .init(id: "shoulders", name: "Shoulders", region: .both, trainable: true, blurb: "Three deltoid heads lift the arm forward, out to the side and back."),
        .init(id: "biceps", name: "Biceps", region: .front, trainable: true, blurb: "Bend the elbow; the biceps also turns the palm up."),
        .init(id: "triceps", name: "Triceps", region: .back, trainable: true, blurb: "Straighten the elbow; the long head also extends the shoulder."),
        .init(id: "forearms", name: "Forearms", region: .both, trainable: true, blurb: "Grip, wrist and finger control."),
        .init(id: "abs", name: "Abs", region: .front, trainable: true, blurb: "Flex the trunk and brace the spine."),
        .init(id: "obliques", name: "Obliques", region: .front, trainable: true, blurb: "Rotate and side-bend the trunk; brace against twisting."),
        .init(id: "serratus", name: "Serratus", region: .front, trainable: true, blurb: "Wraps the ribs and rotates the shoulder blade so the arm can go overhead."),
        .init(id: "traps", name: "Traps", region: .back, trainable: true, blurb: "Lift, retract and upwardly rotate the shoulder blades."),
        .init(id: "lats", name: "Lats", region: .back, trainable: true, blurb: "Pull the arm down and back; the widest muscle of the back."),
        .init(id: "upper_back", name: "Upper back", region: .back, trainable: true, blurb: "Rhomboids and teres major hold and pull the shoulder blades."),
        .init(id: "rotator_cuff", name: "Rotator cuff", region: .back, trainable: true, blurb: "Four small muscles that centre and rotate the shoulder joint."),
        .init(id: "lower_back", name: "Lower back", region: .back, trainable: true, blurb: "Erector spinae and deep spinal muscles keep the spine extended."),
        .init(id: "glutes", name: "Glutes", region: .back, trainable: true, blurb: "Extend, abduct and rotate the hip."),
        .init(id: "deep_hip", name: "Deep hip rotators", region: .back, trainable: true, blurb: "Small rotators under the glutes that stabilise the hip."),
        .init(id: "hip_flexors", name: "Hip flexors", region: .front, trainable: true, blurb: "Lift the thigh toward the trunk."),
        .init(id: "quads", name: "Quads", region: .front, trainable: true, blurb: "Straighten the knee; rectus femoris also flexes the hip."),
        .init(id: "hamstrings", name: "Hamstrings", region: .back, trainable: true, blurb: "Bend the knee and extend the hip."),
        .init(id: "adductors", name: "Adductors", region: .front, trainable: true, blurb: "Draw the thigh toward the midline and stabilise the pelvis."),
        .init(id: "calves", name: "Calves", region: .back, trainable: true, blurb: "Point the foot; soleus works most with a bent knee."),
        .init(id: "shins", name: "Shins", region: .front, trainable: true, blurb: "Lift the foot and control the ankle."),
        .init(id: "neck", name: "Neck", region: .both, trainable: true, blurb: "Move and stabilise the head."),
        .init(id: "deep_core", name: "Deep core", region: .both, trainable: true, blurb: "Transversus abdominis and quadratus lumborum brace the trunk."),
        .init(id: "breathing", name: "Breathing muscles", region: .both, trainable: true, blurb: "Diaphragm and intercostals move the ribs to breathe; a breathing trainer loads them."),
        .init(id: "jaw", name: "Jaw", region: .front, trainable: false, blurb: "Chewing muscles that close and grind the jaw."),
        .init(id: "head", name: "Head & face", region: .front, trainable: false, blurb: "Facial expression, eye, tongue and throat muscles."),
        .init(id: "hands", name: "Hands", region: .both, trainable: true, blurb: "Thumb-pad and finger muscles that shape the grip and the pinch."),
        .init(id: "feet", name: "Feet", region: .both, trainable: true, blurb: "Small muscles of the sole and instep that shape the arch and move the toes."),
        .init(id: "pelvic_floor", name: "Pelvic floor", region: .both, trainable: true, blurb: "Support the pelvic organs and control continence."),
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
