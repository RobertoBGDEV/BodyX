import SwiftUI
import BodyXCore

/// Explore (clay bodies): the fixed circle in the middle of the view, the rest a little darker, and the legend of
/// the muscles in the circle, like a colour-coded anatomy chart. The sculpture does the rest: one finger walks round
/// the body and along it, a pinch comes closer, a tap brings a muscle to the middle and opens its sheet.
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
                        .stroke(Color.white.opacity(0.55), lineWidth: 1.5)
                        .frame(width: 2 * r, height: 2 * r)
                        .position(x: geo.size.width / 2, y: geo.size.height / 2)
                }
            }
            .ignoresSafeArea()
            .allowsHitTesting(false)
            .accessibilityHidden(true)

            VStack(spacing: 0) {
                header
                Spacer()
                legend
                    .padding(.horizontal, 12)
                    .padding(.bottom, 8)
            }
        }
        .foregroundStyle(Color.white)
    }

    private var header: some View {
        HStack(alignment: .center, spacing: 8) {
            VStack(alignment: .leading, spacing: 2) {
                Text("Explore").font(Theme.display(30))
                Text("\(app.variant.title.uppercased()) · IN THE CIRCLE")
                    .font(Theme.mono(10, weight: .medium)).tracking(1.8)
                    .foregroundStyle(Color(white: 0.7))
            }
            Spacer()
            Button { sculpture.recentreExplore() } label: {
                Image(systemName: "scope").font(.system(size: 17, weight: .semibold)).frame(width: 44, height: 44)
            }
            .glassCapsule()
            .accessibilityLabel("Back to the middle of the body")
            Button { app.exploring = false } label: {
                Image(systemName: "xmark").font(.system(size: 16, weight: .semibold)).frame(width: 44, height: 44)
            }
            .glassCapsule()
            .accessibilityLabel("Leave explore")
        }
        .padding(.horizontal, 18)
        .padding(.top, 8)
    }

    private var legend: some View {
        VStack(alignment: .leading, spacing: 10) {
            Text("Drag to walk round the body and move up and down it. Muscles light up as they pass through the circle; tap one to read about it.")
                .font(.system(size: 12.5))
                .foregroundStyle(Color(white: 0.72))
                .fixedSize(horizontal: false, vertical: true)
            if app.exploreLegend.isEmpty {
                Text("No muscle in the circle. Move along the body.")
                    .font(.system(size: 13))
                    .foregroundStyle(Color(white: 0.72))
            } else {
                LazyVGrid(columns: [GridItem(.flexible(), spacing: 8), GridItem(.flexible(), spacing: 8)], alignment: .leading, spacing: 6) {
                    ForEach(app.exploreLegend) { item in
                        Button { app.select(item.ids.first) } label: {
                            HStack(alignment: .top, spacing: 9) {
                                RoundedRectangle(cornerRadius: 5, style: .continuous)
                                    .fill(Color(uiColor: item.color))
                                    .frame(width: 20, height: 20)
                                    .overlay(RoundedRectangle(cornerRadius: 5, style: .continuous).stroke(Color.black.opacity(0.35), lineWidth: 1))
                                VStack(alignment: .leading, spacing: 1) {
                                    Text(item.name).font(.system(size: 14, weight: .semibold)).lineLimit(2)
                                    if let does = item.does {
                                        Text(does).font(.system(size: 11)).foregroundStyle(Color(white: 0.7)).lineLimit(1)
                                    }
                                }
                                Spacer(minLength: 0)
                            }
                            .contentShape(Rectangle())
                        }
                        .buttonStyle(.plain)
                        .accessibilityLabel("\(item.name)\(item.does.map { ": " + $0 } ?? "")")
                        .transition(.opacity.combined(with: .move(edge: .leading)))
                    }
                }
                .animation(.easeOut(duration: 0.25), value: app.exploreLegend.map(\.id))
            }
        }
        .padding(14)
        .frame(maxWidth: 560, alignment: .leading)
        .glassSurface(cornerRadius: 24)
    }
}
