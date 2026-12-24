import SwiftUI
import RealityKit
import Combine
import UIKit
import CoreGraphics
import BodyXCore

/// Owns the single RealityKit view that renders the anatomical sculpture.
/// Screens host it with `SculptureView`; whichever host is on screen adopts it.
@MainActor
final class SculptureController: NSObject, ObservableObject, UIGestureRecognizerDelegate {
    let arView: ARView

    @Published private(set) var isLoaded = false
    @Published private(set) var loadProgress: Double = 0
    @Published private(set) var loadError: String?
    /// Structures with layer <= peelDepth are hidden (0 = everything visible).
    @Published var peelDepth: Int = 0 { didSet { if peelDepth != oldValue { applyVisibility(); Haptics.tick() } } }
    @Published var showBones = true { didSet { applyVisibility() } }

    /// One model, three presentations: the skin-covered body, anatomy exploration with local
    /// cutaways, and an exercise's muscles revealed by role.
    enum Presentation: String, CaseIterable, Identifiable {
        case body, anatomy, exercise
        var id: String { rawValue }
        var title: String { rawValue.capitalized }
    }
    @Published var presentation: Presentation = .body {
        didSet {
            guard presentation != oldValue else { return }
            if presentation != .anatomy { revealAll = false; peelDepth = 0 }
            if presentation == .body { userCuts = [] }
            applyVisibility()
        }
    }
    /// Skin patches opened by tapping in Anatomy mode.
    @Published private(set) var userCuts: Set<String> = []
    /// Anatomy mode: the whole skin off.
    @Published var exerciseCutaway = false { didSet { applyVisibility() } }
    @Published var revealAll = false { didSet { applyVisibility() } }
    /// Skin patches opened for the current selection or exercise.
    private var focusCuts: Set<String> = []
    private var focusStructure: Structure?
    /// Grey the skin while a muscle or an exercise is shown, so the colour belongs to the anatomy.
    private var greyBody = false
    private(set) var planner: CutawayPlanner?
    var hasSkin: Bool { planner?.hasSkin ?? false }
    @Published private(set) var isolated: Set<String>?

    /// Called on tap with the picked structure id (nil = tapped empty space).
    var onPick: (@MainActor (String?, MeshPicker.Hit?) -> Void)?

    /// Explore (clay bodies): the camera comes close and walks round the body; a fixed circle in the middle of the
    /// view lights the muscles inside it (BodyXCore/Explore.swift, as in the web viewer). One finger turns round the
    /// body and moves along it, a pinch comes closer, two fingers shift the view, a tap brings a muscle to the
    /// middle of the circle, a double tap goes back to the middle of the body.
    @Published private(set) var exploring = false
    /// The muscles in the circle changed (ids, each one's share of the circle).
    var onExploreFocus: (@MainActor (Set<String>, [String: Float]) -> Void)?
    /// The camera started moving in explore (a phone closes the muscle's sheet so the legend shows again).
    var onExploreMove: (@MainActor () -> Void)?
    private var exploreRig: ExploreRig?
    /// the clay pack's meshes (the picker shares their buffers), for the explore rig and probe
    private var packMeshes: [BXMMesh]?
    private var exploreSamples: ExploreSamples?
    private var exCur = ExploreState(yaw: 0, y: 1.3, distance: 1.2, pivot: .zero)
    private var exGoal = ExploreState(yaw: 0, y: 1.3, distance: 1.2, pivot: .zero)
    private var exAuto = true
    private var exLeg = 1
    private var exFocus = ExploreFocus()
    private var exDirty = false
    private var exProbing = false
    private var exProbeClock: Float = 0

    private let world = AnchorEntity(world: .zero)
    private let bodyRoot = Entity()
    private let camera = PerspectiveCamera()
    private let lightRig = Entity()
    private var entities: [ModelEntity] = []
    private var structures: [Structure?] = []
    private var submeshKinds: [[String]] = []
    /// True for the athlete variant, whose head is a single skin mesh that stays on when layers are peeled.
    private var hasSculptedHead = false
    /// The clay athlete (tools/muscle/clay_pack.py): one surface mesh per muscle plus deep muscles inside it.
    private var isClayPack = false
    /// The clay bodies' own light (PearlLight.swift): for each mesh its colour, how bright it is going to be, how
    /// bright it is now and what the screen last got.
    private struct Glow: Equatable {
        var color: UInt32 = 0
        var strength: Float = 0
        var kind: PearlLight.Kind = []
    }
    private var pearl: PearlLight?
    private var lightGoal: [Glow] = []
    private var lightNow: [Glow] = []
    private var lightMoving = false
    private let glow = PearlGlow()
    private var backdrop: ModelEntity?
    private var strengths: [String: Double] = [:]
    private var chartColours = false
    /// The movement page: how bright each muscle is at this moment, asked for with every frame.
    var liveStrengths: (@MainActor () -> [String: Double])?
    /// Seconds drawn so far: the light on the body breathes by the same clock (Pearl.metal).
    private var clock = 0.0
    /// The moment of the breath it is now (BodyXCore Rep): a rep that starts here moves in step with the light.
    var beat: Double { Rep.wrap(clock / Rep.beat) }
    /// Deep clay muscles to draw (a selection or an exercise's movers); while any is drawn the clay surface
    /// turns translucent so they show through it (the x-ray view).
    private var xrayIds: Set<String> = []
    private var xrayOn = false
    private var appliedKeys: [String] = []
    private var indexById: [String: Int] = [:]
    private var picker: MeshPicker?
    private var materials: MaterialLibrary?
    private var obsidian: ObsidianPalette?
    private var mineralFinish = false
    private(set) var catalog: StructureIndex?

