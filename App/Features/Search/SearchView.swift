import SwiftUI
import BodyXCore

/// Find a muscle, a group or an exercise by its everyday name, its anatomical name or gym slang.
struct SearchView: View {
    @EnvironmentObject private var app: AppModel
    let onPick: (SearchResult) -> Void
    let onClose: () -> Void
    @State private var query = ""

    var body: some View {
        NavigationStack {
            List {
                if query.isEmpty {
                    Section {
                        ForEach(["Side shoulder", "Upper chest", "Lats", "Rotator cuff", "Glutes", "Squat"], id: \.self) { s in
                            Button(s) { query = s }.foregroundStyle(Theme.ink)
                        }
                    } header: {
                        SmallLabel(text: "Try")
                    }
                    .listRowBackground(Theme.raise)
                } else {
                    let results = app.searchIndex?.search(query, limit: 40) ?? []
                    if results.isEmpty {
                        Text("Nothing found. Try another name.").foregroundStyle(Theme.soft).listRowBackground(Color.clear)
                    }
                    ForEach(results) { r in
                        Button { onPick(r) } label: { row(r) }.listRowBackground(Theme.raise)
                    }
                }
            }
            .pageList()
            .searchable(text: $query, placement: .navigationBarDrawer(displayMode: .always), prompt: "Muscle, group or exercise")
            .navigationTitle("Search")
            .navigationBarTitleDisplayMode(.inline)
            .toolbar { ToolbarItem(placement: .cancellationAction) { Button("Close", action: onClose) } }
        }
    }

    private func row(_ r: SearchResult) -> some View {
        HStack(spacing: 14) {
            Image(systemName: r.kind == .exercise ? "figure.strengthtraining.traditional" : r.kind == .group ? "circle.grid.2x2" : "figure.stand")
                .frame(width: 24).foregroundStyle(Theme.helps)
            VStack(alignment: .leading, spacing: 2) {
                Text(r.title).foregroundStyle(Theme.ink)
                Text(r.subtitle).font(Theme.text(13)).foregroundStyle(Theme.soft).lineLimit(1)
            }
        }
    }
}
