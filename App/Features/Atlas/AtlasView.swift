import SwiftUI
import BodyXCore

/// Home: the sculpture is the navigation. Tap a muscle → it glows, the camera flies in,
/// a glass sheet explains it and lists what trains it.
struct AtlasView: View {
    @EnvironmentObject private var app: AppModel
    @ObservedObject var sculpture: SculptureController
    @State private var showSearch = false
    @State private var showAbout = false
    @State private var detent: PresentationDetent = .height(330)

    private var sheetBinding: Binding<Bool> {
        Binding(get: { app.selectedId != nil }, set: { if !$0 { app.select(nil, fly: false) } })
    }

    private var targetSheetBinding: Binding<Bool> {
        Binding(get: { app.selectedTarget != nil }, set: { if !$0 { app.selectTarget(nil) } })
    }

    private var heroAssets: HeroAssets? { app.atlasMode == .hero ? app.hero : nil }

    private var exerciseBinding: Binding<Exercise?> {
        Binding(get: { app.selectedExercise }, set: { if $0 == nil { app.showExercise(nil) } })
    }

    /// Exercise mode with nothing chosen yet: the picker.
    private var exercisePickerBinding: Binding<Bool> {
        Binding(get: { heroAssets == nil && sculpture.presentation == .exercise && app.selectedExercise == nil && app.selectedId == nil },
                set: { if !$0 && app.selectedExercise == nil { sculpture.presentation = .body } })
    }

    var body: some View {
        ZStack(alignment: .top) {
            if let hero = heroAssets {
                LinearGradient(colors: [Theme.plaster, Color(hex: 0xE3E6EA)], startPoint: .top, endPoint: .bottom)
                    .ignoresSafeArea()
                HeroView(assets: hero, bottomInset: app.selectedTarget == nil ? 0 : 330)
                    .padding(.top, 70)
                    .ignoresSafeArea(edges: .bottom)
            } else {
                SculptureView(controller: sculpture)
                    .ignoresSafeArea()
                    .accessibilityLabel("Interactive 3D muscle sculpture. Use the Muscles list for a non-visual alternative.")

                if !sculpture.isLoaded {
                    LoadingSculpture(progress: sculpture.loadProgress, error: sculpture.loadError ?? app.loadError)
                }
            }

            if app.exploring && heroAssets == nil {
                ExploreOverlay(sculpture: sculpture)
                    .environment(\.colorScheme, .dark)
            } else {
            VStack(spacing: 0) {
                topBar
                if heroAssets == nil && sculpture.isLoaded {
                    presentationPicker
                        .padding(.top, 8)
                }
                HStack(alignment: .top) {
                    Spacer()
                    toolColumn
                }
                .padding(.trailing, 14)
                .padding(.top, 10)
                Spacer()
                if app.selectedId == nil && app.selectedTarget == nil && app.selectedExercise == nil
                    && sculpture.presentation != .exercise && (heroAssets != nil || sculpture.isLoaded) {
                    groupChips
                        .padding(.bottom, 12)
                }
            }
            .environment(\.colorScheme, showingObsidian ? .dark : .light)
            }
        }
        .sheet(isPresented: sheetBinding) {
            if let id = app.selectedId {
                StructureSheet(structureId: id)
                    .environmentObject(app)
                    .presentationDetents([.height(330), .medium, .large], selection: $detent)
                    .presentationBackgroundInteraction(.enabled(upThrough: .medium))
                    .presentationCornerRadius(30)
                    .presentationDragIndicator(.visible)
            }
        }
        .sheet(isPresented: targetSheetBinding) {
            if let t = app.selectedTarget {
                TargetSheet(targetId: t)
                    .environmentObject(app)
                    .presentationDetents([.height(330), .medium, .large], selection: $detent)
                    .presentationBackgroundInteraction(.enabled(upThrough: .medium))
                    .presentationCornerRadius(30)
                    .presentationDragIndicator(.visible)
            }
        }
        .sheet(item: exerciseBinding) { e in
            NavigationStack {
                ExerciseDetailView(exercise: e, embedsSculpture: false)
                    .toolbar {
                        ToolbarItem(placement: .topBarLeading) {
                            Button("Exercises") { app.showExercise(nil) }
                        }
                    }
            }
            .environmentObject(app)
            .presentationDetents([.height(330), .medium, .large], selection: $detent)
            .presentationBackgroundInteraction(.enabled(upThrough: .medium))
            .presentationCornerRadius(30)
            .presentationDragIndicator(.visible)
        }
        .sheet(isPresented: exercisePickerBinding) {
            ExercisePicker(title: "Show an exercise") { e in app.showExercise(e) }
                .environmentObject(app)
                .presentationDetents([.medium, .large])
                .presentationBackgroundInteraction(.enabled(upThrough: .medium))
                .presentationCornerRadius(30)
        }
        .sheet(isPresented: $showSearch) {
            SearchView().environmentObject(app)
        }
        .sheet(isPresented: $showAbout) {
            AboutView().environmentObject(app)
        }
        .onDisappear {
            // other screens share the sculpture: leave explore when the atlas goes
            if app.exploring { app.exploring = false }
        }
        .onChange(of: app.selectedId) { _, newValue in
            sculpture.verticalBias = newValue == nil ? 0 : 0.2
        }
        .onAppear {
            sculpture.verticalBias = app.selectedId == nil ? 0 : 0.2
            app.paintSelection()
            let model = app
            sculpture.onPick = { [weak model] id, hit in
                guard let model else { return }
                if let id {
                    model.select(id, normal: hit?.normal)
                } else if model.selectedId != nil {
                    model.select(nil, fly: false)
                }
            }
        }
    }

