import SwiftUI
import BodyXCore

/// Home: the body is the way in. Tap a muscle and it lights up, the camera comes closer and its page opens under it.
/// The bar at the top changes the view: the body, the map of every muscle in its own colour, or explore, where only
/// the muscles in a circle light up as you walk round.
struct AtlasView: View {
    @EnvironmentObject private var app: AppModel
    @ObservedObject var sculpture: SculptureController
    @State private var extra: Extra?
    @State private var detent: PresentationDetent = AtlasView.low

    static let low = PresentationDetent.height(330)
    enum Mode: Hashable { case body, map, explore }
    /// Pages of the sheet that are not about a part of the body.
    enum Extra: Hashable { case search, about }

    private var mode: Binding<Mode> {
        Binding(get: { app.exploring ? .explore : app.muscleMap == .off ? .body : .map }, set: { m in
            if m != .explore { app.exploring = false }
            app.muscleMap = m == .map ? .muscles : .off
            if m == .explore { app.exploring = true }
        })
    }

    private var sheet: Binding<Bool> {
        Binding(get: { extra != nil || app.page != nil }, set: { if !$0 { extra = nil; app.closePage() } })
    }

    var body: some View {
        ZStack(alignment: .top) {
            Theme.background.ignoresSafeArea()
            if let hero = app.heroShown {
                HeroView(assets: hero, bottomInset: app.selectedTarget == nil ? 0 : 330)
                    .padding(.top, 70)
                    .ignoresSafeArea(edges: .bottom)
            } else {
                SculptureView(controller: sculpture)
                    .ignoresSafeArea()
                    .accessibilityLabel("The body in 3D. The groups below and the search list every muscle.")
                if !sculpture.isLoaded {
                    LoadingSculpture(progress: sculpture.loadProgress, error: sculpture.loadError ?? app.loadError)
                }
            }
            if app.exploring { ExploreOverlay(sculpture: sculpture) }
            // the body passes behind the top bar: it fades out there
            LinearGradient(colors: [Theme.bottom.opacity(0.9), Theme.bottom.opacity(0)], startPoint: .top, endPoint: .bottom)
                .frame(height: 120)
                .ignoresSafeArea(edges: .top)
                .allowsHitTesting(false)
            VStack(spacing: 12) {
                topBar
                if app.variant.isClay && sculpture.isLoaded {
                    Segments(options: [(Mode.body, "Body"), (Mode.map, "Map"), (Mode.explore, "Explore")], selection: mode)
                        .frame(maxWidth: 340)
                }
                HStack(alignment: .top) {
                    Spacer()
                    tools
                }
                Spacer()
                if sculpture.isLoaded && !app.exploring && app.page == nil { bottomBar }
            }
            .padding(.horizontal, 16)
            .padding(.top, 8)
        }
        .sheet(isPresented: sheet) {
            sheetContent
                .environmentObject(app)
                .tint(Theme.main)
                .presentationDetents([AtlasView.low, .medium, .large], selection: $detent)
                .presentationBackgroundInteraction(.enabled(upThrough: .medium))
                .presentationCornerRadius(32)
                .presentationDragIndicator(.visible)
                .presentationBackground(Theme.bottom.opacity(0.94))
        }
        .onAppear {
            settle()
            app.paintSelection()
            let model = app
            sculpture.onPick = { [weak model] id, hit in
                guard let model else { return }
                if let id { model.select(id, normal: hit?.normal) } else { model.closePage() }
            }
        }
        .onDisappear {
            // the other screens show the same body: they start from the plain one
            sculpture.verticalBias = 0
            sculpture.covered = (0, 0)
            if app.exploring { app.exploring = false }
        }
        .onChange(of: app.page) { _, page in
            if page != nil { extra = nil; if detent == .large { detent = AtlasView.low } }
            settle()
        }
    }

    /// The body moves up when a page covers the bottom of the screen: the bars above it and the resting sheet below.
    private func settle() {
        let open = app.page != nil && !app.exploring
        sculpture.verticalBias = open ? 0.2 : 0
        sculpture.covered = open ? (112, 346) : (0, 0)
    }

