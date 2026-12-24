import SwiftUI
import BodyXCore

/// Explore: the fixed circle in the middle of the view, the rest a little darker, and the names of the muscles in the
/// circle, each with its colour. The sculpture does the rest: one finger walks round the body and along it, a pinch
/// comes closer, a tap brings a muscle to the middle and opens its page.
struct ExploreOverlay: View {
    @EnvironmentObject private var app: AppModel
    @ObservedObject var sculpture: SculptureController

    var body: some View {
        ZStack {
            // the same circle as SculptureController.exploreCircle: about a fifth of the height, narrower on a
            // phone held upright
            GeometryReader { geo in
                let r = min(0.18 * geo.size.height, 0.34 * geo.size.width)
                ZStack {
                    RadialGradient(colors: [Color.black.opacity(0), Color.black.opacity(0.42)], center: .center,
                                   startRadius: r + 2, endRadius: r + 110)
                    Circle()
                        .stroke(Theme.main.opacity(0.55), lineWidth: 1.5)
                        .frame(width: 2 * r, height: 2 * r)
                        .position(x: geo.size.width / 2, y: geo.size.height / 2)
                }
            }
            .ignoresSafeArea()
            .allowsHitTesting(false)
            .accessibilityHidden(true)

            if app.page == nil {
                VStack {
                    Spacer()
                    legend.padding(.horizontal, 12).padding(.bottom, 8)
                }
            }
        }
        .foregroundStyle(Theme.ink)
    }

    private var legend: some View {
        VStack(alignment: .leading, spacing: 10) {
            if app.exploreLegend.isEmpty {
                Text("No muscle in the circle. Drag to move along the body and walk round it.")
                    .font(Theme.text(14)).foregroundStyle(Theme.soft)
            } else {
                LazyVGrid(columns: [GridItem(.flexible(), spacing: 8), GridItem(.flexible(), spacing: 8)], alignment: .leading, spacing: 10) {
                    ForEach(app.exploreLegend) { item in
                        Button { app.select(item.ids.first) } label: {
                            HStack(alignment: .top, spacing: 9) {
                                Circle().fill(Color(uiColor: item.color)).frame(width: 14, height: 14).padding(.top, 3)
                                VStack(alignment: .leading, spacing: 1) {
                                    Text(item.name).font(Theme.text(15, .medium)).lineLimit(2)
                                    if let does = item.does {
                                        Text(does).font(Theme.text(12)).foregroundStyle(Theme.soft).lineLimit(1)
                                    }
                                }
                                Spacer(minLength: 0)
                            }
                            .contentShape(Rectangle())
                        }
                        .buttonStyle(.plain)
                        .accessibilityLabel("\(item.name)\(item.does.map { ": " + $0 } ?? "")")
                        .transition(.opacity)
                    }
                }
                .animation(.easeOut(duration: 0.25), value: app.exploreLegend.map(\.id))
            }
        }
        .padding(18)
        .frame(maxWidth: 560, alignment: .leading)
        .panel()
    }
}
