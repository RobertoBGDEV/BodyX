import SwiftUI
import SwiftData

@main
struct BodyXApp: App {
    @StateObject private var app = AppModel()

    init() { Theme.dressBars() }

    var body: some Scene {
        WindowGroup {
            RootView()
                .environmentObject(app)
                .task { await app.load() }
                .font(Theme.text(16))
                .tint(Theme.main)
                .preferredColorScheme(.dark)
        }
        .modelContainer(for: [WorkoutSession.self, WorkoutExercise.self, WorkoutSet.self])
    }
}

struct RootView: View {
    @EnvironmentObject private var app: AppModel
    @AppStorage("onboarded") private var onboarded = false

    var body: some View {
        if !onboarded {
            OnboardingView()
        } else {
            TabView(selection: $app.tab) {
                AtlasView(sculpture: app.sculpture)
                    .tabItem { Label("Atlas", systemImage: "figure.stand") }
                    .tag(AppModel.AppTab.atlas)
                ExerciseLibraryView()
                    .tabItem { Label("Exercises", systemImage: "list.bullet") }
                    .tag(AppModel.AppTab.library)
                if AppModel.showsTraining {
                    TrainView()
                        .tabItem { Label("Train", systemImage: "dumbbell") }
                        .tag(AppModel.AppTab.train)
                    BalanceView()
                        .tabItem { Label("Progress", systemImage: "chart.bar.xaxis") }
                        .tag(AppModel.AppTab.progress)
                }
                AskView()
                    .tabItem { Label("Ask", systemImage: "sparkles") }
                    .tag(AppModel.AppTab.ask)
            }
            .onChange(of: app.tab) { _, tab in
                Haptics.tick()
                if tab == .atlas { app.paintSelection() }
            }
        }
    }
}
