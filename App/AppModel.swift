import SwiftUI
import UIKit
import BodyXCore

/// App-wide state: loaded content, the shared sculpture and the current selection.
@MainActor
final class AppModel: ObservableObject {
    /// The app is a body atlas. The workout log and the weekly balance are built but stay out of sight for now
    /// (Features/Train, Features/Progress).
    static let showsTraining = false

    let sculpture = SculptureController()
    /// The rep of the exercise that is open: the body, its light and the movement graphics all follow it.
    let rep = RepPlayer()

    @Published private(set) var catalog: AnatomyCatalog?
    @Published private(set) var library: ContentLibrary?
    @Published private(set) var searchIndex: SearchIndex?
    @Published private(set) var loadError: String?

    /// Currently selected structure id on the atlas.
    @Published var selectedId: String? { didSet { if selectedId != nil { selectedGroup = nil } } }
    /// The muscle group whose page is open on the atlas.
    @Published var selectedGroup: String?

    /// Home view: the pre-rendered hero sculpture (default) or the interactive 3D sculpture.
    enum AtlasMode: String { case hero, sculpture }
    @Published var atlasMode: AtlasMode = AtlasMode(rawValue: UserDefaults.standard.string(forKey: "atlasMode") ?? "") ?? .sculpture {
        didSet { UserDefaults.standard.set(atlasMode.rawValue, forKey: "atlasMode") }
    }
    /// The pre-rendered turntable + muscle-ID maps (nil if the app was built without them).
    lazy var hero: HeroAssets? = HeroAssets()
    /// The turntable while the atlas shows it: a view of the older models only.
    var heroShown: HeroAssets? { !variant.isClay && atlasMode == .hero ? hero : nil }
    /// Selected training target on the hero view.
    @Published var selectedTarget: String?
    /// Exercise shown in Exercise mode (its movers revealed through the skin, coloured by role).
    @Published var selectedExercise: Exercise? { didSet { if selectedExercise != nil { selectedGroup = nil } } }

    /// Structure ids an exercise moves (primary and secondary targets, both sides).
    func moverIds(for exercise: Exercise) -> [String] {
        exercise.muscles.filter { $0.role != .stabilizer }.flatMap { litIds(forTarget: $0.target) }
    }

    /// The exercise's main muscles, from which side to look at it.
    func mainIds(for exercise: Exercise) -> [String] { exercise.primaryTargets.flatMap { litIds(forTarget: $0) } }

    /// Light an exercise's muscles; nil goes back to the whole body.
    func showExercise(_ e: Exercise?) {
        selectedId = nil
        selectedExercise = e
        sculpture.exerciseCutaway = false
        guard let e else {
            sculpture.reveal(structures: [])
            sculpture.setXray([])
            paintSelection()
            return
        }
        if sculpture.presentation != .exercise { sculpture.presentation = .exercise }
        paint(exercise: e)
        focus(exercise: e)
    }

    /// Frame every muscle the exercise moves, seen from the side its main muscles are on.
    func focus(exercise e: Exercise) {
        let movers = moverIds(for: e)
        guard !movers.isEmpty, !sculpture.watch(e.id) else { return }
        let main = mainIds(for: e).compactMap { structure($0) }
        sculpture.focus(onIds: movers, preferBack: main.isEmpty ? nil : main.filter(\.facesBack).count * 2 > main.count)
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
        heroTints = id.map { [$0: Theme.uiMain] } ?? [:]
        if let id, focus { heroFocus = HeroFocus(target: id, nonce: (heroFocus?.nonce ?? 0) + 1) }
    }

    private func targets(inGroupTrainable group: String) -> [String] {
        library?.targets(inGroup: group).map(\.id) ?? []
    }
    @Published var tab: AppTab = .atlas

