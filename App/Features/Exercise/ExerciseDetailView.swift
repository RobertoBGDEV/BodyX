import SwiftUI
import Charts
import SwiftData
import BodyXCore

/// Exercise page: which muscles work, (for flagship lifts) the Exercise Lab — scrub the rep and watch the
/// sculpture re-tint along how hard each muscle works — and what the studies say (ResearchSection), all in
/// everyday words.
struct ExerciseDetailView: View {
    @EnvironmentObject private var app: AppModel
    @Environment(\.modelContext) private var modelContext
    let exercise: Exercise
    /// Embed the sculpture at the top (Library tab). In the atlas sheet the main sculpture is visible above.
    var embedsSculpture: Bool = true

    @State private var x: Double = 0
    @State private var compareWith: Exercise?
    @State private var showComparePicker = false
    @State private var addedToWorkout = false

    private var lab: ExerciseLab? { app.library?.lab(for: exercise) }

    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 20) {
                if embedsSculpture {
                    SculptureView(controller: app.sculpture)
                        .frame(height: 360)
                        .clipShape(RoundedRectangle(cornerRadius: 26, style: .continuous))
                        .overlay(alignment: .bottomLeading) {
                            Text(lab == nil ? "Orange = the main muscles" : "Colours follow how hard each muscle works")
                                .font(Theme.mono(10.5)).padding(8).glassCapsule().padding(10)
                        }
                }
                header
                musclesSection
                if let lab {
                    LabSection(lab: lab, x: $x)
                }
                if let research = exercise.research {
                    ResearchSection(research: research)
                } else if lab == nil, let studies = app.library?.studies(for: exercise), !studies.isEmpty {
                    StudiesCard(studies: studies)
                }
                cuesSection
                actions
            }
            .padding(.horizontal, 18)
            .padding(.vertical, 16)
        }
        .background(Theme.plaster.ignoresSafeArea())
        .navigationTitle(exercise.name)
        .navigationBarTitleDisplayMode(.inline)
        .onAppear(perform: paint)
        .onChange(of: x) { _, newValue in
            if let lab { app.paint(lab: lab, at: newValue) }
        }
        .onDisappear { app.paintSelection() }
        .sheet(isPresented: $showComparePicker) {
            ExercisePicker(title: "Compare with") { picked in
                compareWith = picked
                showComparePicker = false
            }
            .environmentObject(app)
        }
        .navigationDestination(item: $compareWith) { other in
            CompareView(a: exercise, b: other)
        }
    }

    private func paint() {
        if let lab {
            if x == 0 { x = lab.phases.dropFirst().first?.focus ?? lab.range.lowerBound }
            app.paint(lab: lab, at: x)
        } else {
            app.paint(exercise: exercise)
        }
        let ids = exercise.muscles.filter { $0.role != .stabilizer }.flatMap { app.structureIds(forTarget: $0.target) }
        app.sculpture.focus(onIds: ids)
    }

    private var header: some View {
        VStack(alignment: .leading, spacing: 8) {
            Eyebrow(text: [exercise.level.capitalizedFirst, exercise.movement ?? exercise.pattern.replacingOccurrences(of: "_", with: " ")].joined(separator: " · "))
            Text(exercise.name).font(Theme.display(38)).fixedSize(horizontal: false, vertical: true)
            Text(exercise.equipmentLabel).font(.system(size: 14)).foregroundStyle(Theme.secondaryText)
            Text(exercise.summary).font(.system(size: 15)).foregroundStyle(Theme.ink).padding(.top, 2)
        }
    }

    private var musclesSection: some View {
        VStack(alignment: .leading, spacing: 10) {
            Text("Muscles worked").font(.system(size: 17, weight: .bold))
            ForEach(MuscleRole.allCases, id: \.self) { role in
                let items = exercise.muscles.filter { $0.role == role }
                if !items.isEmpty {
                    VStack(alignment: .leading, spacing: 6) {
                        Eyebrow(text: role.label)
                        ForEach(items, id: \.target) { m in
                            if let t = app.library?.targetsById[m.target] {
                                Button {
                                    let ids = app.structureIds(forTarget: t.id)
                                    app.sculpture.focus(onIds: ids)
                                    Haptics.tick()
                                } label: {
                                    HStack {
                                        VStack(alignment: .leading, spacing: 1) {
                                            Text(t.name).font(.system(size: 15, weight: .semibold)).foregroundStyle(Theme.ink)
                                            Text(t.anatomical).font(.system(size: 12)).foregroundStyle(Theme.secondaryText)
                                        }
                                        Spacer()
                                        EmphasisBars(level: MuscleRoleDisplay.level(role.weight))
                                    }
                                }
                                .buttonStyle(.plain)
                            }
                        }
                    }
                }
            }
        }
        .card()
    }

    private var cuesSection: some View {
        VStack(alignment: .leading, spacing: 10) {
            Text("How to do it well").font(.system(size: 17, weight: .bold))
            ForEach(Array(exercise.cues.enumerated()), id: \.offset) { i, cue in
                HStack(alignment: .top, spacing: 10) {
                    Text(String(format: "%02d", i + 1)).font(Theme.mono(11)).foregroundStyle(Theme.secondaryText)
                    Text(cue).font(.system(size: 14.5))
                }
            }
        }
    }

    private var actions: some View {
        HStack(spacing: 10) {
            Button { showComparePicker = true } label: {
                Label("Compare", systemImage: "rectangle.split.2x1").frame(maxWidth: .infinity)
            }
            .buttonStyle(PillButtonStyle(filled: false))
            Button {
                WorkoutActions.add(exerciseId: exercise.id, context: modelContext)
                addedToWorkout = true
                Haptics.success()
            } label: {
                Label(addedToWorkout ? "Added" : "Add to workout", systemImage: addedToWorkout ? "checkmark" : "plus").frame(maxWidth: .infinity)
            }
            .buttonStyle(EmberButtonStyle())
        }
        .padding(.top, 4)
    }
}

