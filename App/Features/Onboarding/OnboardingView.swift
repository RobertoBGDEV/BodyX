import SwiftUI

/// One screen, no account: the body, what the app is for, and a button.
struct OnboardingView: View {
    @EnvironmentObject private var app: AppModel
    @AppStorage("onboarded") private var onboarded = false

    var body: some View {
        ZStack(alignment: .bottom) {
            Theme.background.ignoresSafeArea()
            SculptureView(controller: app.sculpture)
                .ignoresSafeArea()
            LinearGradient(colors: [Theme.bottom.opacity(0), Theme.bottom.opacity(0.75), Theme.bottom], startPoint: .top, endPoint: .bottom)
                .frame(height: 420)
                .ignoresSafeArea()
                .allowsHitTesting(false)
            VStack(alignment: .leading, spacing: 16) {
                Text("Every muscle,\nlit up").font(Theme.display(30))
                Text("Touch the body to see what a muscle does, which exercises train it and how hard they make it work. It all comes from published studies.")
                    .foregroundStyle(Theme.soft)
                Button {
                    onboarded = true
                    app.sculpture.resetView()
                } label: {
                    Text("Start").frame(maxWidth: .infinity)
                }
                .buttonStyle(PillButtonStyle(glows: true))
                .padding(.top, 8)
            }
            .foregroundStyle(Theme.ink)
            .padding(24)
        }
        .onAppear {
            app.sculpture.animate(to: .init(target: [0, 0.95, 0], yaw: -0.55, pitch: 0.05, distance: 4.4), duration: 2.4)
        }
    }
}