    @ViewBuilder
    private var sheetContent: some View {
        if let extra {
            switch extra {
            case .search: SearchView(onPick: open) { self.extra = nil }
            case .about: AboutView { self.extra = nil }
            }
        } else if let page = app.page {
            NavigationStack {
                Group {
                    switch page {
                    case .muscle(let id): MusclePage(structureId: id)
                    case .group(let g): GroupPage(group: g)
                    case .exercise(let id): if let e = app.library?.exercisesById[id] { ExerciseDetailView(exercise: e) }
                    case .target(let id): TargetSheet(targetId: id)
                    }
                }
                .toolbar {
                    ToolbarItem(placement: .topBarTrailing) {
                        Button { app.closePage() } label: { Image(systemName: "xmark").font(.system(size: 14, weight: .medium)) }
                            .accessibilityLabel("Close")
                    }
                }
                .atlasPages()
            }
            .id(page)
        }
    }

    /// Something was picked in the search: open its page in the same sheet.
    private func open(_ r: SearchResult) {
        if app.exploring { app.exploring = false }
        extra = nil
        detent = AtlasView.low
        switch r.kind {
        case .exercise: app.showExercise(app.library?.exercisesById[r.key])
        case .structure: app.select(r.key)
        case .group: app.selectGroup(r.key)
        case .target: app.select(app.litIds(forTarget: r.key).first)
        }
    }

    // MARK: - Pieces

    private var topBar: some View {
        HStack(spacing: 8) {
            Text("BodyX").font(Theme.display(19)).foregroundStyle(Theme.ink)
            Spacer()
            RoundButton(icon: "magnifyingglass", label: "Search muscles and exercises") {
                detent = .large
                extra = .search
            }
            Menu {
                Picker("Body", selection: Binding(get: { app.variant }, set: { v in Task { await app.switchModel(to: v) } })) {
                    ForEach(AppModel.ModelVariant.available) { v in Text(v.title).tag(v) }
                }
            } label: {
                RoundIcon(icon: "person")
            }
            .accessibilityLabel("Choose a body. Now: \(app.variant.title)")
        }
    }

    @ViewBuilder
    private var tools: some View {
        if app.variant.isClay {
            VStack(spacing: 8) {
                if app.exploring {
                    RoundButton(icon: "scope", label: "Back to the middle of the body") { sculpture.recentreExplore() }
                } else {
                    RoundButton(icon: "arrow.triangle.2.circlepath", label: "Turn the body round") { sculpture.turnRound() }
                    HoldButton(player: app.rep, sculpture: sculpture)
                    if app.page == nil {
                        RoundButton(icon: "arrow.counterclockwise", label: "Show the whole body") { sculpture.resetView() }
                    }
                }
            }
        } else {
            OlderModelTools(sculpture: sculpture)
        }
    }

    private var bottomBar: some View {
        VStack(spacing: 12) {
            if app.muscleMap != .off {
                Segments(options: [(AppModel.MuscleMap.muscles, "Each muscle"), (AppModel.MuscleMap.groups, "Groups")], selection: $app.muscleMap)
                    .frame(maxWidth: 300)
            }
            ScrollView(.horizontal, showsIndicators: false) {
                HStack(spacing: 8) {
                    ForEach(BodyGroup.all.filter(\.trainable)) { g in
                        Button { app.selectGroup(g.id) } label: {
                            Text(g.name).font(Theme.text(15, .medium)).foregroundStyle(Theme.ink)
                                .padding(.horizontal, 16).frame(minHeight: 44)
                                .panelCapsule()
                        }
                        .buttonStyle(.plain)
                    }
                    RoundButton(icon: "info", label: "About BodyX") { detent = .large; extra = .about }
                }
                .padding(.horizontal, 16)
            }
            .padding(.horizontal, -16)
        }
        .padding(.bottom, 12)
    }
}

struct LoadingSculpture: View {
    let progress: Double
    let error: String?
    var body: some View {
        VStack(spacing: 16) {
            Spacer()
            if let error {
                Image(systemName: "exclamationmark.triangle").font(.largeTitle)
                Text("The body could not load").font(Theme.display(17))
                Text(error).font(Theme.text(14)).foregroundStyle(Theme.soft).multilineTextAlignment(.center)
            } else {
                Text("BodyX").font(Theme.display(24))
                ProgressView(value: progress).tint(Theme.main).frame(width: 180)
                Text("Getting the body ready").font(Theme.text(14)).foregroundStyle(Theme.soft)
            }
            Spacer()
        }
        .foregroundStyle(Theme.ink)
        .padding(30)
        .frame(maxWidth: .infinity, maxHeight: .infinity)
        .background(Theme.background.ignoresSafeArea())
    }
}
