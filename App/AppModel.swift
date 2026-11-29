import SwiftUI
import UIKit
import BodyXCore

/// App-wide state: loaded content, the shared sculpture and the current selection.
@MainActor
final class AppModel: ObservableObject {
    let sculpture = SculptureController()

    @Published private(set) var catalog: AnatomyCatalog?
    @Published private(set) var library: ContentLibrary?
    @Published private(set) var searchIndex: SearchIndex?
    @Published private(set) var loadError: String?

    /// Currently selected structure id on the atlas.
    @Published var selectedId: String?
    @Published var tab: AppTab = .atlas

    private(set) var structureIndex: StructureIndex?

    enum AppTab: Hashable { case atlas, library, train, progress, ask }

    /// Which sculpture is shown: the sculpted athlete (default) or the full anatomical écorché.
    enum ModelVariant: String, CaseIterable, Identifiable {
        case athlete, anatomical
        var id: String { rawValue }
        var title: String { self == .athlete ? "Sculpted athlete" : "Anatomical" }
        var subtitle: String { self == .athlete ? "Realistic head, stronger build" : "Every structure, skull and face muscles" }
        var bxm: String { self == .athlete ? "body_athlete" : "body" }
        var catalogName: String { self == .athlete ? "catalog_athlete" : "catalog" }
    }

    @Published private(set) var variant: ModelVariant =
        ModelVariant(rawValue: UserDefaults.standard.string(forKey: "modelVariant") ?? "") ?? .athlete

    func switchModel(to v: ModelVariant) async {
        guard v != variant else { return }
        variant = v
        UserDefaults.standard.set(v.rawValue, forKey: "modelVariant")
        selectedId = nil
        sculpture.unload()
        catalog = nil
        await load()
        sculpture.resetView()
    }

    func load() async {
        guard catalog == nil else { return }
        do {
            let bundle = Bundle.main
            guard let catURL = bundle.url(forResource: variant.catalogName, withExtension: "json"),
                  let bxmURL = bundle.url(forResource: variant.bxm, withExtension: "bxm"),
                  let contentURL = bundle.url(forResource: "content", withExtension: "json") else {
                throw NSError(domain: "BodyX", code: 1, userInfo: [NSLocalizedDescriptionKey: "Missing bundled anatomy or content files."])
            }
            let library: ContentLibrary
            if let existing = self.library {
                library = existing
            } else {
                library = try ContentLibrary.load(Data(contentsOf: contentURL))
                self.library = library
            }
            let (catalog, pack) = try await Task.detached(priority: .userInitiated) {
                let catalog = try AnatomyCatalog.load(Data(contentsOf: catURL))
                let pack = try BXMDecoder.decode(Data(contentsOf: bxmURL))
                return (catalog, pack)
            }.value
            self.catalog = catalog
            self.structureIndex = StructureIndex(catalog)
            self.searchIndex = SearchIndex(catalog: catalog, library: library)
            await sculpture.load(pack: pack, catalog: catalog)
        } catch {
            loadError = error.localizedDescription
            sculpture.reportLoadError(error.localizedDescription)
        }
    }

    // MARK: - Lookups

    func structure(_ id: String?) -> Structure? { id.flatMap { structureIndex?[$0] } }

    /// Every structure id belonging to a training target (both sides).
    func structureIds(forTarget target: String) -> [String] {
        guard let t = library?.targetsById[target], let idx = structureIndex else { return [] }
        return t.bases.flatMap { idx.byBase[$0] ?? [] }.map(\.id)
    }

    func structureIds(forGroup group: String) -> [String] {
        (structureIndex?.byGroup[group] ?? []).filter(\.isSelectable).map(\.id)
    }

    /// The other side's copy of a structure (left ↔ right).
    func mirror(of s: Structure) -> Structure? {
        guard s.side != .c else { return nil }
        let other = s.side == .l ? "_r" : "_l"
        let base = String(s.id.dropLast(2))
        return structureIndex?[base + other]
    }

    // MARK: - Painting

    /// Ember on the selected structure, a softer Ember on its mirror twin.
    func paintSelection() {
        guard let s = structure(selectedId) else {
            sculpture.clearTints()
            return
        }
        var map: [String: UIColor] = [s.id: Theme.uiEmber]
        if let m = mirror(of: s) { map[m.id] = Theme.uiMuscle.mixed(with: Theme.uiEmber, amount: 0.55) }
        sculpture.setTints(map)
    }

    /// Paints an exercise: primary movers full Ember, secondary and stabilisers lighter.
    func paint(exercise: Exercise) {
        guard let library else { return }
        var map: [String: UIColor] = [:]
        for (target, weight) in library.emphasis(for: exercise) {
            let c = Theme.uiMuscle.mixed(with: Theme.uiEmber, amount: CGFloat(weight >= 1 ? 1 : weight >= 0.5 ? 0.6 : 0.3))
            for id in structureIds(forTarget: target) { map[id] = c }
        }
        sculpture.setTints(map)
    }

    /// Paints a lab at a point of the movement: each target in its spectrum colour,
    /// intensity following the activation curve.
    func paint(lab: ExerciseLab, at x: Double) {
        var map: [String: UIColor] = [:]
        for (i, series) in lab.activation.series.enumerated() {
            let v = lab.activation.value(target: series.target, at: x) ?? 0
            let base = Theme.uiSpectrum[i % Theme.uiSpectrum.count]
            let c = Theme.uiMuscle.mixed(with: base, amount: CGFloat(0.15 + 0.85 * min(v / 90, 1)))
            for id in structureIds(forTarget: series.target) { map[id] = c }
        }
        sculpture.setTints(map)
    }

    func color(forSeries index: Int) -> Color { Theme.spectrum[index % Theme.spectrum.count] }

    /// Paints weekly volume per group.
    func paintHeat(groupSets: [String: Double]) {
        guard let idx = structureIndex else { return }
        var map: [String: UIColor] = [:]
        for (group, structures) in idx.byGroup where BodyGroup.named(group).trainable {
            let c = Theme.heatColor(TrainingAnalytics.heat(sets: groupSets[group] ?? 0))
            for s in structures where s.tissue == .muscle { map[s.id] = c }
        }
        sculpture.setTints(map)
    }

    /// Paints recovery (dark = fatigued, light = fresh).
    func paintRecovery(_ recovery: [String: Double]) {
        guard let idx = structureIndex else { return }
        var map: [String: UIColor] = [:]
        for (group, structures) in idx.byGroup where BodyGroup.named(group).trainable {
            let r = recovery[group] ?? 1
            let c = UIColor(hex: 0x3A3F47).mixed(with: UIColor(hex: 0xE9F2EE), amount: CGFloat(r))
            for s in structures where s.tissue == .muscle { map[s.id] = c }
        }
        sculpture.setTints(map)
    }

    // MARK: - Selection

    func select(_ id: String?, normal: SIMD3<Float>? = nil, fly: Bool = true) {
        selectedId = id
        paintSelection()
        if let id, fly { sculpture.focus(on: id, normal: normal) }
    }

    func selectGroup(_ group: String) {
        let ids = structureIds(forGroup: group)
        guard let first = ids.first else { return }
        selectedId = first
        var map: [String: UIColor] = [:]
        for id in ids { map[id] = Theme.uiEmber }
        sculpture.setTints(map)
        sculpture.focus(onIds: ids)
    }
}
