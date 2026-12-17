import SwiftUI
import UIKit
import BodyXCore

/// Two exercises side by side: same muscles, different emphasis.
struct CompareView: View {
    @EnvironmentObject private var app: AppModel
    let a: Exercise
    let b: Exercise
    @State private var showing: Side = .a

    enum Side { case a, b }

    struct Row: Identifiable {
        let target: TrainingTarget
        let a: Double
        let b: Double
        var id: String { target.id }
    }

    private var rows: [Row] { (app.library?.compare(a, b) ?? []).map { Row(target: $0.target, a: $0.a, b: $0.b) } }

    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 18) {
                SculptureView(controller: app.sculpture)
                    .frame(height: 300)
                    .clipShape(RoundedRectangle(cornerRadius: 26, style: .continuous))
                    .overlay(alignment: .top) {
                        Picker("Showing", selection: $showing) {
                            Text(a.name).tag(Side.a)
                            Text(b.name).tag(Side.b)
                        }
                        .pickerStyle(.segmented)
                        .padding(10)
                    }
                diverging
                facts
                verdict
            }
            .padding(18)
        }
        .background(Theme.plaster.ignoresSafeArea())
        .navigationTitle("Compare")
        .navigationBarTitleDisplayMode(.inline)
        .onAppear { paint() }
        .onChange(of: showing) { _, _ in paint(); Haptics.tick() }
    }

    private func paint() {
        let ex = showing == .a ? a : b
        app.paint(exercise: ex)
        let ids = (a.primaryTargets + b.primaryTargets).flatMap { app.structureIds(forTarget: $0) }
        app.sculpture.focus(onIds: ids)
    }

    private var diverging: some View {
        VStack(spacing: 8) {
            HStack {
                Text("← \(a.name)").lineLimit(1)
                Spacer()
                Text("\(b.name) →").lineLimit(1)
            }
            .font(Theme.mono(10.5, weight: .medium))
            .foregroundStyle(Theme.secondaryText)
            ForEach(rows) { row in
                HStack(spacing: 8) {
                    bar(row.a, leading: true)
                    Text(row.target.name).font(.system(size: 12, weight: .semibold)).frame(width: 104).multilineTextAlignment(.center)
                    bar(row.b, leading: false)
                }
                .frame(height: 22)
            }
            Text("Bars show each muscle's role (steadies · helps · main), not exact effort.")
                .font(.system(size: 11)).foregroundStyle(Theme.secondaryText)
        }
        .card()
    }

    private func bar(_ w: Double, leading: Bool) -> some View {
        GeometryReader { geo in
            HStack {
                if leading { Spacer(minLength: 0) }
                if w > 0 {
                    RoundedRectangle(cornerRadius: 6)
                        .fill(Theme.ember.opacity(0.35 + 0.65 * w))
                        .frame(width: geo.size.width * CGFloat(w))
                } else {
                    Circle().fill(Theme.ink.opacity(0.15)).frame(width: 6, height: 6)
                }
                if !leading { Spacer(minLength: 0) }
            }
        }
    }

    private var facts: some View {
        HStack(alignment: .top, spacing: 10) {
            fact(a)
            fact(b)
        }
    }

    private func fact(_ e: Exercise) -> some View {
        VStack(alignment: .leading, spacing: 6) {
            Eyebrow(text: "\(e.mechanic == "compound" ? "Several joints" : "One joint") · \(e.level)")
            Text(e.name).font(.system(size: 14, weight: .bold))
            Text(e.mechanic == "compound" ? "Works many muscles at once and takes heavier weights; more tiring." : "Focuses on one area with lighter weights; less tiring.")
                .font(.system(size: 12.5)).foregroundStyle(Theme.graphite)
        }
        .frame(maxWidth: .infinity, alignment: .leading)
        .padding(12)
        .background(Theme.ink.opacity(0.05), in: RoundedRectangle(cornerRadius: 16, style: .continuous))
    }

    private var verdict: some View {
        let onlyA = rows.filter { $0.a >= 1 && $0.b < 1 }.map(\.target.name)
        let onlyB = rows.filter { $0.b >= 1 && $0.a < 1 }.map(\.target.name)
        let text: String
        if onlyA.isEmpty && onlyB.isEmpty {
            text = "Both hit the same primary movers. Pick the one you can load and progress best."
        } else {
            var parts: [String] = []
            if !onlyA.isEmpty { parts.append("\(a.name) leads with \(onlyA.joined(separator: ", "))") }
            if !onlyB.isEmpty { parts.append("\(b.name) leads with \(onlyB.joined(separator: ", "))") }
            text = parts.joined(separator: "; ") + ". Keep both if you want all of them trained hard."
        }
        return VStack(alignment: .leading, spacing: 8) {
            Eyebrow(text: "Verdict")
            Text(text).font(Theme.display(21)).foregroundStyle(Color(hex: 0xF2F3F5))
        }
        .padding(16)
        .frame(maxWidth: .infinity, alignment: .leading)
        .background(Theme.ink, in: RoundedRectangle(cornerRadius: 22, style: .continuous))
    }
}