struct EmberButtonStyle: ButtonStyle {
    func makeBody(configuration: Configuration) -> some View {
        configuration.label
            .font(.system(size: 15, weight: .semibold))
            .padding(.horizontal, 16).padding(.vertical, 14)
            .background(Theme.ember, in: Capsule())
            .foregroundStyle(Theme.ink)
            .opacity(configuration.isPressed ? 0.8 : 1)
    }
}

// MARK: - Lab

struct LabSection: View {
    @EnvironmentObject private var app: AppModel
    let lab: ExerciseLab
    @Binding var x: Double

    private var phase: LabPhase? { lab.phase(at: x) }

    var body: some View {
        VStack(alignment: .leading, spacing: 16) {
            HStack(alignment: .firstTextBaseline) {
                Text("Exercise Lab").font(Theme.display(26))
                Spacer()
                Eyebrow(text: lab.evidence.gradeLabel)
            }
            phasePicker
            scrubber
            if let phase { phaseNotes(phase) }
            ActivationChartView(lab: lab, x: x)
            if !lab.share.isEmpty { shareSection }
            EvidenceCard(lab: lab)
        }
        .padding(16)
        .background(Theme.ink, in: RoundedRectangle(cornerRadius: 26, style: .continuous))
        .foregroundStyle(Color(hex: 0xF2F3F5))
        .environment(\.colorScheme, .dark)
    }

    private var phasePicker: some View {
        HStack(spacing: 6) {
            ForEach(lab.phases) { p in
                let on = phase?.id == p.id
                Button {
                    withAnimation(.easeInOut(duration: 0.35)) { x = p.focus }
                    Haptics.tick()
                } label: {
                    VStack(spacing: 2) {
                        Text(p.name).font(.system(size: 13, weight: .semibold))
                        Text("\(Int(p.start))–\(Int(p.end))\(lab.unit)").font(Theme.mono(10)).opacity(0.8)
                    }
                    .frame(maxWidth: .infinity, minHeight: 48)
                    .background(on ? Color(hex: 0xF2F3F5) : Color.white.opacity(0.06), in: RoundedRectangle(cornerRadius: 14, style: .continuous))
                    .foregroundStyle(on ? Theme.ink : Color(hex: 0xD5D8DE))
                }
                .buttonStyle(.plain)
                .accessibilityAddTraits(on ? .isSelected : [])
            }
        }
    }

