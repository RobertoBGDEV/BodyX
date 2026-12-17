import SwiftUI
import BodyXCore

/// All exercises, filterable by muscle group and searchable by name or slang ("rdl", "ohp").
struct ExerciseLibraryView: View {
    @EnvironmentObject private var app: AppModel
    @State private var query = ""
    @State private var group: String?

    private var groups: [BodyGroup] { BodyGroup.all.filter(\.trainable) }

    private var items: [Exercise] {
        guard let library = app.library else { return [] }
        var list: [Exercise]
        if let group {
            list = library.exercises(forGroup: group).map(\.exercise)
        } else {
            list = library.exercises.sorted { $0.name < $1.name }
        }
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
                Section {
                    ScrollView(.horizontal, showsIndicators: false) {
                        HStack(spacing: 8) {
                            Button { group = nil } label: { Chip(title: "All", selected: group == nil) }
                            ForEach(groups) { g in
                                Button { group = (group == g.id ? nil : g.id) } label: { Chip(title: g.name, selected: group == g.id) }
                            }
                        }
                        .padding(.vertical, 4)
                    }
                    .listRowInsets(EdgeInsets(top: 4, leading: 16, bottom: 4, trailing: 16))
                    .listRowBackground(Color.clear)
                }
                Section {
                    ForEach(items) { e in
                        NavigationLink(value: e) { ExerciseRow(exercise: e) }
                    }
                } header: {
                    Text("\(items.count) exercises").font(Theme.mono(11))
                }
            }
            .listStyle(.insetGrouped)
            .scrollContentBackground(.hidden)
            .background(Theme.plaster)
            .searchable(text: $query, prompt: "Bench, RDL, lats…")
            .navigationTitle("Library")
            .navigationDestination(for: Exercise.self) { e in
                ExerciseDetailView(exercise: e, embedsSculpture: true)
            }
        }
    }
}

struct ExerciseRow: View {
    @EnvironmentObject private var app: AppModel
    let exercise: Exercise
    var body: some View {
        HStack(spacing: 12) {
            VStack(alignment: .leading, spacing: 3) {
                Text(exercise.name).font(.system(size: 16, weight: .semibold))
                Text(exercise.primaryTargets.compactMap { app.library?.targetsById[$0]?.name }.joined(separator: " · "))
                    .font(.system(size: 12.5)).foregroundStyle(Theme.secondaryText).lineLimit(1)
            }
            Spacer()
            if exercise.research != nil || exercise.lab != nil {
                Text("STUDIED").font(Theme.mono(10, weight: .bold))
                    .padding(.horizontal, 6).padding(.vertical, 3)
                    .background(Theme.ember.opacity(0.15), in: Capsule())
                    .foregroundStyle(Theme.emberText)
            }
        }
        .padding(.vertical, 2)
    }
}

/// Modal picker used by Compare and the workout logger.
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
            }
            .searchable(text: $query)
            .navigationTitle(title)
            .navigationBarTitleDisplayMode(.inline)
            .toolbar {
                ToolbarItem(placement: .cancellationAction) { Button("Cancel") { dismiss() } }
            }
        }
    }
}
