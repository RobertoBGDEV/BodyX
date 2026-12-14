import SwiftUI
import BodyXCore

/// What the studies show for one exercise (tools/content/research): the joints' range, how hard each muscle works
/// in each phase of the rep, the activation the studies measured, the sticking point, what changes the exercise,
/// and where the evidence runs out. Measured values are solid; levels from biomechanics alone are outlined.
struct ResearchSection: View {
    @EnvironmentObject private var app: AppModel
    let research: ExerciseResearch

    var body: some View {
        VStack(alignment: .leading, spacing: 18) {
            header
            if !research.rom.isEmpty { romSection }
            if !research.phaseMuscles.isEmpty { PhaseGrid(research: research) }
            if let m = research.measured { MeasuredBars(unit: m.unit, rows: m.muscles) }
            if let sp = research.stickingPoint { stickingCard(sp) }
            if !research.takeaways.isEmpty { takeawaysSection }
            if !research.variations.isEmpty { variationsSection }
            if let gaps = research.gaps, !gaps.isEmpty { gapsSection(gaps) }
            studiesSection
        }
        .card()
    }

    private var header: some View {
        HStack(alignment: .firstTextBaseline) {
            Text("What the studies show").font(Theme.display(24))
            Spacer()
            Text("\(research.confidence) confidence")
                .font(.system(size: 10.5, weight: .semibold))
                .padding(.horizontal, 8).padding(.vertical, 3)
                .background(Theme.ink.opacity(0.07), in: Capsule())
                .foregroundStyle(Theme.graphite)
        }
    }

    private var romSection: some View {
        VStack(alignment: .leading, spacing: 8) {
            Eyebrow(text: "Range of motion")
            ForEach(Array(research.rom.enumerated()), id: \.offset) { _, r in
                VStack(alignment: .leading, spacing: 2) {
                    HStack(alignment: .firstTextBaseline) {
                        Text(r.joint.capitalizedFirst).font(.system(size: 14, weight: .semibold))
                        Text(r.motion).font(.system(size: 13)).foregroundStyle(Theme.secondaryText)
                        Spacer()
                        Text(r.degrees ?? "–").font(Theme.mono(12, weight: .medium))
                        EvidenceDot(measured: r.evidence == "measured")
                    }
                    if let note = r.note, !note.isEmpty {
                        Text(note).font(.system(size: 12)).foregroundStyle(Theme.secondaryText)
                    }
                }
            }
        }
    }

    private func stickingCard(_ sp: StickingPoint) -> some View {
        VStack(alignment: .leading, spacing: 4) {
            Eyebrow(text: "Sticking point")
            Text(sp.location).font(.system(size: 14, weight: .semibold))
            Text(sp.why).font(.system(size: 13)).foregroundStyle(Theme.graphite)
            cites(sp.studies)
        }
        .padding(12)
        .background(Theme.ember.opacity(0.08), in: RoundedRectangle(cornerRadius: 14, style: .continuous))
    }

    private var takeawaysSection: some View {
        VStack(alignment: .leading, spacing: 8) {
            Eyebrow(text: "Key findings")
            ForEach(Array(research.takeaways.enumerated()), id: \.offset) { _, t in
                HStack(alignment: .top, spacing: 8) {
                    Circle().fill(Theme.ember).frame(width: 5, height: 5).padding(.top, 7)
                    VStack(alignment: .leading, spacing: 2) {
                        Text(t.text).font(.system(size: 13.5))
                        cites(t.studies)
                    }
                }
            }
        }
    }

    private var variationsSection: some View {
        VStack(alignment: .leading, spacing: 8) {
            Eyebrow(text: "What changes it")
            ForEach(Array(research.variations.enumerated()), id: \.offset) { _, v in
                VStack(alignment: .leading, spacing: 2) {
                    Text(v.change.capitalizedFirst).font(.system(size: 13.5, weight: .semibold))
                    Text(v.effect).font(.system(size: 13)).foregroundStyle(Theme.graphite)
                    cites(v.studies)
                }
            }
        }
    }

    private func gapsSection(_ gaps: String) -> some View {
        VStack(alignment: .leading, spacing: 4) {
            Eyebrow(text: "Where the evidence runs out")
            Text(gaps).font(.system(size: 12.5)).foregroundStyle(Theme.secondaryText)
        }
    }

    private var studiesSection: some View {
        let studies = research.studies.compactMap { app.library?.studiesById[$0] }
        return DisclosureGroup {
            VStack(alignment: .leading, spacing: 8) {
                ForEach(studies) { StudyRow(study: $0) }
            }
            .padding(.top, 6)
        } label: {
            Text("\(studies.count) studies").font(.system(size: 14, weight: .semibold)).foregroundStyle(Theme.ink)
        }
        .tint(Theme.emberText)
    }