    // MARK: - Pieces

    private var showingObsidian: Bool { app.variant.isObsidian && heroAssets == nil }

    private var topBar: some View {
        HStack(alignment: .center) {
            VStack(alignment: .leading, spacing: 2) {
                Text("BodyX").font(showingObsidian ? .system(size: 30, weight: .bold) : Theme.display(32))
                Text(heroAssets != nil
                     ? "STUDIO · \(app.hero?.manifest.regions.filter(\.visible).count ?? 0) MUSCLES"
                     : "\(showingObsidian ? "OBSIDIAN" : "ATLAS") · \(app.catalog?.structures.filter { $0.tissue == .muscle }.count ?? 0) MUSCLES")
                    .font(Theme.mono(10, weight: .medium)).tracking(1.8)
                    .foregroundStyle(showingObsidian ? Color(white: 0.74) : Theme.secondaryText)
            }
            Spacer()
            Button { showSearch = true } label: {
                Image(systemName: "magnifyingglass").font(.system(size: 17, weight: .semibold))
                    .frame(width: 44, height: 44)
            }
            .glassCapsule()
            .accessibilityLabel("Search muscles and exercises")
            Button { showAbout = true } label: {
                Image(systemName: "info").font(.system(size: 16, weight: .semibold))
                    .frame(width: 44, height: 44)
            }
            .glassCapsule()
            .accessibilityLabel("About and credits")
        }
        .foregroundStyle(showingObsidian ? Color.white : Theme.ink)
        .padding(.horizontal, 18)
        .padding(.top, 8)
    }

    @ViewBuilder
    private var toolColumn: some View {
        if heroAssets != nil {
            VStack(spacing: 6) {
                ToolButton(icon: "rotate.3d", label: "Interactive 3D anatomy") {
                    app.selectTarget(nil)
                    app.atlasMode = .sculpture
                }
                ToolButton(icon: "arrow.counterclockwise", label: "Reset view") {
                    app.selectTarget(nil)
                }
            }
            .padding(6)
            .glassSurface(cornerRadius: 28)
            .foregroundStyle(showingObsidian ? Color.white : Theme.ink)
        } else {
            sculptureTools
        }
    }

    /// Body · Anatomy · Exercise: three presentations of the same anatomical model.
    private var presentationPicker: some View {
        Picker("View", selection: Binding(get: { sculpture.presentation }, set: { p in
            app.select(nil, fly: false)
            if p != .exercise { app.showExercise(nil) }
            sculpture.presentation = p
        })) {
            ForEach(SculptureController.Presentation.allCases) { p in
                if p != .body || sculpture.hasSkin { Text(p.title).tag(p) }
            }
        }
        .pickerStyle(.segmented)
        .frame(width: 280)
        .padding(4)
        .glassSurface(cornerRadius: 14)
        .accessibilityLabel("View: body, anatomy or exercise")
    }