    private(set) var orbit = OrbitState.fullBody
    private var animation: (from: OrbitState, to: OrbitState, t: Float, duration: Float)?
    private var updateSub: Cancellable?
    private var tints: [String: UIColor] = [:]
    private var lastYawStep = 0
    /// 0…0.5: shifts the framed subject up when a sheet covers the bottom of the screen.
    var verticalBias: Float = 0 { didSet { applyCamera() } }
    let fieldOfView: Float = 30

    override init() {
        arView = ARView(frame: .zero, cameraMode: .nonAR, automaticallyConfigureSession: false)
        super.init()
        configureView()
        configureScene()
        configureGestures()
    }

    // MARK: - Setup

    private func configureView() {
        arView.environment.background = .color(Theme.uiBackground)
        arView.renderOptions.insert(.disableMotionBlur)
        arView.renderOptions.insert(.disableDepthOfField)
        arView.renderOptions.insert(.disableCameraGrain)
        if let env = SculptureController.makeStudioEnvironment() {
            arView.environment.lighting.resource = env
            arView.environment.lighting.intensityExponent = 0.6
        }
    }

    private func configureScene() {
        arView.scene.addAnchor(world)
        world.addChild(bodyRoot)
        world.addChild(lightRig)

        camera.camera.fieldOfViewInDegrees = fieldOfView
        camera.camera.near = 0.02
        camera.camera.far = 40
        world.addChild(camera)

        let key = DirectionalLight()
        key.light.color = .white
        key.light.intensity = 2600
        key.shadow = DirectionalLightComponent.Shadow(maximumDistance: 5, depthBias: 2)
        lightRig.addChild(key)
        key.look(at: [0, 0.9, 0], from: [-1.7, 3.2, 2.6], relativeTo: lightRig)

        let rim = DirectionalLight()
        rim.light.color = .white
        rim.light.intensity = 1700
        lightRig.addChild(rim)
        rim.look(at: [0, 1.0, 0], from: [1.6, 2.3, -3.2], relativeTo: lightRig)

        let fill = DirectionalLight()
        fill.light.color = UIColor(red: 0.88, green: 0.91, blue: 1, alpha: 1)
        fill.light.intensity = 650
        lightRig.addChild(fill)
        fill.look(at: [0, 0.9, 0], from: [2.6, 0.8, 2.0], relativeTo: lightRig)

        applyCamera()
        updateSub = arView.scene.subscribe(to: SceneEvents.Update.self) { [weak self] event in
            let dt = Float(event.deltaTime)
            MainActor.assumeIsolated { self?.tick(dt) }
        }
    }

