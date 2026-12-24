import SwiftUI
import BodyXCore

/// All exercises, by muscle group and by name or slang ("rdl", "ohp").
struct ExerciseLibraryView: View {
    @EnvironmentObject private var app: AppModel
    @State private var query = ""
    @State private var group: String?

    private var items: [Exercise] {
        guard let library = app.library else { return [] }
        var list = group.map { library.exercises(forGroup: $0).map(\.exercise) } ?? library.exercises.sorted { $0.name < $1.name }
        let q = query.trimmingCharacters(in: .whitespaces)
        if !q.isEmpty, let index = app.searchIndex {
            let hits = Set(index.search(q, limit: 80).filter { $0.kind == .exercise }.map(\.key))
            list = list.filter { hits.contains($0.id) }
        }
        return list
    }

    var body: some View {
        NavigationStack {
            List {
                ScrollView(.horizontal, showsIndicators: false) {
                    HStack(spacing: 8) {
                        Button { group = nil } label: { Chip(title: "All", selected: group == nil) }
                        ForEach(BodyGroup.all.filter(\.trainable)) { g in
                            Button { group = group == g.id ? nil : g.id } label: { Chip(title: g.name, selected: group == g.id) }
                        }
                    }
                    .buttonStyle(.plain)
                    .padding(.horizontal, 20).padding(.vertical, 8)
                }
                .listRowInsets(EdgeInsets())
                .listRowBackground(Color.clear)
                .listRowSeparator(.hidden)
                ForEach(items) { e in
                    NavigationLink(value: e) { ExerciseRow(exercise: e) }
                        .listRowBackground(Color.clear)
                        .listRowSeparatorTint(Theme.line)
                }
                if items.isEmpty && app.library != nil {
                    Text("Nothing found. Try another name.").foregroundStyle(Theme.soft).listRowBackground(Color.clear)
                }
            }
            .listStyle(.plain)
            .pageList()
            .searchable(text: $query, prompt: "Bench press, squat, lats")
            .navigationTitle("Exercises")
            .atlasPages()
        }
        .environment(\.embedsBody, true)
    }
}

struct ExerciseRow: View {
    @EnvironmentObject private var app: AppModel
    let exercise: Exercise
    var body: some View {
        VStack(alignment: .leading, spacing: 3) {
            Text(exercise.name).foregroundStyle(Theme.ink)
            Text(exercise.primaryTargets.compactMap { app.library?.targetsById[$0]?.name }.joined(separator: ", "))
                .font(Theme.text(14)).foregroundStyle(Theme.soft).lineLimit(1)
        }
        .padding(.vertical, 4)
    }
}

/// Pick one exercise (to compare with, or for the workout log).
struct ExercisePicker: View {
    @EnvironmentObject private var app: AppModel
    @Environment(\.dismiss) private var dismiss
    let title: String
    let onPick: (Exercise) -> Void
    @State private var query = ""

    private var items: [Exercise] {
        guard let library = app.library else { return [] }
        let q = query.trimmingCharacters(in: .whitespaces)
        if q.isEmpty { return library.exercises.sorted { $0.name < $1.name } }
        let hits = app.searchIndex?.search(q, limit: 60).filter { $0.kind == .exercise }.map(\.key) ?? []
        return hits.compactMap { library.exercisesById[$0] }
    }

    var body: some View {
        NavigationStack {
            List(items) { e in
                Button { onPick(e) } label: { ExerciseRow(exercise: e) }
                    .buttonStyle(.plain)
                    .listRowBackground(Color.clear)
                    .listRowSeparatorTint(Theme.line)
            }
            .listStyle(.plain)
            .pageList()
            .searchable(text: $query)
            .navigationTitle(title)
            .navigationBarTitleDisplayMode(.inline)
            .toolbar {
                ToolbarItem(placement: .cancellationAction) { Button("Cancel") { dismiss() } }
            }
        }
    }
}
