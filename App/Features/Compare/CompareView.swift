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
                BodyWindow(height: 300)
                Segments(options: [(Side.a, a.name), (Side.b, b.name)], selection: $showing)
                diverging
                facts
                verdict
            }
            .padding(18)
        }
        .page()
        .navigationTitle("Compare")
        .navigationBarTitleDisplayMode(.inline)
        .onAppear { paint() }
        .onChange(of: showing) { _, _ in paint(); Haptics.tick() }
    }

    private func paint() {
        let ex = showing == .a ? a : b
        app.paint(exercise: ex)
        let ids = (a.primaryTargets + b.primaryTargets).flatMap { app.litIds(forTarget: $0) }
        if !app.sculpture.watch(ex.id) { app.sculpture.focus(onIds: ids) }
    }

    private var diverging: some View {
        VStack(spacing: 8) {
            HStack {
                Text(a.name).lineLimit(1)
                Spacer()
                Text(b.name).lineLimit(1)
            }
            .font(Theme.text(10.5, .medium))
            .foregroundStyle(Theme.soft)
            ForEach(rows) { row in
                HStack(spacing: 8) {
                    bar(row.a, leading: true)
                    Text(row.target.name).font(Theme.text(12, .semibold)).frame(width: 104).multilineTextAlignment(.center)
                    bar(row.b, leading: false)
                }
                .frame(height: 18)
            }
            Text("Bars show each muscle's part (steadies, helps, main), not exact effort.")
                .font(Theme.text(11)).foregroundStyle(Theme.soft)
        }
        .card()
    }

    private func bar(_ w: Double, leading: Bool) -> some View {
        GeometryReader { geo in
            HStack {
                if leading { Spacer(minLength: 0) }
                if w > 0 {
                    Capsule()
                        .fill(w >= 1 ? Theme.main : w >= 0.5 ? Theme.helps : Theme.steadies)
                        .frame(width: geo.size.width * CGFloat(w))
                } else {
                    Circle().fill(Theme.raiseMore).frame(width: 6, height: 6)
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
            SmallLabel(text: "\(e.mechanic == "compound" ? "Several joints" : "One joint"), \(e.level)")
            Text(e.name).font(Theme.text(14, .semibold))
            Text(e.mechanic == "compound" ? "Works many muscles at once and takes heavier weights; more tiring." : "Focuses on one area with lighter weights; less tiring.")
                .font(Theme.text(12.5)).foregroundStyle(Theme.soft)
        }
        .frame(maxWidth: .infinity, alignment: .leading)
        .padding(12)
        .background(Theme.raise, in: RoundedRectangle(cornerRadius: 16, style: .continuous))
    }

    private var verdict: some View {
        let onlyA = rows.filter { $0.a >= 1 && $0.b < 1 }.map(\.target.name)
        let onlyB = rows.filter { $0.b >= 1 && $0.a < 1 }.map(\.target.name)
        let text: String
        if onlyA.isEmpty && onlyB.isEmpty {
            text = "Both work the same main muscles."
        } else {
            var parts: [String] = []
            if !onlyA.isEmpty { parts.append("\(a.name) leads with \(onlyA.joined(separator: ", "))") }
            if !onlyB.isEmpty { parts.append("\(b.name) leads with \(onlyB.joined(separator: ", "))") }
            text = parts.joined(separator: "; ") + "."
        }
        return VStack(alignment: .leading, spacing: 8) {
            Heading(title: "In short")
            Text(text)
        }
        .card()
        .lit(true, in: RoundedRectangle(cornerRadius: 24, style: .continuous))
    }
}