    private var scrubber: some View {
        VStack(alignment: .leading, spacing: 4) {
            Slider(value: $x, in: lab.range) {
                Text(lab.axisLabel)
            }
            .tint(Theme.ember)
            HStack {
                Text(lab.axisLabel).font(Theme.mono(10.5))
                Spacer()
                Text("\(Int(x))\(lab.unit)").font(Theme.mono(12, weight: .medium))
            }
            .foregroundStyle(Color(hex: 0xA4A9B3))
        }
    }

    private func phaseNotes(_ p: LabPhase) -> some View {
        VStack(alignment: .leading, spacing: 8) {
            Eyebrow(text: p.caption)
            ForEach(Array(p.notes.enumerated()), id: \.offset) { _, note in
                HStack(alignment: .top, spacing: 10) {
                    Circle().fill(color(for: note.target)).frame(width: 8, height: 8).padding(.top, 5)
                    (Text(app.library?.targetsById[note.target]?.name ?? note.target).bold() + Text(" " + note.text))
                        .font(.system(size: 14))
                        .foregroundStyle(Color(hex: 0xD5D8DE))
                }
            }
        }
    }

    private var shareSection: some View {
        VStack(alignment: .leading, spacing: 8) {
            HStack {
                Text("Share of the work").font(.system(size: 15, weight: .bold))
                Spacer()
                Text("Estimated")
                    .font(.system(size: 10.5, weight: .semibold))
                    .padding(.horizontal, 8).padding(.vertical, 3)
                    .background(Color(hex: 0xF5A524).opacity(0.18), in: Capsule())
                    .foregroundStyle(Color(hex: 0xFFC56B))
            }
            ForEach(lab.share, id: \.target) { s in
                HStack(spacing: 10) {
                    Text(app.library?.targetsById[s.target]?.name ?? s.target).font(.system(size: 12.5)).frame(width: 110, alignment: .leading)
                    GeometryReader { geo in
                        ZStack(alignment: .leading) {
                            Capsule().fill(Color.white.opacity(0.08))
                            Capsule().fill(color(for: s.target).opacity(0.35)).frame(width: geo.size.width * s.high / 60)
                            Capsule().fill(color(for: s.target)).frame(width: geo.size.width * s.low / 60)
                        }
                    }
                    .frame(height: 10)
                    Text(s.low == 0 ? "<\(Int(s.high))%" : "\(Int(s.low))–\(Int(s.high))%").font(Theme.mono(11)).frame(width: 54, alignment: .trailing)
                }
            }
            Text("Estimated, so treat these ranges as rough.")
                .font(.system(size: 11.5)).foregroundStyle(Color(hex: 0xA4A9B3))
        }
    }

    func color(for target: String) -> Color {
        let i = lab.activation.series.firstIndex { $0.target == target } ?? 0
        return app.color(forSeries: i)
    }
}

struct ActivationChartView: View {
    @EnvironmentObject private var app: AppModel
    let lab: ExerciseLab
    let x: Double

    struct Point: Identifiable {
        let id: String
        let series: String
        let x: Double
        let y: Double
    }

    private var points: [Point] {
        var out: [Point] = []
        let lo = lab.range.lowerBound, hi = lab.range.upperBound
        for s in lab.activation.series {
            let name = app.library?.targetsById[s.target]?.name ?? s.target
            for k in 0...40 {
                let xv = lo + (hi - lo) * Double(k) / 40
                out.append(Point(id: "\(s.target)-\(k)", series: name, x: xv, y: lab.activation.value(target: s.target, at: xv) ?? 0))
            }
        }
        return out
    }

    private var names: [String] { lab.activation.series.map { app.library?.targetsById[$0.target]?.name ?? $0.target } }

