import SwiftUI
import UIKit
import BodyXCore

/// A muscle group: its parts on the sculpture, the training targets inside it and the ranked exercises.
struct GroupDetailView: View {
    @EnvironmentObject private var app: AppModel
    let group: String

    private var info: BodyGroup { BodyGroup.named(group) }

    private var parts: [Structure] {
        var seen = Set<String>()
        return (app.structureIndex?.byGroup[group] ?? [])
            .filter { $0.isSelectable }
            .sorted { ($0.layer, $0.name) < ($1.layer, $1.name) }
            .filter { seen.insert($0.base).inserted }
    }

    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 18) {
                VStack(alignment: .leading, spacing: 4) {
                    Eyebrow(text: "\(parts.count) structures · both sides")
                    Text(info.name).font(Theme.display(40))
                    Text(info.blurb).font(.system(size: 15)).foregroundStyle(Theme.graphite)
                }
                if let targets = app.library?.targets(inGroup: group), !targets.isEmpty {
                    VStack(alignment: .leading, spacing: 10) {
                        Text("Training targets").font(.system(size: 17, weight: .bold))
                        ForEach(targets) { t in
                            Button {
                                let ids = app.structureIds(forTarget: t.id)
                                var map: [String: UIColor] = [:]
                                for id in ids { map[id] = Theme.uiEmber }
                                app.sculpture.setTints(map)
                                app.sculpture.focus(onIds: ids)
                                Haptics.tick()
                            } label: {
                                VStack(alignment: .leading, spacing: 2) {
                                    Text(t.name).font(.system(size: 15, weight: .semibold)).foregroundStyle(Theme.ink)
                                    Text(t.anatomical).font(.system(size: 12.5)).foregroundStyle(Theme.secondaryText)
                                    if let note = t.note { Text(note).font(.system(size: 12.5)).foregroundStyle(Theme.graphite) }
                                }
                                .frame(maxWidth: .infinity, alignment: .leading)
                            }
                            .buttonStyle(.plain)
                            Divider()
                        }
                    }
                    .card()
                }
                if let ranked = app.library?.exercises(forGroup: group), !ranked.isEmpty {
                    VStack(alignment: .leading, spacing: 0) {
                        Text("Best trained by").font(.system(size: 17, weight: .bold)).padding(.bottom, 6)
                        ForEach(RankedExercise.list(ranked)) { item in
                            NavigationLink(value: item.exercise) {
                                HStack {
                                    Text(item.exercise.name).font(.system(size: 15, weight: .semibold)).foregroundStyle(Theme.ink)
                                    Spacer()
                                    RoleBadge(role: item.role.label)
                                }
                                .padding(.vertical, 10)
                            }
                            .buttonStyle(.plain)
                            Divider()
                        }
                    }
                }
                VStack(alignment: .leading, spacing: 6) {
                    Text("Parts on the sculpture").font(.system(size: 17, weight: .bold))
                    ForEach(parts) { s in
                        Button {
                            app.select(s.id)
                        } label: {
                            HStack {
                                Text(app.library?.muscle(forBase: s.base)?.name ?? s.name).font(.system(size: 14)).foregroundStyle(Theme.ink)
                                Spacer()
                                Text(s.layer <= 1 ? "Near the surface" : "Deeper").font(Theme.mono(10.5)).foregroundStyle(Theme.secondaryText)
                            }
                            .padding(.vertical, 6)
                        }
                        .buttonStyle(.plain)
                    }
                }
            }
            .padding(20)
        }
        .background(Theme.plaster.opacity(0.4))
        .navigationTitle(info.name)
        .navigationBarTitleDisplayMode(.inline)
        .onAppear { app.selectGroupHighlightOnly(group) }
    }
}

extension AppModel {
    /// Highlights a whole group without changing the selected structure.
    func selectGroupHighlightOnly(_ group: String) {
        let ids = structureIds(forGroup: group)
        var map: [String: UIColor] = [:]
        for id in ids { map[id] = Theme.uiEmber }
        sculpture.setTints(map)
        sculpture.focus(onIds: ids)
    }
}