    @ViewBuilder private func cites(_ ids: [String]) -> some View {
        let names = ids.compactMap { app.library?.studiesById[$0]?.shortCite }
        if !names.isEmpty {
            Text(names.joined(separator: " · ")).font(Theme.mono(10.5)).foregroundStyle(Theme.emberText)
        }
    }
}

/// Phases across, muscles down: each cell is how hard that muscle works in that phase.
struct PhaseGrid: View {
    let research: ExerciseResearch

    var body: some View {
        VStack(alignment: .leading, spacing: 8) {
            Eyebrow(text: "Through the rep")
            Grid(alignment: .leading, horizontalSpacing: 8, verticalSpacing: 7) {
                GridRow {
                    Color.clear.frame(width: 1, height: 1)
                    ForEach(research.phases) { p in
                        Text(p.name).font(.system(size: 11.5, weight: .semibold)).lineLimit(2)
                    }
                }
                ForEach(Array(research.phaseMuscles.enumerated()), id: \.offset) { _, m in
                    GridRow {
                        Text(m.name.capitalizedFirst).font(.system(size: 12.5)).lineLimit(2)
                            .frame(maxWidth: 120, alignment: .leading)
                        ForEach(research.phases) { p in
                            LevelCell(level: m.level(in: p.id))
                        }
                    }
                }
            }
            HStack(spacing: 14) {
                HStack(spacing: 5) { EvidenceDot(measured: true); Text("measured") }
                HStack(spacing: 5) { EvidenceDot(measured: false); Text("biomechanics") }
            }
            .font(.system(size: 11)).foregroundStyle(Theme.secondaryText)
        }
    }
}

struct LevelCell: View {
    let level: ActivationLevel?

    var body: some View {
        if let level, let s = level.strength {
            GeometryReader { geo in
                ZStack(alignment: .leading) {
                    Capsule().fill(Theme.ink.opacity(0.07))
                    if level.isMeasured {
                        Capsule().fill(Theme.ember.opacity(0.35 + 0.65 * s)).frame(width: geo.size.width * s)
                    } else {
                        Capsule().strokeBorder(Theme.ember.opacity(0.8), lineWidth: 1.2).frame(width: geo.size.width * s)
                    }
                }
            }
            .frame(height: 10)
            .accessibilityLabel("\(level.level ?? "") \(level.isMeasured ? "measured" : "from biomechanics")")
        } else {
            Text("–").font(.system(size: 11)).foregroundStyle(Theme.stone)
        }
    }
}

/// The whole-rep activation the studies measured, strongest first, with each value's source.
struct MeasuredBars: View {
    @EnvironmentObject private var app: AppModel
    let unit: String
    let rows: [(muscle: ResearchMuscle, level: ActivationLevel)]

    private var top: Double { max(rows.compactMap { $0.level.value }.max() ?? 1, 1) }
    private var sources: Set<String> { Set(rows.flatMap { $0.level.studies }) }

    var body: some View {
        VStack(alignment: .leading, spacing: 8) {
            HStack {
                Eyebrow(text: "Measured activation")
                Spacer()
                Text(unit).font(Theme.mono(10.5)).foregroundStyle(Theme.secondaryText)
            }
            ForEach(Array(rows.enumerated()), id: \.offset) { _, r in
                HStack(spacing: 10) {
                    Text(r.muscle.name.capitalizedFirst).font(.system(size: 12.5)).lineLimit(1)
                        .frame(width: 118, alignment: .leading)
                    GeometryReader { geo in
                        ZStack(alignment: .leading) {
                            Capsule().fill(Theme.ink.opacity(0.07))
                            Capsule().fill(r.muscle.role == .primary ? Theme.ember : Theme.ember.opacity(0.5))
                                .frame(width: geo.size.width * min((r.level.value ?? 0) / top, 1))
                        }
                    }
                    .frame(height: 10)
                    Text(r.level.value.map { $0 >= 10 ? String(Int($0.rounded())) : String(format: "%.1f", $0) } ?? "–")
                        .font(Theme.mono(11, weight: .medium)).frame(width: 34, alignment: .trailing)
                }
            }
            Text(sources.count > 1
                 ? "From \(sources.count) studies with different loads and set-ups: compare within a study, not across."
                 : "From one study: \(sources.first.flatMap { app.library?.studiesById[$0]?.shortCite } ?? "").")
                .font(.system(size: 11)).foregroundStyle(Theme.secondaryText)
        }
    }
}

struct EvidenceDot: View {
    let measured: Bool
    var body: some View {
        Group {
            if measured { Circle().fill(Theme.ember) } else { Circle().strokeBorder(Theme.ember, lineWidth: 1.2) }
        }
        .frame(width: 8, height: 8)
    }
}

extension String {
    /// "anterior deltoid" -> "Anterior deltoid"
    var capitalizedFirst: String { prefix(1).uppercased() + dropFirst() }
}