    private(set) var structureIndex: StructureIndex?
    /// Every structure of a muscle by its everyday name: both sides, and all parts that share the name.
    private var idsByMuscle: [String: [String]] = [:]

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
            case .clay: return "Muscular man"
            case .clayFit: return "Fit man"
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
            self == .clay ? "Big muscles, easy to tell apart"
                : self == .clayFit ? "An everyday athletic build"
                : self == .clayWoman ? "An everyday athletic build"
                : isObsidian ? "Graphite sculpture with anatomical inlays"
                : self == .athlete ? "Scan-based portrait and skin" : "Every structure, skull and face muscles"
        }
        /// The clay packs' file suffix: each body's files have their own names, so all can sit in the bundle.
        private var claySuffix: String { self == .clayFit ? "_fit" : self == .clayWoman ? "_woman" : "" }
        var bxm: String { isClay ? "body_clay" + claySuffix : isObsidian ? "body_obsidian" : self == .athlete ? "body_athlete" : "body" }
        var catalogName: String { isClay ? "catalog_clay" + claySuffix : isObsidian ? "catalog_obsidian" : self == .athlete ? "catalog_athlete" : "catalog" }
        /// The body's movement files: body_clay_fit -> motion_clay_fit
        func movesName(_ kind: String) -> String { bxm.replacingOccurrences(of: "body_", with: kind + "_") }
        /// The variant's pack and catalog are in the app bundle.
        var isBundled: Bool {
            Bundle.main.url(forResource: bxm, withExtension: "bxm", subdirectory: archiveDirectory) != nil
                && Bundle.main.url(forResource: catalogName, withExtension: "json", subdirectory: archiveDirectory) != nil
        }
        /// The bodies this build can show: the clay ones when any is bundled, else the older models.
        static var available: [ModelVariant] {
            let clay = allCases.filter { $0.isClay && $0.isBundled }
            return clay.isEmpty ? allCases.filter { !$0.isClay } : clay
        }
        /// The muscular clay body when bundled, else the obsidian sculpture.
        static var preferred: ModelVariant { available.first ?? .obsidian }
    }

    @Published private(set) var variant: ModelVariant =
        ModelVariant(rawValue: UserDefaults.standard.string(forKey: "modelVariant") ?? "").flatMap { ModelVariant.available.contains($0) ? $0 : nil } ?? .preferred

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
        paintSelection()
        if let e = selectedExercise { focus(exercise: e) }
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
            // the exercises the body performs; without these files it stands
            let moveFiles = [(variant.movesName("motion"), "bin"), (variant.movesName("skin"), "bin"), ("props", "bxm")]
                .compactMap { bundle.url(forResource: $0.0, withExtension: $0.1) }
            let moves = variant.isClay && moveFiles.count == 3 ? moveFiles : nil
            let (catalog, pack, motion) = try await Task.detached(priority: .userInitiated) {
                let catalog = try AnatomyCatalog.load(Data(contentsOf: catURL))
                let pack = try BXMDecoder.decode(Data(contentsOf: bxmURL))
                var motion: BodyMotion?
                if let moves, let m = try? Data(contentsOf: moves[0]), let s = try? Data(contentsOf: moves[1]), let p = try? Data(contentsOf: moves[2]) {
                    motion = BodyMotion(motion: m, skin: s, props: p, body: pack)
                }
                return (catalog, pack, motion)
            }.value
            self.catalog = catalog
            self.structureIndex = StructureIndex(catalog)
            self.idsByMuscle = Dictionary(grouping: catalog.structures.filter(\.isSelectable)) { s in
                library.muscle(forBase: s.base)?.name ?? s.name
            }.mapValues { $0.map(\.id) }
            self.searchIndex = SearchIndex(catalog: catalog, library: library)
            await sculpture.load(pack: pack, catalog: catalog, library: library, motion: motion)
            paintSelection()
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

    /// What to light for a training target: its muscles on the surface, or the deep ones when none reaches it.
    func litIds(forTarget target: String) -> [String] { surfaceFirst(structureIds(forTarget: target)) }

    private func surfaceFirst(_ ids: [String]) -> [String] {
        guard variant.isClay else { return ids }
        let top = ids.filter { structure($0)?.layer == 0 }
        return top.isEmpty ? ids : top
    }

    /// The everyday name of a muscle ("Side shoulder"), else its anatomical one.
    func name(of s: Structure) -> String { library?.muscle(forBase: s.base)?.name ?? s.name }

    /// The whole muscle a tapped structure belongs to: both sides and all parts with the same everyday name.
    func muscleIds(of s: Structure) -> [String] { surfaceFirst(idsByMuscle[name(of: s)] ?? [s.id]) }

    /// The muscles of a group by their everyday names, each with one structure to open.
    func muscles(inGroup group: String) -> (surface: [Structure], deep: [Structure]) {
        var seen: Set<String> = [], surface: [Structure] = [], deep: [Structure] = []
        for s in (structureIndex?.byGroup[group] ?? []).filter(\.isSelectable).sorted(by: { ($0.layer, name(of: $0)) < ($1.layer, name(of: $1)) })
        where seen.insert(name(of: s)).inserted {
            if s.layer == 0 { surface.append(s) } else { deep.append(s) }
        }
        return (surface, deep)
    }

    /// The exercises that train a muscle, with how hard they work it.
    func hits(for s: Structure) -> [ExerciseHit] {
        let ids = idsByMuscle[name(of: s)] ?? [s.id]
        return library?.hits(forBases: Set(ids.compactMap { structure($0)?.base }), named: name(of: s)) ?? []
    }

    func structureIds(forGroup group: String) -> [String] {
        (structureIndex?.byGroup[group] ?? []).filter(\.isSelectable).map(\.id)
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

    /// The map's colours for every surface muscle.
    private func mapTints() -> [String: UIColor] {
        var map: [String: UIColor] = [:]
        for s in catalog?.structures ?? [] {
            guard let hex = Structure.hexValue(muscleMap == .groups ? s.groupColor ?? s.mapColor : s.mapColor) else { continue }
            map[s.id] = UIColor(hex: hex)
        }
        return map
    }

    /// The map; with a focus, the rest nearly goes out, and a deep muscle in it (which has no map colour) is white.
    private func paintMap(focus: Set<String>?) {
        var map = mapTints(), strengths: [String: Double] = [:]
        for id in focus ?? [] where map[id] == nil { map[id] = Theme.uiMain }
        if let focus { for id in map.keys where !focus.contains(id) { strengths[id] = 0.14 } }
        sculpture.setTints(map, strengths: strengths, chart: true)
        sculpture.setXray(focus ?? [])
    }

    // MARK: - Explore

    /// Explore (clay bodies): the camera comes close and walks round the body, and only the muscles in the circle
    /// in the middle of the view light up, each in its own colour; the rest stays dark.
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

    private func startExplore() {
        guard variant.isClay, sculpture.canExplore else { exploring = false; return }
        selectedId = nil
        selectedExercise = nil
        selectedGroup = nil
        exploreColours.reset()
        exploreLegend = []
        sculpture.onExploreFocus = { [weak self] ids, scores in self?.exploreFocusChanged(ids, scores: scores) }
        sculpture.onExploreMove = { [weak self] in
            // on a phone the muscle's sheet covers the legend: walking on closes it
            if UIDevice.current.userInterfaceIdiom == .phone, self?.selectedId != nil { self?.selectedId = nil }
        }
        sculpture.stand()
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

    /// The muscles in the circle in their colours, everything else dark.
    private func paintExplore() {
        var map: [String: UIColor] = [:]
        for item in exploreLegend { for id in item.ids { map[id] = item.color } }
        sculpture.setTints(map, chart: true)
    }

    // MARK: - Painting

    /// Paint what the atlas is showing: explore, the open page, or the whole body.
    func paintSelection() {
        if exploring { sculpture.stand(); paintExplore(); return }
        if let s = structure(selectedId) { paint(muscle: s); return }
        if let e = selectedExercise { paint(exercise: e); return }
        if let g = selectedGroup { showGroup(g, fly: false); return }
        sculpture.stand()
        if selectedTarget == nil { heroTints = [:] }
        sculpture.reveal(selected: nil)
        sculpture.setXray([])
        if mapOn { paintMap(focus: nil) } else { sculpture.clearTints() }
    }

    /// Light a muscle on both sides; on the map it keeps its colour and the rest nearly goes out.
    func paint(muscle s: Structure) {
        sculpture.stand()
        if exploring { paintExplore(); return }
        let ids = muscleIds(of: s)
        sculpture.reveal(selected: s.id)
        if mapOn {
            paintMap(focus: Set(muscleMap == .groups ? structureIds(forGroup: s.group) : ids))
        } else {
            sculpture.setTints(Dictionary(ids.map { ($0, Theme.uiMain) }, uniquingKeysWith: { a, _ in a }))
            sculpture.setXray(Set(ids))            // a deep muscle shows through the body turned to glass
        }
    }

    /// Light some muscles, all in white: a training target, a group, the muscles of an answer.
    func light(_ ids: [String]) {
        sculpture.stand()
        let ids = surfaceFirst(ids)
        sculpture.setTints(Dictionary(ids.map { ($0, Theme.uiMain) }, uniquingKeysWith: { a, _ in a }))
        sculpture.reveal(structures: ids)
        sculpture.setXray(Set(ids))
    }

    /// The body performs an exercise, its muscles in the colours of their roles, each as bright as it works hard at that
    /// moment of the rep. A body without movements stands, and follows the rep with its light only when asked (`live`).
    func paint(exercise: Exercise, live: Bool = false) {
        rep.open(exercise.id, at: sculpture.beat)
        sculpture.perform(exercise.id, moment: { [rep] in rep.moment() })
        let live = live || sculpture.performing != nil
        var map: [String: UIColor] = [:]
        var hero: [String: UIColor] = [:]
        for m in exercise.muscles.sorted(by: { $0.role < $1.role }) {         // a muscle in two roles shows the stronger one
            for id in litIds(forTarget: m.target) where map[id] == nil { map[id] = Theme.uiColor(m.role) }
            if hero[m.target] == nil { hero[m.target] = Theme.uiColor(m.role) }
        }
        let rows = (exercise.research?.muscles ?? []).map { (muscle: $0, ids: litIds(forTarget: $0.target)) }
        /// a muscle that two rows name takes the harder one
        func strengths(_ effort: (ResearchMuscle) -> Double?) -> [String: Double] {
            var out: [String: Double] = [:]
            for r in rows {
                let b = Rep.bright(effort(r.muscle))
                for id in r.ids { out[id] = max(out[id] ?? 0, b) }
            }
            return out
        }
        sculpture.setTints(map, strengths: strengths { $0.overall?.strength })
        sculpture.reveal(structures: moverIds(for: exercise))
        sculpture.setXray(Set(map.keys))
        if live, let research = exercise.research {
            sculpture.liveStrengths = { [rep] in let t = rep.moment(); return strengths { Rep.effort(of: $0, in: research, at: t) } }
        } else {
            sculpture.liveStrengths = nil
        }
        heroTints = hero
    }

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
        sculpture.stand()
        sculpture.setTints(map, chart: true)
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
            let c = Theme.heatColor(r)
            for s in structures where s.tissue == .muscle { map[s.id] = c }
            for t in targets(inGroupTrainable: group) { hero[t] = c }
        }
        sculpture.stand()
        sculpture.setTints(map, chart: true)
        sculpture.reveal(structures: Array(map.keys))
        sculpture.setXray([])
        heroTints = hero
    }

    // MARK: - Selection

    /// What the atlas has open under the body.
    enum Page: Hashable {
        case muscle(String), group(String), exercise(String), target(String)
    }
    var page: Page? {
        if let selectedId { return .muscle(selectedId) }
        if let selectedExercise { return .exercise(selectedExercise.id) }
        if let selectedGroup { return .group(selectedGroup) }
        return selectedTarget.map(Page.target)
    }

    /// Back to the whole body.
    func closePage() {
        guard page != nil else { return }
        selectedId = nil
        selectedExercise = nil
        selectedGroup = nil
        if selectedTarget != nil { selectTarget(nil) }
        if sculpture.presentation == .exercise { sculpture.presentation = sculpture.hasSkin ? .body : .anatomy }
        paintSelection()
        if !exploring { sculpture.resetView() }
    }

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
            if sculpture.presentation == .exercise { sculpture.presentation = sculpture.hasSkin ? .body : .anatomy }
        }
        selectedId = id
        paintSelection()
        if let id, fly { sculpture.focus(on: id, normal: normal) }
    }

    func selectGroup(_ group: String) {
        if heroShown != nil, let first = library?.targets(inGroup: group).first {
            selectedTarget = first.id
            var tints: [String: UIColor] = [:]
            for t in targets(inGroupTrainable: group) { tints[t] = Theme.uiMain }
            heroTints = tints
            heroFocus = HeroFocus(target: first.id, nonce: (heroFocus?.nonce ?? 0) + 1)
            return
        }
        selectedId = nil
        selectedExercise = nil
        selectedGroup = group
    }

    /// Light a whole group and bring it into view.
    func showGroup(_ group: String, fly: Bool = true) {
        let ids = structureIds(forGroup: group)
        if mapOn {
            sculpture.reveal(structures: [])
            paintMap(focus: Set(surfaceFirst(ids)))
        } else {
            light(ids)
        }
        if fly { sculpture.focus(onIds: ids) }
    }
}
