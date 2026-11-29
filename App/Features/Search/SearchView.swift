import SwiftUI
import UIKit
import BodyXCore

/// Search muscles (all ~500 structures), groups, training targets and exercises.
struct SearchView: View {
    @EnvironmentObject private var app: AppModel
    @Environment(\.dismiss) private var dismiss
    @State private var query = ""

    private var results: [SearchResult] { app.searchIndex?.search(query, limit: 40) ?? [] }

    var body: some View {
        NavigationStack {
            List {
                if query.isEmpty {
                    Section("Try") {
                        ForEach(["delts", "upper chest", "rdl", "rotator cuff", "soleus", "serratus"], id: \.self) { s in
                            Button(s) { query = s }
                        }
                    }
                }
                ForEach(results) { r in
                    switch r.kind {
                    case .exercise:
                        if let e = app.library?.exercisesById[r.key] {
                            NavigationLink(value: e) { row(r, icon: "dumbbell") }
                        }
                    case .structure:
                        Button {
                            app.sculpture.isolate(nil)
                            app.select(r.key)
                            dismiss()
                        } label: { row(r, icon: "figure.stand") }
                    case .group:
                        Button {
                            app.tab = .atlas
                            app.selectGroup(r.key)
                            dismiss()
                        } label: { row(r, icon: "square.grid.2x2") }
                    case .target:
                        Button {
                            let ids = app.structureIds(forTarget: r.key)
                            if let first = ids.first { app.select(first) }
                            var map: [String: UIColor] = [:]
                            for id in ids { map[id] = Theme.uiEmber }
                            app.sculpture.setTints(map)
                            app.sculpture.focus(onIds: ids)
                            dismiss()
                        } label: { row(r, icon: "scope") }
                    }
                }
            }
            .searchable(text: $query, placement: .navigationBarDrawer(displayMode: .always), prompt: "Muscle, group or exercise")
            .navigationTitle("Search")
            .navigationBarTitleDisplayMode(.inline)
            .toolbar { ToolbarItem(placement: .cancellationAction) { Button("Close") { dismiss() } } }
            .navigationDestination(for: Exercise.self) { ExerciseDetailView(exercise: $0, embedsSculpture: true) }
        }
    }

    private func row(_ r: SearchResult, icon: String) -> some View {
        HStack(spacing: 12) {
            Image(systemName: icon).frame(width: 24).foregroundStyle(Theme.emberText)
            VStack(alignment: .leading, spacing: 2) {
                Text(r.title).font(.system(size: 15, weight: .semibold)).foregroundStyle(Theme.ink)
                Text(r.subtitle).font(.system(size: 12)).foregroundStyle(Theme.secondaryText).lineLimit(1)
            }
        }
    }
}
