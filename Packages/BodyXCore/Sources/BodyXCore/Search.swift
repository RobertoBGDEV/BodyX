import Foundation

/// Unified search over exercises, training targets, groups and every catalog structure.
public struct SearchResult: Identifiable, Hashable, Sendable {
    public enum Kind: String, Sendable { case exercise, target, group, structure }
    public var id: String { kind.rawValue + ":" + key }
    public var kind: Kind
    public var key: String
    public var title: String
    public var subtitle: String
    public var score: Double
}

public struct SearchIndex: Sendable {
    struct Doc: Sendable {
        var kind: SearchResult.Kind
        var key: String
        var title: String
        var subtitle: String
        var tokens: Set<String>
        var boost: Double
    }

    private let docs: [Doc]

    /// Gym slang → anatomical words.
    public static let synonyms: [String: [String]] = [
        "pecs": ["chest", "pectoralis"], "pec": ["chest", "pectoralis"],
        "delts": ["deltoid", "shoulders"], "delt": ["deltoid", "shoulders"], "shoulder": ["shoulders", "deltoid"],
        "lats": ["latissimus"], "lat": ["latissimus"],
        "traps": ["trapezius"], "trap": ["trapezius"],
        "abs": ["abdominis", "abs"], "six": ["abdominis"], "core": ["abs", "obliques", "transversus"],
        "quads": ["quadriceps", "vastus", "femoris"], "quad": ["quadriceps", "vastus"],
        "hams": ["hamstrings", "biceps", "semitendinosus"], "hamstring": ["hamstrings"],
        "glutes": ["gluteus", "glutes"], "glute": ["gluteus"], "butt": ["gluteus"],
        "bis": ["biceps"], "bicep": ["biceps"], "tris": ["triceps"], "tricep": ["triceps"],
        "calf": ["calves", "gastrocnemius", "soleus"], "calves": ["gastrocnemius", "soleus"],
        "forearm": ["forearms", "brachioradialis"], "neck": ["sternocleidomastoid", "neck"],
        "back": ["lats", "trapezius", "rhomboid", "erector"], "lower": ["erector", "lumborum"],
        "ohp": ["overhead", "press"], "rdl": ["romanian", "deadlift"], "bench": ["bench", "press"],
        "groin": ["adductor", "adductors"], "inner": ["adductor", "adductors"], "tfl": ["tensor", "iliotibial"],
        "itb": ["iliotibial"], "shin": ["tibialis", "shins"], "arch": ["foot", "intrinsics", "short"],
        "foot": ["foot", "feet", "intrinsics"], "kegel": ["pelvic", "floor"], "kegels": ["pelvic", "floor"],
        "psoas": ["psoas", "hip", "flexors"], "piriformis": ["piriformis", "rotators"],
        "breath": ["breathing", "diaphragm"], "breathe": ["breathing", "diaphragm"], "lungs": ["breathing", "diaphragm"],
        "respiratory": ["breathing", "diaphragm"], "imt": ["inspiratory"], "ribs": ["intercostal", "serratus"],
        "swallow": ["hyoid", "throat"], "swallowing": ["hyoid", "throat"], "throat": ["hyoid"],
        "spine": ["erector", "multifidus", "spine"], "posture": ["neck", "spine", "rhomboid"],
        "grip": ["grip", "forearms", "flexors"], "wrist": ["forearms", "flexors", "extensors"],
        "hand": ["hands", "hand"], "fingers": ["hand", "finger", "interossei"], "finger": ["finger", "hand"],
        "thumb": ["thumb", "pinch"], "pinch": ["pinch", "thumb"], "pronation": ["pronation", "rotators"],
        "supination": ["supination", "rotators"], "pronator": ["pronator", "rotators"], "supinator": ["supinator", "rotators"],
        "cuff": ["rotator", "cuff"]
    ]

    public init(catalog: AnatomyCatalog?, library: ContentLibrary?) {
        var d: [Doc] = []
        if let library {
            for e in library.exercises {
                let words = [e.name, e.aliases.joined(separator: " "), e.equipment.joined(separator: " "), e.pattern, e.movement ?? "",
                             e.muscles.compactMap { library.targetsById[$0.target] }.map { $0.name + " " + ($0.aka ?? "") }.joined(separator: " ")]
                d.append(Doc(kind: .exercise, key: e.id, title: e.name, subtitle: e.equipmentLabel,
                             tokens: SearchIndex.tokens(words.joined(separator: " ")), boost: e.lab != nil ? 1.25 : 1.1))
            }
            for t in library.targets {
                d.append(Doc(kind: .target, key: t.id, title: t.name, subtitle: t.anatomical,
                             tokens: SearchIndex.tokens([t.name, t.aka ?? "", t.anatomical, t.group].joined(separator: " ")), boost: 1.2))
            }
        }
        for g in BodyGroup.all where g.trainable {
            d.append(Doc(kind: .group, key: g.id, title: g.name, subtitle: g.blurb,
                         tokens: SearchIndex.tokens(g.name + " " + g.id), boost: 1.3))
        }
        if let catalog {
            var seen = Set<String>()
            for s in catalog.structures where s.isSelectable && !seen.contains(s.base) {
                seen.insert(s.base)
                // the everyday name leads ("Side shoulder"); the anatomical name still finds it
                let info = library?.muscle(forBase: s.base)
                d.append(Doc(kind: .structure, key: s.id, title: info?.name ?? s.name, subtitle: BodyGroup.named(s.group).name,
                             tokens: SearchIndex.tokens(s.base + " " + (info?.name ?? "")), boost: s.layer == 1 ? 1.0 : 0.85))
            }
        }
        docs = d
    }

    public static func tokens(_ s: String) -> Set<String> {
        let folded = s.folding(options: [.diacriticInsensitive, .caseInsensitive], locale: nil)
        let parts = folded.split(whereSeparator: { !$0.isLetter && !$0.isNumber }).map(String.init)
        var out = Set<String>()
        for p in parts where p.count > 1 {
            out.insert(p)
            if p.hasSuffix("s") && p.count > 3 { out.insert(String(p.dropLast())) }
        }
        return out
    }

    public func search(_ query: String, limit: Int = 30) -> [SearchResult] {
        var q = SearchIndex.tokens(query)
        for t in q { for s in SearchIndex.synonyms[t] ?? [] { q.formUnion(SearchIndex.tokens(s)) } }
        guard !q.isEmpty else { return [] }
        var results: [SearchResult] = []
        for doc in docs {
            var score = 0.0
            for t in q {
                if doc.tokens.contains(t) { score += 1 }
                else if t.count >= 3, doc.tokens.contains(where: { $0.hasPrefix(t) }) { score += 0.6 }
            }
            guard score > 0 else { continue }
            if doc.title.lowercased().hasPrefix(query.lowercased()) { score += 1 }
            results.append(SearchResult(kind: doc.kind, key: doc.key, title: doc.title, subtitle: doc.subtitle, score: score * doc.boost))
        }
        return Array(results.sorted { $0.score != $1.score ? $0.score > $1.score : $0.title < $1.title }.prefix(limit))
    }
}