    var body: some View {
        VStack(alignment: .leading, spacing: 8) {
            HStack {
                Text("How hard each muscle works").font(.system(size: 15, weight: .bold))
                Spacer()
                Text("EFFORT").font(Theme.mono(10)).foregroundStyle(Color(hex: 0xA4A9B3))
            }
            Chart {
                ForEach(points) { p in
                    LineMark(x: .value(lab.axisLabel, p.x), y: .value("Effort", p.y))
                        .foregroundStyle(by: .value("Muscle", p.series))
                        .lineStyle(StrokeStyle(lineWidth: 2.2, lineCap: .round))
                }
                RuleMark(x: .value("Now", x))
                    .foregroundStyle(Color.white.opacity(0.7))
                    .lineStyle(StrokeStyle(lineWidth: 1, dash: [3, 3]))
            }
            .chartForegroundStyleScale(domain: names, range: names.indices.map { app.color(forSeries: $0) })
            .chartYScale(domain: 0...100)
            .chartLegend(position: .bottom, alignment: .leading, spacing: 8)
            .frame(height: 220)
            .accessibilityLabel("How hard each muscle works: \(names.joined(separator: ", "))")

            LazyVGrid(columns: [GridItem(.flexible()), GridItem(.flexible()), GridItem(.flexible())], alignment: .leading, spacing: 6) {
                ForEach(Array(lab.activation.series.enumerated()), id: \.offset) { i, s in
                    HStack(spacing: 6) {
                        RoundedRectangle(cornerRadius: 2).fill(app.color(forSeries: i)).frame(width: 8, height: 8)
                        Text(app.library?.targetsById[s.target]?.name ?? s.target).font(.system(size: 11)).lineLimit(1)
                        Spacer(minLength: 2)
                        Text("\(Int(lab.activation.value(target: s.target, at: x) ?? 0))").font(Theme.mono(11, weight: .medium))
                    }
                }
            }
            Text("Curves \(lab.activation.method). They show the shape of the effort, not exact numbers.")
                .font(.system(size: 11)).foregroundStyle(Color(hex: 0xA4A9B3))
        }
    }
}

struct EvidenceCard: View {
    @EnvironmentObject private var app: AppModel
    let lab: ExerciseLab

    var body: some View {
        VStack(alignment: .leading, spacing: 10) {
            HStack {
                Text("How we know").font(Theme.display(22))
                Spacer()
                Text(lab.evidence.gradeLabel.uppercased()).font(Theme.mono(10.5, weight: .medium)).foregroundStyle(Theme.secondaryText)
            }
            Text(lab.evidence.summary).font(.system(size: 13.5)).foregroundStyle(Theme.graphite)
            ForEach(lab.evidence.studies, id: \.self) { id in
                if let st = app.library?.studiesById[id] { StudyRow(study: st) }
            }
            Text("How hard a muscle works in one rep does not tell you how much it will grow.").font(.system(size: 11.5)).foregroundStyle(Theme.secondaryText)
        }
        .padding(16)
        .background(Theme.plaster, in: RoundedRectangle(cornerRadius: 22, style: .continuous))
        .foregroundStyle(Theme.ink)
        .environment(\.colorScheme, .light)
    }
}

/// The studies behind an exercise that has no lab: which muscles it works and why.
struct StudiesCard: View {
    let studies: [Study]

    var body: some View {
        VStack(alignment: .leading, spacing: 10) {
            Text("How we know").font(Theme.display(22))
            ForEach(studies) { StudyRow(study: $0) }
            Text("How hard a muscle works in one rep does not tell you how much it will grow.").font(.system(size: 11.5)).foregroundStyle(Theme.secondaryText)
        }
        .padding(16)
        .background(Theme.plaster, in: RoundedRectangle(cornerRadius: 22, style: .continuous))
        .foregroundStyle(Theme.ink)
        .environment(\.colorScheme, .light)
    }
}

struct StudyRow: View {
    let study: Study

    var body: some View {
        VStack(alignment: .leading, spacing: 3) {
            Divider()
            Text("\(study.authors), \(String(study.year))").font(.system(size: 13, weight: .bold))
            Text(study.title).font(.system(size: 12.5, weight: .medium)).foregroundStyle(Theme.ink)
            Text("\(study.journal) · \(study.design)").font(.system(size: 11.5)).foregroundStyle(Theme.secondaryText)
            Text(study.finding).font(.system(size: 12.5)).foregroundStyle(Theme.graphite)
            if let url = study.link {
                Link("Find on PubMed", destination: url).font(.system(size: 12, weight: .semibold)).tint(Theme.emberText)
            }
        }
    }
}