    private func configureGestures() {
        let pan = UIPanGestureRecognizer(target: self, action: #selector(handlePan(_:)))
        pan.minimumNumberOfTouches = 1
        pan.maximumNumberOfTouches = 1
        pan.delegate = self
        let pan2 = UIPanGestureRecognizer(target: self, action: #selector(handlePan2(_:)))
        pan2.minimumNumberOfTouches = 2
        pan2.maximumNumberOfTouches = 2
        pan2.delegate = self
        let pinch = UIPinchGestureRecognizer(target: self, action: #selector(handlePinch(_:)))
        pinch.delegate = self
        let doubleTap = UITapGestureRecognizer(target: self, action: #selector(handleDoubleTap(_:)))
        doubleTap.numberOfTapsRequired = 2
        let tap = UITapGestureRecognizer(target: self, action: #selector(handleTap(_:)))
        tap.require(toFail: doubleTap)
        [pan, pan2, pinch, doubleTap, tap].forEach { arView.addGestureRecognizer($0) }
    }

    func gestureRecognizer(_ g: UIGestureRecognizer, shouldRecognizeSimultaneouslyWith other: UIGestureRecognizer) -> Bool {
        true
    }

    /// Soft grey studio dome used for image-based lighting.
    /// (The clay bodies take no light: they give off their own.)
    private static func makeStudioEnvironment() -> EnvironmentResource? {
        let w = 256, h = 128
        let cs = CGColorSpaceCreateDeviceRGB()
        guard let ctx = CGContext(data: nil, width: w, height: h, bitsPerComponent: 8, bytesPerRow: 0, space: cs,
                                  bitmapInfo: CGImageAlphaInfo.noneSkipLast.rawValue) else { return nil }
        let colors = [UIColor(white: 1.0, alpha: 1).cgColor, UIColor(white: 0.82, alpha: 1).cgColor,
                      UIColor(white: 0.55, alpha: 1).cgColor, UIColor(white: 0.32, alpha: 1).cgColor] as CFArray
        guard let g = CGGradient(colorsSpace: cs, colors: colors, locations: [0, 0.35, 0.55, 1]) else { return nil }
        ctx.drawLinearGradient(g, start: CGPoint(x: 0, y: h), end: CGPoint(x: 0, y: 0), options: [])
        // a soft key "window" on the front-left
        ctx.setFillColor(UIColor(white: 1, alpha: 0.9).cgColor)
        ctx.fillEllipse(in: CGRect(x: w / 2 - 70, y: h - 46, width: 44, height: 26))
        guard let image = ctx.makeImage() else { return nil }
        return try? EnvironmentResource.generate(fromEquirectangular: image)
    }

    // MARK: - Loading

    func load(pack: BXMPack, catalog: AnatomyCatalog, library: ContentLibrary? = nil) async {
        guard !isLoaded else { return }
        let index = StructureIndex(catalog)
        self.catalog = index
        mineralFinish = pack.header.obsidian != nil
        obsidian = pack.header.obsidian.flatMap { ObsidianPalette(field: $0) }
        arView.environment.background = .color(mineralFinish ? UIColor(hex: 0x121619) : Theme.uiBackground)
        isClayPack = pack.mesh(id: "clay_body") != nil
        pearl = isClayPack ? PearlLight() : nil
        let lib = MaterialLibrary(photographic: !mineralFinish, athleticCast: (pack.header.obsidian?.version ?? 1) >= 2)
        materials = lib
        let meshes = pack.meshes
        let pickerTask = Task.detached(priority: .userInitiated) { MeshPicker(meshes: meshes) }
        var borders: [String: [Float]] = [:]
        if pearl != nil {
            let muscles = meshes.filter { index[$0.id].map { $0.layer == 0 && $0.tissue == .muscle } ?? false }
            borders = await Task.detached(priority: .userInitiated) { await PearlLight.borders(muscles) }.value
        }

        for (i, m) in meshes.enumerated() {
            let s = index[m.id]
            let entity: ModelEntity
            do {
                entity = try makeEntity(m, materials: lib, border: borders[m.id])
            } catch {
                entity = ModelEntity()
                entity.isEnabled = false
            }
            entity.name = m.id
            bodyRoot.addChild(entity)
            entities.append(entity)
            structures.append(s)
            submeshKinds.append(m.submeshes.map(\.material))
            appliedKeys.append("")
            indexById[m.id] = i
            if i % 20 == 0 {
                loadProgress = Double(i) / Double(max(meshes.count, 1))
                await Task.yield()
            }
        }
        picker = await pickerTask.value
        hasSculptedHead = structures.contains { $0?.tissue == .skin }
        packMeshes = isClayPack ? meshes : nil
        lightGoal = Array(repeating: Glow(), count: entities.count)
        lightNow = lightGoal
        if let pearl {
            let sheet = pearl.makeBackdrop(fieldOfView: fieldOfView, still: UIAccessibility.isReduceMotionEnabled)
            camera.addChild(sheet)
            backdrop = sheet
            #if !targetEnvironment(simulator)
            let glow = glow
            arView.renderCallbacks.postProcess = { glow.draw($0) }
            #endif
        }
        // deep muscles open their training target's patch, as on the web (ContentLibrary.cutawayTarget)
        if let library {
            planner = CutawayPlanner(structures: catalog.structures, targetOf: { library.cutawayTarget(for: $0) })
        } else {
            planner = CutawayPlanner(structures: catalog.structures)
        }
        if !(planner?.hasSkin ?? false) { presentation = .anatomy }
        loadProgress = 1
        isLoaded = true
        applyVisibility()
        applyMaterials()
    }

    func reportLoadError(_ message: String) { loadError = message }

    /// Removes the current sculpture so another model variant can be loaded.
    func unload() {
        for e in entities { e.removeFromParent() }
        obsidian = nil
        mineralFinish = false
        entities = []
        exerciseCutaway = false
        structures = []
        submeshKinds = []
        hasSculptedHead = false
        isClayPack = false
        exploring = false
        arView.environment.background = .color(Theme.uiBackground)
        arView.renderCallbacks.postProcess = nil
        backdrop?.removeFromParent()
        backdrop = nil
        pearl = nil
        lightGoal = []
        lightNow = []
        strengths = [:]
        chartColours = false
        liveStrengths = nil
        exploreRig = nil
        exploreSamples = nil
        packMeshes = nil
        xrayIds = []
        xrayOn = false
        planner = nil
        userCuts = []
        focusCuts = []
        focusStructure = nil
        greyBody = false
        appliedKeys = []
        indexById = [:]
        picker = nil
        catalog = nil
        tints = [:]
        isolated = nil
        peelDepth = 0
        loadProgress = 0
        loadError = nil
        isLoaded = false
    }

    private func makeEntity(_ m: BXMMesh, materials lib: MaterialLibrary, border: [Float]?) throws -> ModelEntity {
        var d = MeshDescriptor(name: m.id)
        d.positions = MeshBuffers.Positions(m.positions)
        d.normals = MeshBuffers.Normals(m.normals)
        d.textureCoordinates = MeshBuffers.TextureCoordinates(pearl == nil ? m.uvs : PearlLight.coordinates(m, border: border))
        var tangents = [SIMD3<Float>]()
        var bitangents = [SIMD3<Float>]()
        tangents.reserveCapacity(m.tangents.count)
        bitangents.reserveCapacity(m.tangents.count)
        for i in 0..<m.tangents.count {
            let t4 = m.tangents[i]
            let t = SIMD3<Float>(t4.x, t4.y, t4.z)
            tangents.append(t)
            bitangents.append(vcross(m.normals[i], t) * t4.w)
        }
        d.tangents = MeshBuffers.Tangents(tangents)
        d.bitangents = MeshBuffers.Bitangents(bitangents)
        d.primitives = .triangles(m.indices)
        var faceMaterials = [UInt32](repeating: 0, count: m.indices.count / 3)
        for (si, sm) in m.submeshes.enumerated() {
            let a = sm.start / 3, b = min((sm.start + sm.count) / 3, faceMaterials.count)
            if a < b { for f in a..<b { faceMaterials[f] = UInt32(si) } }
        }
        d.materials = .perFace(faceMaterials)
        let resource = try MeshResource.generate(from: [d])
        if let pearl {
            let dark = pearl.material(color: 0, strength: 0, kind: [])
            return ModelEntity(mesh: resource, materials: Array(repeating: dark, count: max(m.submeshes.count, 1)))
        }
        let mats = m.submeshes.map { lib.material(kind: $0.material) }
        return ModelEntity(mesh: resource, materials: mats.isEmpty ? [lib.material(kind: "muscle")] : mats)
    }

    // MARK: - Hosting

    func attach(to container: UIView) {
        guard arView.superview !== container else { return }
        arView.removeFromSuperview()
        arView.frame = container.bounds
        arView.autoresizingMask = [.flexibleWidth, .flexibleHeight]
        container.addSubview(arView)
    }

    /// A clone of the sculpture for AR (shares mesh resources).
    func makeClone() -> Entity { bodyRoot.clone(recursive: true) }

    // MARK: - Appearance

    /// Per-structure colours (id → colour). On the clay bodies they are light: everything else stays dark,
    /// `strengths` says how bright each one is (1 when missing), and `chart` spreads the colour over the whole muscle,
    /// as the map and explore do. On the other models everything else keeps its tissue colour.
    func setTints(_ map: [String: UIColor], strengths: [String: Double] = [:], chart: Bool = false) {
        tints = map
        self.strengths = strengths
        chartColours = chart
        applyMaterials()
    }

    func clearTints() { setTints([:]) }

    func isolate(_ ids: Set<String>?) {
        isolated = ids
        applyVisibility()
    }

    /// Clay athlete: which deep muscles to draw inside the translucent surface (ignored by other packs).
    func setXray(_ ids: Set<String>) {
        guard isClayPack else { return }
        xrayIds = ids
        applyVisibility()
    }

    /// A clay muscle that never reaches the skin.
    private func isDeepClay(_ s: Structure) -> Bool { isClayPack && s.layer > 0 && s.tissue == .muscle }

    /// What each mesh of a clay body should look like; `tickLight` fades it there.
    private func applyLight() {
        guard pearl != nil, lightGoal.count == entities.count else { return }
        let still = UIAccessibility.isReduceMotionEnabled
        for i in entities.indices {
            guard let s = structures[i] else { continue }
            let tint = tints[s.id]
            if let tint { lightGoal[i].color = tint.hexValue }           // a light that goes out keeps its colour
            lightGoal[i].strength = tint == nil ? 0 : Float(strengths[s.id] ?? 1)
            var kind: PearlLight.Kind = still ? [.still] : []
            if chartColours { kind.insert(.chart) }
            if isDeepClay(s) { kind.insert(.deep) } else if xrayOn { kind.insert(.glass) }
            if s.tissue != .muscle { kind.insert(.skin) }
            lightGoal[i].kind = kind
        }
        lightMoving = true
    }

    private func tickLight(_ dt: Float) {
        guard let pearl, lightGoal.count == entities.count else { return }
        if let live = liveStrengths {
            for (id, v) in live() { if let i = indexById[id], tints[id] != nil { lightGoal[i].strength = Float(v) } }
        } else if !lightMoving { return }
        lightMoving = false
        // half a second from dark to full; faster in explore, where the circle keeps moving
        let step = dt * (exploring ? 4 : 2)
        for i in entities.indices where lightNow[i] != lightGoal[i] {
            let goal = lightGoal[i]
            var now = goal
            now.strength = lightNow[i].strength + min(max(goal.strength - lightNow[i].strength, -step), step)
            if now != goal { lightMoving = true }
            lightNow[i] = now
            entities[i].model?.materials = Array(repeating: pearl.material(color: now.color, strength: now.strength, kind: now.kind),
                                                 count: max(submeshKinds[i].count, 1))
        }
    }

    private func applyMaterials() {
        if pearl != nil { applyLight(); return }
        guard let lib = materials else { return }
        let paletteChanged = obsidian?.update(tints) ?? false
        for i in entities.indices {
            guard let s = structures[i] else { continue }
            let tint = tints[s.id]
            let isBodySkin = s.tissue == .skin
            let key = (tint.map(MaterialLibrary.key) ?? "-") + (isBodySkin && greyBody ? "|grey" : "")
            if appliedKeys[i] == key && !(paletteChanged && s.isSkinPatch) { continue }
            appliedKeys[i] = key
            let kinds = submeshKinds[i]
            let mats: [RealityKit.Material] = kinds.map { kind in
                if mineralFinish {
                    if kind == "obsidian", let obsidian { return obsidian.material }
                    if isBodySkin || s.tissue == .eye { return lib.material(kind: kind) }
                    if let tint { return lib.material(kind: kind, tint: tint) }
                    let neutral: UInt32 = kind == "bone" ? 0x777D81 : kind == "muscle" ? 0x383C40 : 0x555A5C
                    return lib.material(kind: "mineral", tint: UIColor(hex: neutral))
                }
                if isBodySkin {
                    if greyBody && (kind == "skin" || kind == "lips" || kind == "face") { return lib.material(kind: kind, tint: Theme.uiSkinGrey) }
                    return lib.material(kind: kind)
                }
                guard let tint, !MaterialLibrary.fixedKinds.contains(kind) else { return lib.material(kind: kind) }
                // a muscle's tendon takes a paler tint; a structure with no belly (a tendon, ligament or tract
                // such as the iliotibial tract) the full one
                if kind == "tendon" && kinds.contains("muscle") { return lib.material(kind: kind, tint: tint.mixed(with: Theme.uiTendon, amount: 0.55)) }
                return lib.material(kind: kind, tint: tint)
            }
            if !mats.isEmpty { entities[i].model?.materials = mats }
        }
    }

    /// Every skin patch currently opened (selection, exercise, user cutaways, reveal-all).
    var activeCuts: Set<String> {
        guard let planner, planner.hasSkin else { return [] }
        if presentation == .anatomy && revealAll { return Set(planner.patches.map(\.id)) }
        if let obsidian, isolated == nil {
            if presentation == .exercise { return exerciseCutaway ? focusCuts : [] }
            if presentation == .body, let id = focusStructure?.id,
               obsidian.field.regions.contains(where: { $0.id == id }) { return [] }
        }
        return userCuts.union(focusCuts)
    }

    /// Depth actually peeled: a deep selection peels what lies above it (the skin still covers
    /// everything outside the cutaway).
    private var effectivePeel: Int {
        if let s = focusStructure, s.layer > 1, presentation != .anatomy { return s.layer - 1 }
        return peelDepth
    }

    private func applyVisibility() {
        let cuts = activeCuts
        let anyCut = !cuts.isEmpty || !hasSkin
        // only the anatomy near an open cutaway is drawn; the rest stays under the skin
        var cutBoxes: [AABB] = []
        if hasSkin && !(presentation == .anatomy && revealAll) {
            cutBoxes = cuts.compactMap { id in indexById[id].flatMap { structures[$0]?.bounds.expanded(by: 0.03) } }
        }
        let peel = effectivePeel
        let selected = focusStructure?.id
        let aside = focusStructure?.stepAside ?? []
        for i in entities.indices {
            guard let s = structures[i] else { continue }
            var visible: Bool
            if s.isSkinPatch {
                visible = !cuts.contains(s.id)
            } else if s.tissue == .skin {
                visible = true                                       // head
            } else if s.tissue == .eye {
                visible = hasSkin || hasSculptedHead || peelDepth == 0
            } else if !anyCut {
                visible = false                                      // fully covered: skip the anatomy
            } else if !cutBoxes.isEmpty && s.id != selected && !cutBoxes.contains(where: { $0.intersects(s.bounds) }) {
                visible = false
            } else if s.tissue == .bone {
                visible = showBones
            } else if isDeepClay(s) {
                visible = xrayIds.contains(s.id) || s.id == selected
            } else {
                visible = s.layer == 0 || s.layer > peel || s.id == selected
            }
            if aside.contains(s.id) { visible = false }       // over a mostly covered selection: step aside
            if let iso = isolated {
                if s.isSkinPatch { visible = false } else if s.tissue != .bone && s.tissue != .eye && s.tissue != .skin { visible = iso.contains(s.id) }
            }
            entities[i].isEnabled = visible
        }
        if isClayPack { applyXray() }
    }

    /// Clay athlete: the surface (muscles and the unlabelled body) turns translucent while a deep muscle is drawn.
    private func applyXray() {
        let on = entities.indices.contains { i in structures[i].map { isDeepClay($0) } == true && entities[i].isEnabled }
        guard on != xrayOn else { return }
        xrayOn = on
        for i in entities.indices {
            guard let s = structures[i], !isDeepClay(s) else { continue }
            if on { entities[i].components.set(OpacityComponent(opacity: 0.28)) } else { entities[i].components.remove(OpacityComponent.self) }
        }
        applyLight()
    }

    // MARK: - Cutaways

    /// Show a structure through the skin: open the patches over it and grey the rest of the body.
    func reveal(selected id: String?) {
        focusStructure = id.flatMap { catalog?[$0] }
        if let s = focusStructure, let planner { focusCuts = planner.patches(over: s) } else { focusCuts = [] }
        greyBody = focusStructure != nil
        applyVisibility()
        applyMaterials()
    }

    /// Show several structures through the skin (an exercise's movers, both sides).
    func reveal(structures ids: [String]) {
        focusStructure = nil
        focusCuts = planner?.patches(overAll: ids) ?? []
        greyBody = !ids.isEmpty
        applyVisibility()
        applyMaterials()
    }

    func openCut(_ patchId: String) {
        userCuts.insert(patchId)
        applyVisibility()
    }

    func restoreSkin() {
        userCuts = []
        revealAll = false
        peelDepth = 0
        applyVisibility()
    }

    func isVisible(_ id: String) -> Bool {
        guard let i = indexById[id] else { return false }
        return entities[i].isEnabled
    }

    // MARK: - Camera

    func animate(to target: OrbitState, duration: Float = 0.85) {
        animation = (orbit, target.clamped(), 0, max(duration, 0.01))
    }

    func resetView() { animate(to: .fullBody) }

    func showFront() { animate(to: OrbitState(target: orbit.target, yaw: 0, pitch: orbit.pitch, distance: orbit.distance)) }

    func showBack() { animate(to: OrbitState(target: orbit.target, yaw: .pi, pitch: orbit.pitch, distance: orbit.distance)) }

    var isShowingBack: Bool { cos(orbit.yaw) < 0 }

    func turnRound() { isShowingBack ? showFront() : showBack() }

    /// Fly to one structure, looking along the tapped surface normal when we have it.
    func focus(on id: String, normal: SIMD3<Float>? = nil) {
        guard let s = catalog?[id] else { return }
        let n = normal ?? SIMD3<Float>(s.center[0] * 0.6, 0.15, s.facesBack ? -1 : 1)
        animate(to: OrbitState.focus(on: s.centerVector, radius: s.radius, normal: n, fovDegrees: fieldOfView))
    }

    /// Frame several structures (e.g. every muscle an exercise uses).
    func focus(onIds ids: [String], preferBack: Bool? = nil) {
        guard let index = catalog else { return }
        let ss = ids.compactMap { index[$0] }
        guard !ss.isEmpty else { return }
        var lo = SIMD3<Float>(repeating: .greatestFiniteMagnitude)
        var hi = SIMD3<Float>(repeating: -.greatestFiniteMagnitude)
        var back = 0
        for s in ss {
            let b = s.bounds
            lo = SIMD3(min(lo.x, b.min.x), min(lo.y, b.min.y), min(lo.z, b.min.z))
            hi = SIMD3(max(hi.x, b.max.x), max(hi.y, b.max.y), max(hi.z, b.max.z))
            if s.facesBack { back += 1 }
        }
        let center = (lo + hi) * 0.5
        let radius = vlength(hi - lo) * 0.5
        let fromBack = preferBack ?? (back * 2 > ss.count)
        animate(to: OrbitState.focus(on: center, radius: radius, normal: SIMD3(0.25, 0.12, fromBack ? -1 : 1), fovDegrees: fieldOfView))
    }

    private func tick(_ dt: Float) {
        clock += Double(dt)
        tickLight(dt)
        if exploring { tickExplore(dt); return }
        if var a = animation {
            a.t += dt / a.duration
            if a.t >= 1 {
                orbit = a.to
                animation = nil
            } else {
                orbit = OrbitState.lerp(a.from, a.to, easeInOut(a.t))
                animation = a
            }
            applyCamera()
        }
    }

    private func applyCamera() {
        if exploring { applyExploreCamera(); return }
        let eye = orbit.eye
        // shift framing so the subject sits above any sheet covering the bottom of the screen
        let forward = vnormalize(orbit.target - eye)
        let right = vnormalize(vcross(forward, SIMD3<Float>(0, 1, 0)))
        let up = vcross(right, forward)
        let shift = up * (orbit.distance * tan(fieldOfView * .pi / 360) * 2 * verticalBias)
        camera.look(at: orbit.target - shift, from: eye - shift, relativeTo: nil)
        lightRig.orientation = simd_quatf(angle: orbit.yaw, axis: SIMD3<Float>(0, 1, 0))
    }

    // MARK: - Explore

    /// The circle's radius as a fraction of half the view's height (ExploreOverlay draws the same circle): about a
    /// fifth of the height, narrower on a phone held upright.
    var exploreCircle: Float {
        let w = Float(max(arView.bounds.width, 1)), h = Float(max(arView.bounds.height, 1))
        return min(0.18 * h, 0.34 * w) / (h / 2)
    }

    /// Metres on the body per screen point at the explore camera's distance (dragging keeps the body under the finger).
    private var exploreMetresPerPoint: Float {
        2 * tan(fieldOfView * .pi / 360) * exCur.distance / Float(max(arView.bounds.height, 1))
    }

    var canExplore: Bool { isClayPack && isLoaded }

    func beginExplore() {
        guard canExplore, !exploring else { return }
        if exploreRig == nil, let meshes = packMeshes {
            let index = catalog
            exploreRig = ExploreRig(meshes: meshes, structure: { index?[$0] })
        }
        guard let rig = exploreRig else { return }
        if exploreSamples == nil, let meshes = packMeshes, let index = catalog {
            // the probe's points, once a body (a tenth of a second): surface muscles count, the bare skin hides
            Task.detached(priority: .userInitiated) {
                let smp = ExploreSamples(meshes: meshes) { id in
                    guard let s = index[id], s.layer == 0 else { return nil }
                    return s.tissue == .muscle
                }
                await MainActor.run { [weak self] in
                    guard let self, self.exploreRig != nil else { return }
                    self.exploreSamples = smp
                    self.exDirty = true
                }
            }
        }
        animation = nil
        let off = orbit.eye - orbit.target
        let yaw = atan2(off.x, off.z)
        exCur = ExploreState(yaw: yaw, y: orbit.target.y, distance: max((off.x * off.x + off.z * off.z).squareRoot(), 0.6),
                             pivot: SIMD2(orbit.target.x, orbit.target.z))
        exGoal = rig.start(yaw: yaw, circle: exploreCircle, fovDegrees: fieldOfView)
        exAuto = true
        exLeg = sin(yaw) < 0 ? -1 : 1
        exFocus.reset()
        exDirty = true
        exploring = true
        xrayIds = []
        applyVisibility()
        applyExploreCamera()
    }

    /// Leaving: the camera glides back out to the whole body from the side it is on.
    func endExplore() {
        guard exploring else { return }
        exploring = false
        if let rig = exploreRig {
            let cam = rig.camera(exCur)
            let off = cam.eye - cam.target
            orbit = OrbitState(target: cam.target, yaw: exCur.yaw, pitch: asin(clampf(off.y / max(vlength(off), 1e-3), -0.9, 0.9)),
                               distance: vlength(off)).clamped()
        }
        animate(to: OrbitState(target: OrbitState.fullBody.target, yaw: exCur.yaw, pitch: OrbitState.fullBody.pitch,
                               distance: OrbitState.fullBody.distance))
        applyCamera()
    }

    /// Back to the middle of the body, at the usual distance.
    func recentreExplore() {
        guard let rig = exploreRig else { return }
        exGoal.pivot = rig.axis
        exGoal.distance = rig.defaultDistance(circle: exploreCircle, fovDegrees: fieldOfView)
        exAuto = true
    }

    private func tickExplore(_ dt: Float) {
        guard let rig = exploreRig else { return }
        exLeg = ExploreRig.legSide(yaw: exCur.yaw, current: exLeg)
        var goal = exGoal
        goal.pivot = rig.pivot(for: ExploreState(yaw: exCur.yaw, y: exCur.y, distance: exCur.distance, pivot: exGoal.pivot), auto: exAuto, leg: exLeg)
        let next = ExploreRig.step(exCur, toward: goal, dt: dt)
        let moved = abs(next.yaw - exCur.yaw) + abs(next.y - exCur.y) + abs(next.distance - exCur.distance)
            + abs(next.pivot.x - exCur.pivot.x) + abs(next.pivot.y - exCur.pivot.y) > 1e-5
        exCur = next
        if moved { exDirty = true; applyExploreCamera() }
        // look again at what is in the circle, about ten times a second while the camera moves (off the main thread)
        exProbeClock += dt
        guard exDirty, !exProbing, exProbeClock > 0.1, let samples = exploreSamples else { return }
        exDirty = false
        exProbing = true
        exProbeClock = 0
        let cam = rig.camera(exCur), circle = exploreCircle, fov = fieldOfView
        Task.detached(priority: .userInitiated) {
            let r = samples.probe(eye: cam.eye, target: cam.target, fovDegrees: fov, circle: circle)
            await MainActor.run { [weak self] in self?.finishProbe(r.hits, r.rays) }
        }
    }

    private func finishProbe(_ hits: [String?], _ rays: [ExploreProbe.Ray]) {
        exProbing = false
        guard exploring else { return }
        if exFocus.update(hits: hits, rays: rays) { onExploreFocus?(exFocus.ids, exFocus.scores) }
    }

    private func applyExploreCamera() {
        guard let rig = exploreRig else { return }
        let cam = rig.camera(exCur)
        camera.look(at: cam.target, from: cam.eye, relativeTo: nil)
        lightRig.orientation = simd_quatf(angle: exCur.yaw, axis: SIMD3<Float>(0, 1, 0))
    }

    // MARK: - Gestures

    @objc private func handlePan(_ g: UIPanGestureRecognizer) {
        let d = g.translation(in: arView)
        g.setTranslation(.zero, in: arView)
        if exploring {
            // turn round the body and move along it, with the body under the finger
            if g.state == .began { onExploreMove?() }
            exGoal.yaw -= Float(d.x) * 2 * .pi * 0.8 / Float(max(arView.bounds.height, 1))
            exGoal.y += Float(d.y) * exploreMetresPerPoint
            if let rig = exploreRig { exGoal = rig.clamped(exGoal) }
            return
        }
        animation = nil
        orbit.yaw -= Float(d.x) * 0.0065
        orbit.pitch = clampf(orbit.pitch + Float(d.y) * 0.005, -1.1, 1.1)
        let step = Int((orbit.yaw / (.pi / 4)).rounded(.down))
        if step != lastYawStep { lastYawStep = step; Haptics.soft() }
        applyCamera()
    }

    @objc private func handlePan2(_ g: UIPanGestureRecognizer) {
        let d = g.translation(in: arView)
        g.setTranslation(.zero, in: arView)
        if exploring {
            // shift the view sideways and up and down
            let m = exploreMetresPerPoint, yaw = exGoal.yaw
            exGoal.pivot -= SIMD2<Float>(cos(yaw), -sin(yaw)) * (Float(d.x) * m)
            exGoal.y += Float(d.y) * m
            if let rig = exploreRig { exGoal = rig.clamped(exGoal) }
            return
        }
        animation = nil
        let right = SIMD3<Float>(cos(orbit.yaw), 0, -sin(orbit.yaw))
        let k = orbit.distance * 0.0016
        orbit.target += (-right * Float(d.x) + SIMD3<Float>(0, 1, 0) * Float(d.y)) * k
        orbit.target.y = clampf(orbit.target.y, 0, 1.85)
        applyCamera()
    }

    @objc private func handlePinch(_ g: UIPinchGestureRecognizer) {
        guard g.scale > 0 else { return }
        if exploring {
            exGoal.distance /= Float(g.scale)
            g.scale = 1
            if let rig = exploreRig { exGoal = rig.clamped(exGoal) }
            return
        }
        animation = nil
        orbit.distance = clampf(orbit.distance / Float(g.scale), 0.18, 7.5)
        g.scale = 1
        applyCamera()
    }

    @objc private func handleDoubleTap(_ g: UITapGestureRecognizer) {
        if exploring { recentreExplore(); return }
        resetView()
    }

    @objc private func handleTap(_ g: UITapGestureRecognizer) {
        guard let picker else { return }
        let p = g.location(in: arView)
        guard let ray = arView.ray(through: p) else { return }
        let visible = entities.map(\.isEnabled)
        let structs = structures
        let peel = effectivePeel
        let selected = focusStructure?.id
        let isolatedSet = isolated
        let bones = showBones
        let aside = focusStructure?.stepAside ?? []
        let clay = isClayPack
        // x-ray: a deep muscle drawn through the translucent clay takes the tap before the surface in front of it
        if xrayOn, let deep = picker.pick(origin: ray.origin, direction: ray.direction, isPickable: { i, _ in
            guard i < structs.count, let s = structs[i] else { return false }
            return s.layer > 0 && s.tissue == .muscle && i < visible.count && visible[i]
        }) {
            Haptics.select()
            onPick?(deep.id, deep)
            return
        }
        // The skin never takes the tap: the ray goes through it to the first anatomical structure
        // shown (or lying under the skin) at the current depth. A bone in front blocks the tap.
        let anatomy = picker.pick(origin: ray.origin, direction: ray.direction) { i, _ in
            guard i < structs.count, let s = structs[i] else { return false }
            if aside.contains(s.id) { return false }
            // clay athlete: a deep muscle is picked only while it is drawn
            if clay && s.layer > 0 && s.tissue == .muscle { return i < visible.count && visible[i] }
            if let iso = isolatedSet { return i < visible.count && visible[i] && iso.contains(s.id) }
            switch s.tissue {
            case .bone: return bones
            case .muscle, .connective: return s.layer == 0 || s.layer > peel || s.id == selected
            default: return false
            }
        }
        // the sculpted head, and the clay athlete's unlabelled skin (head, hands, feet), block a tap behind them
        let head = picker.pick(origin: ray.origin, direction: ray.direction) { i, id in (id == "head" || id == "clay_body") && i < visible.count && visible[i] }
        if presentation == .anatomy && hasSkin && !revealAll {
            let skin = picker.pick(origin: ray.origin, direction: ray.direction) { i, id in
                i < visible.count && visible[i] && id.hasPrefix("skin_") && id != "skin_body"
            }
            if let sk = skin, sk.distance < (anatomy?.distance ?? .greatestFiniteMagnitude) - 1e-4,
               sk.distance < (head?.distance ?? .greatestFiniteMagnitude) {
                Haptics.tick()
                openCut(sk.id)
                return
            }
        }
        var hit = anatomy
        if let h = hit, structs[h.meshIndex]?.tissue == .bone { hit = nil }
        if let h = hit, let hd = head, hd.distance < h.distance { hit = nil }
        if hit != nil { Haptics.select() }
        // explore: the tapped muscle comes to the middle of the circle
        if exploring, let h = hit, let rig = exploreRig {
            let (goal, auto) = rig.centre(on: h.point, normal: h.normal, group: structs[h.meshIndex]?.group, from: exGoal, currentYaw: exCur.yaw)
            exGoal = goal
            exAuto = auto
            if auto && h.point.y < rig.hipY { exLeg = h.point.x >= rig.axis.x ? 1 : -1 }
        }
        onPick?(hit?.id, hit)
    }
}
