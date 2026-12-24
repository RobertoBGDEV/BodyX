import SwiftUI
import BodyXCore

/// What the studies say about an exercise: how sure they are, what is good to know, what you can change, what was
/// measured in other units than percentages, and where it all comes from.
struct StudiesPart: View {
    @EnvironmentObject private var app: AppModel
    let research: ExerciseResearch

    private struct Unit: Identifiable {
        let id: String
        let rows: [ResearchMuscle]
    }

    /// Numbers in units of their own (the muscles page shows the percentages), unit by unit.
    private var otherUnits: [Unit] {
        var byUnit: [String: [ResearchMuscle]] = [:]
        for m in research.muscles {
            guard let o = m.overall, o.isMeasured, o.value != nil, let unit = o.unit, unit != ActivationLevel.percent else { continue }
            byUnit[unit, default: []].append(m)
        }
        return byUnit.keys.sorted().compactMap { unit in
            let rows = byUnit[unit]!.sorted { ($0.overall?.value ?? 0) > ($1.overall?.value ?? 0) }
            return rows.count > 1 ? Unit(id: unit, rows: rows) : nil
        }
    }

    var body: some View {
        let studies = research.studies.compactMap { app.library?.studiesById[$0] }
        VStack(alignment: .leading, spacing: 24) {
            VStack(alignment: .leading, spacing: 8) {
                Heading(title: "How sure we are", note: research.confidenceLabel)
                if let e = research.evidence, !e.isEmpty { Text(e).foregroundStyle(Theme.soft) }
            }
            if !research.findings.isEmpty {
                VStack(alignment: .leading, spacing: 14) {
                    Heading(title: "Good to know")
                    ForEach(Array(research.findings.enumerated()), id: \.offset) { _, t in
                        VStack(alignment: .leading, spacing: 3) { Text(t.text); Cites(ids: t.studies) }
                    }
                }
            }
            if !research.tips.isEmpty {
                VStack(alignment: .leading, spacing: 14) {
                    Heading(title: "Try this")
                    ForEach(Array(research.tips.enumerated()), id: \.offset) { _, v in
                        VStack(alignment: .leading, spacing: 3) {
                            Text(v.change.capitalizedFirst).font(Theme.text(16, .semibold))
                            Text(v.effect)
                            Cites(ids: v.studies)
                        }
                    }
                }
            }
            ForEach(otherUnits) { measured($0.id, $0.rows) }
            if !studies.isEmpty {
                VStack(alignment: .leading, spacing: 14) {
                    Heading(title: "Where this comes from", note: "\(studies.count) \(studies.count == 1 ? "study" : "studies")")
                    ForEach(studies) { StudyRow(study: $0) }
                    Text("How hard a muscle works in one rep does not tell you how much it will grow.")
                        .font(Theme.text(14)).foregroundStyle(Theme.soft)
                }
            }
        }
    }

    private func measured(_ unit: String, _ rows: [ResearchMuscle]) -> some View {
        let most = max(rows.first?.overall?.value ?? 1, 0.001)
        return VStack(alignment: .leading, spacing: 8) {
            Heading(title: "Measured", note: unit)
            ForEach(Array(rows.enumerated()), id: \.offset) { _, m in
                VStack(alignment: .leading, spacing: 7) {
                    HStack {
                        Text(m.name.capitalizedFirst)
                        Spacer()
                        Text(m.overall?.valueLabel ?? "").foregroundStyle(Theme.soft)
                    }
                    EffortBar(strength: (m.overall?.value ?? 0) / most, measured: true, color: Theme.color(m.role))
                }
                .padding(.vertical, 5)
                .accessibilityElement(children: .combine)
            }
        }
    }
}

struct StudyRow: View {
    let study: Study
    var body: some View {
        VStack(alignment: .leading, spacing: 3) {
            if let url = study.link {
                Link(study.shortCite, destination: url).font(Theme.text(15, .semibold)).tint(Theme.helps)
            } else {
                Text(study.shortCite).font(Theme.text(15, .semibold))
            }
            Text(study.title).font(Theme.text(14))
            Text(study.journal).font(Theme.text(13)).foregroundStyle(Theme.soft)
        }
    }
}
