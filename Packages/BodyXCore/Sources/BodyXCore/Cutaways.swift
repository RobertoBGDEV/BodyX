import Foundation

/// Which skin patches to open so a structure (or an exercise's muscles) shows through the skin.
/// The pack lists, per patch, the anatomical structures lying right under it (tools/anatomy-pipeline/
/// make_skin.py). Deep structures, which no skin touches, also open the patches lying over their
/// extent. Same rules as the web app (web/viewer.js).
public struct CutawayPlanner: Sendable {
    public let patches: [Structure]
    private let byUnder: [String: [String]]
    private let byId: [String: Structure]
    private let targetOf: @Sendable (Structure) -> String?

    /// `targetOf` names the training target whose patch opens over a deep structure; pass
    /// `library.cutawayTarget(for:)` so iOS opens the same patches as the web app. Without it only a
    /// structure's own `target` counts.
    public init(structures: [Structure], targetOf: (@Sendable (Structure) -> String?)? = nil) {
        self.targetOf = targetOf ?? { $0.target }
        patches = structures.filter(\.isSkinPatch)
        var under: [String: [String]] = [:]
        for p in patches { for id in p.under ?? [] { under[id, default: []].append(p.id) } }
        byUnder = under
        byId = Dictionary(structures.map { ($0.id, $0) }, uniquingKeysWith: { a, _ in a })
    }

    public var hasSkin: Bool { !patches.isEmpty }

    public static func mirrorId(of s: Structure) -> String? {
        switch s.side {
        case .l: return String(s.id.dropLast(2)) + "_r"
        case .r: return String(s.id.dropLast(2)) + "_l"
        case .c: return nil
        }
    }

    /// Patches covering `s` (and its other-side twin when `bothSides`).
    public func patches(over s: Structure, bothSides: Bool = false, target: String? = nil) -> Set<String> {
        var out = Set<String>()
        var ids = [s.id]
        if bothSides, let m = Self.mirrorId(of: s) { ids.append(m) }
        for id in ids { out.formUnion(byUnder[id] ?? []) }
        if !out.isEmpty && s.layer <= 1 { return out }
        let sides: Set<Side> = bothSides || s.side == .c ? [.l, .r] : [s.side]
        let box = s.bounds.expanded(by: 0.015)
        for p in patches where sides.contains(p.side) && box.contains(p.centerVector) { out.insert(p.id) }
        if let t = target ?? targetOf(s) {
            for sd in sides { let id = "skin_\(t)_\(sd.rawValue)"; if byId[id] != nil { out.insert(id) } }
        }
        return out
    }

    /// Patches over every structure in `ids` (both sides each), e.g. the movers of an exercise.
    public func patches(overAll ids: [String]) -> Set<String> {
        var out = Set<String>()
        for id in ids { if let s = byId[id] { out.formUnion(patches(over: s, bothSides: true)) } }
        return out
    }
}
