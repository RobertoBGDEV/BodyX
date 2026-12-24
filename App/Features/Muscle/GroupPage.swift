import SwiftUI
import BodyXCore

/// A muscle group: what it does and its muscles, those on the surface first.
struct GroupPage: View {
    @EnvironmentObject private var app: AppModel
    @Environment(\.embedsBody) private var embedsBody
    let group: String

    private var info: BodyGroup { BodyGroup.named(group) }

    var body: some View {
        let muscles = app.muscles(inGroup: group)
        let n = muscles.surface.count + muscles.deep.count
        let main = (app.library?.exercises(forGroup: group) ?? []).filter { $0.role == .primary }.count
        ScrollView {
            VStack(alignment: .leading, spacing: 18) {
                if embedsBody { BodyWindow() }
                VStack(alignment: .leading, spacing: 6) {
                    Text(info.name).font(Theme.display(24)).accessibilityAddTraits(.isHeader)
                    Text("\(n) \(n == 1 ? "muscle" : "muscles")" + (main > 0 ? ", the main one in \(main) \(main == 1 ? "exercise" : "exercises")" : ""))
                        .font(Theme.text(14)).foregroundStyle(Theme.soft)
                    Text(info.blurb).padding(.top, 6)
                }
                rows(muscles.surface)
                if !muscles.deep.isEmpty {
                    Heading(title: "Deep inside")
                    rows(muscles.deep)
                }
            }
            .frame(maxWidth: .infinity, alignment: .leading)
            .padding(20)
        }
        .page()
        .navigationBarTitleDisplayMode(.inline)
        .onAppear { app.showGroup(group) }
    }

    private func rows(_ list: [Structure]) -> some View {
        VStack(alignment: .leading, spacing: 0) {
            ForEach(list) { s in
                NavigationLink(value: MuscleRoute(id: s.id)) {
                    HStack {
                        VStack(alignment: .leading, spacing: 2) {
                            Text(app.name(of: s)).foregroundStyle(Theme.ink)
                            if app.name(of: s) != s.name { Text(s.name).font(Theme.text(13)).foregroundStyle(Theme.soft) }
                        }
                        Spacer()
                    }
                    .padding(.vertical, 10)
                    .contentShape(Rectangle())
                }
                .buttonStyle(.plain)
            }
        }
    }
}