    private var sculptureTools: some View {
        VStack(spacing: 6) {
            if sculpture.presentation == .anatomy && sculpture.hasSkin {
                ToolButton(icon: sculpture.revealAll ? "eye.fill" : "eye", label: sculpture.revealAll ? "Cover with skin" : "Reveal all muscles") {
                    sculpture.revealAll.toggle()
                }
                if !sculpture.userCuts.isEmpty || sculpture.revealAll {
                    ToolButton(icon: "bandage", label: "Restore skin") { sculpture.restoreSkin() }
                }
            }
            if showingObsidian && sculpture.presentation == .exercise && app.selectedExercise != nil {
                ToolButton(icon: "square.3.layers.3d", label: sculpture.exerciseCutaway ? "Show surface" : "Open cutaways") {
                    sculpture.exerciseCutaway.toggle()
                }
            }
            if app.hero != nil {
                ToolButton(icon: "photo.artframe", label: "Studio view") {
                    app.select(nil, fly: false)
                    app.atlasMode = .hero
                }
            }
            if app.hasMuscleMap && sculpture.presentation != .exercise {
                // the muscle map: every muscle (or group) in its own colour, like an anatomy chart
                Menu {
                    Picker("Muscle map", selection: $app.muscleMap) {
                        Text("No colours").tag(AppModel.MuscleMap.off)
                        Text("Each muscle").tag(AppModel.MuscleMap.muscles)
                        Text("Muscle groups").tag(AppModel.MuscleMap.groups)
                    }
                } label: {
                    Image(systemName: app.muscleMap == .off ? "paintpalette" : "paintpalette.fill")
                        .font(.system(size: 17, weight: .semibold))
                        .frame(width: 44, height: 44)
                }
                .accessibilityLabel("Muscle map: \(app.muscleMap == .off ? "off" : app.muscleMap == .muscles ? "each muscle" : "muscle groups")")
            }
            if app.variant.isClay && sculpture.canExplore && sculpture.presentation != .exercise {
                // explore: walk round the body close up; only the muscles in the circle light up
                ToolButton(icon: "scope", label: "Explore: walk round the body, the muscles in the circle light up") {
                    app.exploring = true
                }
            }
            ToolButton(icon: sculpture.isShowingBack ? "person.fill.turn.left" : "person.fill.turn.right",
                       label: sculpture.isShowingBack ? "Show front" : "Show back") {
                sculpture.isShowingBack ? sculpture.showFront() : sculpture.showBack()
            }
            Menu {
                Picker("Depth", selection: $sculpture.peelDepth) {
                    Text("Surface").tag(0)
                    Text("Peel one layer").tag(1)
                    Text("Peel two layers").tag(2)
                    Text("Peel three layers").tag(3)
                    Text("Deepest").tag(4)
                }
            } label: {
                Image(systemName: sculpture.peelDepth == 0 ? "square.3.layers.3d" : "square.3.layers.3d.down.right")
                    .font(.system(size: 17, weight: .semibold))
                    .frame(width: 44, height: 44)
            }
            .accessibilityLabel("Muscle layers")
            ToolButton(icon: sculpture.showBones ? "figure.walk" : "figure.walk.motion", label: sculpture.showBones ? "Hide skeleton" : "Show skeleton") {
                sculpture.showBones.toggle()
            }
            Menu {
                ForEach(AppModel.ModelVariant.available) { v in
                    Button {
                        Task { await app.switchModel(to: v) }
                    } label: {
                        Label("\(v.title) — \(v.subtitle)", systemImage: app.variant == v ? "checkmark" : (v == .athlete || v == .clay ? "figure.strengthtraining.traditional" : v == .clayWoman ? "figure.stand.dress" : "figure.stand"))
                    }
                }
            } label: {
                Image(systemName: "person.2.crop.square.stack")
                    .font(.system(size: 17, weight: .semibold))
                    .frame(width: 44, height: 44)
            }
            .accessibilityLabel("Choose model: \(app.variant.title)")
            ToolButton(icon: "arrow.counterclockwise", label: "Reset view") {
                sculpture.isolate(nil)
                sculpture.resetView()
            }
        }
        .padding(6)
        .glassSurface(cornerRadius: 28)
        .foregroundStyle(showingObsidian ? Color.white : Theme.ink)
    }

    private var groupChips: some View {
        ScrollView(.horizontal, showsIndicators: false) {
            HStack(spacing: 8) {
                ForEach(["chest", "shoulders", "lats", "traps", "biceps", "triceps", "abs", "glutes", "quads", "hamstrings", "calves"], id: \.self) { g in
                    Button {
                        app.selectGroup(g)
                    } label: {
                        Text(BodyGroup.named(g).name)
                            .font(.system(size: 14, weight: .semibold))
                            .padding(.horizontal, 14).padding(.vertical, 10)
                    }
                    .glassCapsule()
                    .foregroundStyle(showingObsidian ? Color.white : Theme.ink)
                }
            }
            .padding(.horizontal, 16)
        }
    }
}

struct ToolButton: View {
    let icon: String
    let label: String
    let action: () -> Void
    var body: some View {
        Button(action: action) {
            Image(systemName: icon).font(.system(size: 17, weight: .semibold)).frame(width: 44, height: 44)
        }
        .accessibilityLabel(label)
    }
}

struct LoadingSculpture: View {
    let progress: Double
    let error: String?
    var body: some View {
        VStack(spacing: 14) {
            Spacer()
            if let error {
                Image(systemName: "exclamationmark.triangle").font(.largeTitle)
                Text("The sculpture could not load").font(Theme.display(22))
                Text(error).font(.footnote).foregroundStyle(Theme.secondaryText).multilineTextAlignment(.center)
            } else {
                Text("Sculpting").font(Theme.display(26))
                ProgressView(value: progress)
                    .tint(Theme.ember)
                    .frame(width: 180)
                Text("\(Int(progress * 100))%  ·  hundreds of structures from real anatomy")
                    .font(Theme.mono(11)).foregroundStyle(Theme.secondaryText)
            }
            Spacer()
        }
        .padding(30)
        .frame(maxWidth: .infinity, maxHeight: .infinity)
        .background(Theme.plaster.opacity(0.85))
    }
}
