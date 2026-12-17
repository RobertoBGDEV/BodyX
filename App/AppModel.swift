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

    /// Home view: the pre-rendered hero sculpture (default) or the interactive 3D sculpture.
    enum AtlasMode: String { case hero, sculpture }
    @Published var atlasMode: AtlasMode = AtlasMode(rawValue: UserDefaults.standard.string(forKey: "atlasMode") ?? "") ?? .sculpture {
        didSet { UserDefaults.standard.set(atlasMode.rawValue, forKey: "atlasMode") }
    }
    /// The pre-rendered turntable + muscle-ID maps (nil if the app was built without them).
    lazy var hero: HeroAssets? = HeroAssets()
    /// Selected training target on the hero view.
    @Published var selectedTarget: String?
    /// Exercise shown in Exercise mode (its movers revealed through the skin, coloured by role).
    @Published var selectedExercise: Exercise?

    /// Structure ids an exercise moves (primary and secondary targets, both sides).
    func moverIds(for exercise: Exercise) -> [String] {
        exercise.muscles.filter { $0.role != .stabilizer }.flatMap { structureIds(forTarget: $0.target) }
    }

    /// Exercise mode: reveal and colour an exercise's muscles; nil returns to the picker.
    func showExercise(_ e: Exercise?) {
        selectedId = nil
        selectedExercise = e
        sculpture.exerciseCutaway = false
        guard let e else {
            sculpture.reveal(structures: [])
            sculpture.setXray([])
            if mapOn { paintSelection() } else { sculpture.clearTints() }
            return
        }
        if sculpture.presentation != .exercise { sculpture.presentation = .exercise }
        paint(exercise: e)
        let movers = moverIds(for: e)
        if !movers.isEmpty { sculpture.focus(onIds: movers) }
    }
    /// Colours painted on the hero view, by training target id.
    @Published private(set) var heroTints: [String: UIColor] = [:]
    /// Bumped to ask the hero view to spin to and zoom on a target.
    struct HeroFocus: Equatable { let target: String; let nonce: Int }
    @Published private(set) var heroFocus: HeroFocus?

    func heroTintsByIndex() -> [Int: UIColor] {
        guard let hero else { return [:] }
        var out: [Int: UIColor] = [:]
        for (t, c) in heroTints { if let r = hero.regionsByTarget[t] { out[r.index] = c } }
        return out
    }

    /// Selects a training target on the hero view (both sides light up) and spins to it.
    func selectTarget(_ id: String?, focus: Bool = true) {
        selectedTarget = id
        heroTints = id.map { [$0: Theme.uiEmber] } ?? [:]
        if let id, focus { heroFocus = HeroFocus(target: id, nonce: (heroFocus?.nonce ?? 0) + 1) }
    }

    private func targets(inGroupTrainable group: String) -> [String] {
        library?.targets(inGroup: group).map(\.id) ?? []
    }
    @Published var tab: AppTab = .atlas

    private(set) var structureIndex: StructureIndex?

    enum AppTab: Hashable { case atlas, library, train, progress, ask }

    /// Which sculpture is shown: the sculpted athlete (default) or the full anatomical écorché, or one of the clay
    /// bodies when its pack is bundled (tools/muscle/clay_pack.py): a muscular man (Assets/ClayStudio), a fit man
    /// (Assets/ClayFit) and a fit woman (Assets/ClayFitWoman), all with the same muscles, map and exercises.
    enum ModelVariant: String, CaseIterable, Identifiable {
        case clay, clayFit, clayWoman, obsidian, muscleStudy, obsidianV2, obsidianV1, athlete, anatomical
        var isObsidian: Bool { self == .obsidian || self == .muscleStudy || self == .obsidianV2 || self == .obsidianV1 }
        var isClay: Bool { self == .clay || self == .clayFit || self == .clayWoman }
        var id: String { rawValue }
        var archiveDirectory: String? {
            switch self {
            case .muscleStudy: return "Obsidian-Muscle-Study"
            case .obsidianV2: return "Obsidian-V2"
            case .obsidianV1: return "Obsidian-V1"
            default: return nil
            }
        }
        var title: String {
            switch self {
            case .clay: return "Muscular"
            case .clayFit: return "Fit"
            case .clayWoman: return "Fit woman"
            case .obsidian: return "Obsidian Athletic Upper Body"
            case .muscleStudy: return "Obsidian Muscle Study"
            case .obsidianV2: return "Obsidian V2"
            case .obsidianV1: return "Obsidian V1"
            case .athlete: return "Previous athlete"
            case .anatomical: return "Anatomical"
            }
        }
        var subtitle: String {
            self == .clay ? "Clay body with big muscles, every surface muscle"
                : self == .clayFit ? "Clay body with an everyday athletic build"
                : self == .clayWoman ? "Clay body of an athletic woman"
                : isObsidian ? "Graphite sculpture with anatomical inlays"
                : self == .athlete ? "Scan-based portrait and skin" : "Every structure, skull and face muscles"
        }
        /// The clay packs' file suffix: each body's files have their own names, so all can sit in the bundle.
        private var claySuffix: String { self == .clayFit ? "_fit" : self == .clayWoman ? "_woman" : "" }
        var bxm: String { isClay ? "body_clay" + claySuffix : isObsidian ? "body_obsidian" : self == .athlete ? "body_athlete" : "body" }
        var catalogName: String { isClay ? "catalog_clay" + claySuffix : isObsidian ? "catalog_obsidian" : self == .athlete ? "catalog_athlete" : "catalog" }
        /// The variant's pack and catalog are in the app bundle.
        var isBundled: Bool {
            Bundle.main.url(forResource: bxm, withExtension: "bxm", subdirectory: archiveDirectory) != nil
                && Bundle.main.url(forResource: catalogName, withExtension: "json", subdirectory: archiveDirectory) != nil
        }
        /// The variants this build can show (the clay athlete only when its pack is bundled).
        static var available: [ModelVariant] { allCases.filter { !$0.isClay || $0.isBundled } }
        /// The muscular clay body when bundled, else the obsidian sculpture.
        static var preferred: ModelVariant { ModelVariant.clay.isBundled ? .clay : .obsidian }
    }

    @Published private(set) var variant: ModelVariant =
        ModelVariant(rawValue: UserDefaults.standard.string(forKey: "modelVariant") ?? "").flatMap { $0.isClay && !$0.isBundled ? nil : $0 } ?? .preferred

    func switchModel(to v: ModelVariant) async {
        guard v != variant else { return }
        let wasExploring = exploring && v.isClay
        if exploring { exploring = false }
        variant = v
        UserDefaults.standard.set(v.rawValue, forKey: "modelVariant")
        selectedId = nil
        sculpture.unload()
        catalog = nil
        await load()
        sculpture.resetView()
        if wasExploring && v.isClay { exploring = true }
    }

    func load() async {
        guard catalog == nil else { return }
        do {
            let bundle = Bundle.main
            let assetDirectory = variant.archiveDirectory
            guard let catURL = bundle.url(forResource: variant.catalogName, withExtension: "json", subdirectory: assetDirectory),
                  let bxmURL = bundle.url(forResource: variant.bxm, withExtension: "bxm", subdirectory: assetDirectory),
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
            await sculpture.load(pack: pack, catalog: catalog, library: library)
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

    // MARK: - Muscle map

    /// The muscle map on the clay athlete: every surface muscle in its own colour, like a colour-coded anatomy
    /// chart (the pack's mapColor: muscles that touch never share one), or every training group in one
    /// (groupColor). The pack's per-muscle meshes are cut along smooth borders (tools/muscle/cut_borders.py), so
    /// each colour ends on a clean line.
    enum MuscleMap: String { case off, muscles, groups }
    @Published var muscleMap: MuscleMap = .off {
        didSet { if muscleMap != oldValue { paintSelection() } }
    }
    /// The loaded model carries map colours (the clay athlete).
    var hasMuscleMap: Bool { catalog?.structures.contains { $0.mapColor != nil } ?? false }
    /// The map shows unless an exercise is being shown (its own colours, by role).
    private var mapOn: Bool { muscleMap != .off && hasMuscleMap && selectedExercise == nil }

    /// Map tints for every surface muscle; with a focus, the rest fade toward the clay and a focused deep muscle
    /// (no map colour) glows Ember inside the translucent body.
    func mapTints(focus: Set<String>?) -> [String: UIColor] {
        guard let catalog else { return [:] }
        let clay = UIColor(hex: 0xDCDAD6)
        var map: [String: UIColor] = [:]
        for s in catalog.structures {
            guard let hex = Structure.hexValue(muscleMap == .groups ? s.groupColor ?? s.mapColor : s.mapColor) else { continue }
            let c = UIColor(hex: hex)
            let inFocus = focus?.contains(s.id) ?? true
            map[s.id] = inFocus ? c : c.mixed(with: clay, amount: 0.72)
        }
        for id in focus ?? [] where map[id] == nil { map[id] = Theme.uiEmber }
        return map
    }

    // MARK: - Explore

    /// Explore (clay bodies): the camera comes close and walks round the body, and only the muscles in the circle
    /// in the middle of the view light up, each in its own colour with its fibres; the rest is grey stone.
    @Published var exploring = false {
        didSet {
            guard exploring != oldValue else { return }
            if exploring { startExplore() } else { stopExplore() }
        }
    }
    /// The muscles in the circle, the biggest first: one row a muscle, both sides together.
    struct ExploreItem: Identifiable, Equatable {
        let id: String
        let name: String
        let does: String?
        let color: UIColor
        let ids: [String]
    }
    @Published private(set) var exploreLegend: [ExploreItem] = []
    private var exploreColours = ExploreColours()
    static let exploreStone = UIColor(hex: 0x83868B)

    private func startExplore() {
        guard variant.isClay, sculpture.canExplore else { exploring = false; return }
        selectedId = nil
        selectedExercise = nil
        if sculpture.presentation == .exercise { sculpture.presentation = .body }
        exploreColours.reset()
        exploreLegend = []
        sculpture.onExploreFocus = { [weak self] ids, scores in self?.exploreFocusChanged(ids, scores: scores) }
        sculpture.onExploreMove = { [weak self] in
            // on a phone the muscle's sheet covers the legend: walking on closes it
            if UIDevice.current.userInterfaceIdiom == .phone, self?.selectedId != nil { self?.selectedId = nil }
        }
        sculpture.reveal(selected: nil)
        sculpture.setXray([])
        paintExplore()
        sculpture.beginExplore()
    }

    private func stopExplore() {
        sculpture.onExploreFocus = nil
        sculpture.onExploreMove = nil
        sculpture.endExplore()
        exploreLegend = []
        selectedId = nil
        paintSelection()
    }

    private struct ExploreRow {
        var name: String
        var does: String?
        var pref: UInt32
        var top: Float = -1
        var score: Float = 0
        var ids: [String] = []
    }

    private func exploreFocusChanged(_ ids: Set<String>, scores: [String: Float]) {
        var rows: [String: ExploreRow] = [:]
        for id in ids {
            guard let s = structure(id) else { continue }
            let info = library?.muscle(forBase: s.base)
            let name = info?.name ?? s.name, sc = scores[id] ?? 0
            var r = rows[name] ?? ExploreRow(name: name, does: info?.does ?? s.function, pref: Structure.hexValue(s.mapColor) ?? 0xA2C83A)
            if sc > r.top { r.top = sc; r.pref = Structure.hexValue(s.mapColor) ?? r.pref }
            r.score += sc
            r.ids.append(id)
            rows[name] = r
        }
        let sorted = rows.values.sorted { $0.score > $1.score || ($0.score == $1.score && $0.name < $1.name) }
        let colours = exploreColours.assign(sorted.map { (key: $0.name, preferred: $0.pref) })
        exploreLegend = sorted.map { r in
            ExploreItem(id: r.name, name: r.name, does: r.does, color: UIColor(hex: colours[r.name] ?? r.pref), ids: r.ids.sorted())
        }
        paintExplore()
    }

    /// Stone everywhere with fibres on every surface muscle; the muscles in the circle in their colours.
    private func paintExplore() {
        guard let catalog else { return }
        var map: [String: UIColor] = [:]
        var fibres: Set<String> = []
        for s in catalog.structures where s.layer == 0 {
            map[s.id] = Self.exploreStone
            if s.tissue == .muscle { fibres.insert(s.id) }
        }
        for item in exploreLegend { for id in item.ids { map[id] = item.color } }
        sculpture.setTints(map, fibres: fibres)
    }

    // MARK: - Painting

    /// Ember on the selected structure, a softer Ember on its mirror twin; on the muscle map, the selection keeps
    /// its colour and the rest fades.
    func paintSelection() {
        if exploring { paintExplore(); return }
        if mapOn, let s = structure(selectedId) {
            var focus: Set<String> = [s.id]
            if muscleMap == .groups { focus.formUnion(structureIds(forGroup: s.group)) }
            else if let m = mirror(of: s) { focus.insert(m.id) }
            sculpture.reveal(selected: s.id)
            sculpture.setTints(mapTints(focus: focus), fibres: focus)
            sculpture.setXray(focus)
            return
        }
        guard let s = structure(selectedId) else {
            if mapOn {
                sculpture.setTints(mapTints(focus: nil), fibres: [])
                sculpture.reveal(selected: nil)
                sculpture.setXray([])
                return
            }
            sculpture.clearTints()
            if selectedTarget == nil { heroTints = [:] }
            if let e = selectedExercise { paint(exercise: e) } else { sculpture.reveal(selected: nil); sculpture.setXray([]) }
            return
        }
        sculpture.reveal(selected: s.id)
        var map: [String: UIColor] = [s.id: Theme.uiEmber]
        if let m = mirror(of: s) { map[m.id] = Theme.uiMuscle.mixed(with: Theme.uiEmber, amount: 0.55) }
        sculpture.setTints(map)
        sculpture.setXray(Set(map.keys))           // clay athlete: a deep muscle and its twin show through the clay
    }

    /// Paints an exercise: primary movers full Ember, secondary and stabilisers lighter.
    func paint(exercise: Exercise) {
        guard let library else { return }
        var map: [String: UIColor] = [:]
        var hero: [String: UIColor] = [:]
        for (target, weight) in library.emphasis(for: exercise) {
            // primary Ember, secondary amber, stabilisers pale, on the same anatomical ids as everywhere else
            let c: UIColor
            if variant.isObsidian {
                c = UIColor(hex: weight >= 1 ? 0xFF620F : weight >= 0.5 ? 0xD97D36 : 0x986A36)
            } else {
                c = weight >= 1 ? Theme.uiEmber : weight >= 0.5 ? Theme.uiAmber : Theme.uiPale
            }
            for id in structureIds(forTarget: target) { map[id] = c }
            hero[target] = Theme.uiEmber.withAlphaComponent(CGFloat(weight >= 1 ? 1 : weight >= 0.5 ? 0.65 : 0.35))
        }
        sculpture.setTints(map)
        sculpture.reveal(structures: moverIds(for: exercise))
        sculpture.setXray(Set(map.keys))           // clay athlete: deep muscles the exercise works show through the clay
        heroTints = hero
    }

    /// Paints a lab at a point of the movement: each target in its spectrum colour,
    /// intensity following the activation curve.
    func paint(lab: ExerciseLab, at x: Double) {
        var map: [String: UIColor] = [:]
        var hero: [String: UIColor] = [:]
        for (i, series) in lab.activation.series.enumerated() {
            let v = lab.activation.value(target: series.target, at: x) ?? 0
            let base = Theme.uiSpectrum[i % Theme.uiSpectrum.count]
            let c = Theme.uiMuscle.mixed(with: base, amount: CGFloat(0.15 + 0.85 * min(v / 90, 1)))
            for id in structureIds(forTarget: series.target) { map[id] = c }
            hero[series.target] = base.withAlphaComponent(CGFloat(0.2 + 0.8 * min(v / 90, 1)))
        }
        sculpture.setTints(map)
        sculpture.reveal(structures: Array(map.keys))
        sculpture.setXray(Set(map.keys))
        heroTints = hero
    }

    func color(forSeries index: Int) -> Color { Theme.spectrum[index % Theme.spectrum.count] }

    /// Paints weekly volume per group.
    func paintHeat(groupSets: [String: Double]) {
        guard let idx = structureIndex else { return }
        var map: [String: UIColor] = [:]
        var hero: [String: UIColor] = [:]
        for (group, structures) in idx.byGroup where BodyGroup.named(group).trainable {
            let c = Theme.heatColor(TrainingAnalytics.heat(sets: groupSets[group] ?? 0))
            for s in structures where s.tissue == .muscle { map[s.id] = c }
            for t in targets(inGroupTrainable: group) { hero[t] = c }
        }
        sculpture.setTints(map, fibres: [])
        sculpture.reveal(structures: Array(map.keys))
        sculpture.setXray([])
        heroTints = hero
    }

    /// Paints recovery (dark = fatigued, light = fresh).
    func paintRecovery(_ recovery: [String: Double]) {
        guard let idx = structureIndex else { return }
        var map: [String: UIColor] = [:]
        var hero: [String: UIColor] = [:]
        for (group, structures) in idx.byGroup where BodyGroup.named(group).trainable {
            let r = recovery[group] ?? 1
            let c = UIColor(hex: 0x3A3F47).mixed(with: UIColor(hex: 0xE9F2EE), amount: CGFloat(r))
            for s in structures where s.tissue == .muscle { map[s.id] = c }
            for t in targets(inGroupTrainable: group) { hero[t] = c }
        }
        sculpture.setTints(map, fibres: [])
        sculpture.reveal(structures: Array(map.keys))
        sculpture.setXray([])
        heroTints = hero
    }

    // MARK: - Selection

    func select(_ id: String?, normal: SIMD3<Float>? = nil, fly: Bool = true) {
        if exploring {
            // explore: the tapped muscle comes to the middle of the circle (the sculpture moves the camera) and its
            // sheet opens; the colours stay the circle's
            selectedId = id
            return
        }
        if id != nil && selectedExercise != nil {
            // tapping a muscle leaves the exercise for that muscle
            selectedExercise = nil
            if sculpture.presentation == .exercise { sculpture.presentation = .body }
        }
        selectedId = id
        paintSelection()
        if let id, fly { sculpture.focus(on: id, normal: normal) }
    }

    func selectGroup(_ group: String) {
        if atlasMode == .hero, hero != nil, let first = library?.targets(inGroup: group).first {
            selectedTarget = first.id
            var tints: [String: UIColor] = [:]
            for t in targets(inGroupTrainable: group) { tints[t] = Theme.uiEmber }
            heroTints = tints
            heroFocus = HeroFocus(target: first.id, nonce: (heroFocus?.nonce ?? 0) + 1)
            return
        }
        let ids = structureIds(forGroup: group)
        guard let first = ids.first else { return }
        selectedId = first
        var map: [String: UIColor] = [:]
        for id in ids { map[id] = Theme.uiEmber }
        sculpture.setTints(mapOn ? mapTints(focus: Set(ids)) : map, fibres: Set(ids))
        sculpture.reveal(structures: ids.filter { structure($0)?.layer ?? 9 <= 1 })
        // clay athlete: a group with nothing on the surface (breathing, deep core) shows through the clay
        let onSurface = ids.contains { (structure($0)?.layer ?? 0) == 0 }
        sculpture.setXray(variant.isClay && !onSurface ? Set(ids) : [])
        sculpture.focus(onIds: ids)
    }
}
