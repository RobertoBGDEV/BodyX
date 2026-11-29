import SwiftUI

/// One screen, no account wall: the sculpture unveils behind the title.
struct OnboardingView: View {
    @EnvironmentObject private var app: AppModel
    @AppStorage("onboarded") private var onboarded = false
    @AppStorage("goals") private var goalsRaw = ""
    @State private var goals: Set<String> = ["Build muscle"]

    private let options = ["Build muscle", "Get stronger", "Learn anatomy", "Train pain-free"]

    var body: some View {
        ZStack(alignment: .bottom) {
            SculptureView(controller: app.sculpture)
                .ignoresSafeArea()
            LinearGradient(colors: [.clear, Color(hex: 0x0B0C0F, opacity: 0.55), Color(hex: 0x0B0C0F)], startPoint: .top, endPoint: .bottom)
                .frame(height: 470)
                .ignoresSafeArea()
                .allowsHitTesting(false)
            VStack(alignment: .leading, spacing: 16) {
                (Text("Every muscle.\nEvery lift.\n") + Text("Explained.").italic().foregroundColor(Color(hex: 0xFFB08F)))
                    .font(Theme.display(42))
                    .foregroundStyle(.white)
                Text("Touch the sculpture to see what each muscle does and which exercises train it, backed by published studies.")
                    .font(.system(size: 15)).foregroundStyle(Color(hex: 0xC9CDD4))
                Eyebrow(text: "What brings you here?")
                FlowChips(options: options, selected: $goals)
                Button {
                    goalsRaw = goals.sorted().joined(separator: ",")
                    onboarded = true
                    app.sculpture.resetView()
                } label: {
                    Text("Unveil my atlas").frame(maxWidth: .infinity)
                }
                .buttonStyle(EmberButtonStyle())
                .padding(.top, 4)
            }
            .padding(22)
        }
        .onAppear {
            app.sculpture.animate(to: .init(target: [0, 1.05, 0], yaw: -0.55, pitch: 0.05, distance: 3.6), duration: 2.4)
        }
    }
}

struct FlowChips: View {
    let options: [String]
    @Binding var selected: Set<String>
    var body: some View {
        VStack(alignment: .leading, spacing: 8) {
            ForEach(stride(from: 0, to: options.count, by: 2).map { Array(options[$0..<min($0 + 2, options.count)]) }, id: \.self) { row in
                HStack(spacing: 8) {
                    ForEach(row, id: \.self) { o in
                        let on = selected.contains(o)
                        Button {
                            if on { selected.remove(o) } else { selected.insert(o) }
                            Haptics.tick()
                        } label: {
                            Text(o).font(.system(size: 14, weight: on ? .semibold : .medium))
                                .padding(.horizontal, 14).padding(.vertical, 10)
                                .background(on ? Color.white : Color.white.opacity(0.08), in: Capsule())
                                .overlay(Capsule().stroke(Color.white.opacity(on ? 0 : 0.25)))
                                .foregroundStyle(on ? Theme.ink : .white)
                        }
                        .buttonStyle(.plain)
                        .accessibilityAddTraits(on ? .isSelected : [])
                    }
                }
            }
        }
    }
}
