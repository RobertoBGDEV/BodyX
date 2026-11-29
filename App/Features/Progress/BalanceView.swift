import SwiftUI
import SwiftData
import BodyXCore

/// Progress tab: the sculpture coloured by weekly volume or estimated recovery.
struct BalanceView: View {
    @EnvironmentObject private var app: AppModel
    @Query(sort: \WorkoutSession.startedAt, order: .reverse) private var sessions: [WorkoutSession]
    @State private var mode: Mode = .volume

    enum Mode: String, CaseIterable { case volume = "Volume", recovery = "Recovery" }

    private var logged: [LoggedSession] { sessions.map { $0.logged() } }
    private var groupSets: [String: Double] {
        guard let library = app.library else { return [:] }
        return TrainingAnalytics.setsByGroup(sessions: logged, library: library)
    }
    private var recovery: [String: Double] {
        guard let library = app.library else { return [:] }
        return TrainingAnalytics.recovery(sessions: logged, library: library)
    }

    var body: some View {
        NavigationStack {
            ScrollView {
                VStack(alignment: .leading, spacing: 16) {
                    HStack(alignment: .bottom) {
                        VStack(alignment: .leading, spacing: 2) {
                            Eyebrow(text: "Last 7 days")
                            Text("Balance").font(Theme.display(38))
                        }
                        Spacer()
                        Picker("Mode", selection: $mode) {
                            ForEach(Mode.allCases, id: \.self) { Text($0.rawValue).tag($0) }
                        }
                        .pickerStyle(.segmented)
                        .frame(width: 190)
                    }
                    ZStack(alignment: .topTrailing) {
                        SculptureView(controller: app.sculpture)
                            .frame(height: 430)
                            .clipShape(RoundedRectangle(cornerRadius: 26, style: .continuous))
                        Button {
                            app.sculpture.isShowingBack ? app.sculpture.showFront() : app.sculpture.showBack()
                        } label: {
                            Image(systemName: "arrow.triangle.2.circlepath").frame(width: 44, height: 44)
                        }
                        .glassCapsule()
                        .padding(10)
                        .accessibilityLabel("Turn the sculpture")
                    }
                    legend
                    if sessions.isEmpty {
                        Text("Log a session in Train and this map fills in. Each completed set warms the muscles it trains.")
                            .font(.system(size: 14)).foregroundStyle(Theme.secondaryText)
                    }
                    insightsCard
                }
                .padding(18)
            }
            .background(Theme.plaster.ignoresSafeArea())
            .onAppear(perform: repaint)
            .onChange(of: mode) { _, _ in repaint() }
            .onChange(of: sessions.count) { _, _ in repaint() }
            .onDisappear { app.paintSelection() }
        }
    }

    private func repaint() {
        app.sculpture.isolate(nil)
        if mode == .volume { app.paintHeat(groupSets: groupSets) } else { app.paintRecovery(recovery) }
        app.sculpture.animate(to: .fullBody)
    }

    private var legend: some View {
        VStack(alignment: .leading, spacing: 6) {
            if mode == .volume {
                LinearGradient(colors: Theme.heatStops.map { Color(uiColor: $0.1) }, startPoint: .leading, endPoint: .trailing)
                    .frame(height: 10).clipShape(Capsule())
                HStack { Text("0"); Spacer(); Text("5"); Spacer(); Text("10"); Spacer(); Text("15"); Spacer(); Text("20+ sets") }
            } else {
                LinearGradient(colors: [Color(hex: 0x3A3F47), Color(hex: 0xE9F2EE)], startPoint: .leading, endPoint: .trailing)
                    .frame(height: 10).clipShape(Capsule())
                HStack { Text("Fatigued"); Spacer(); Text("Recovering"); Spacer(); Text("Fresh") }
            }
        }
        .font(Theme.mono(10.5))
        .foregroundStyle(Theme.secondaryText)
    }

    private var insightsCard: some View {
        VStack(alignment: .leading, spacing: 10) {
            Text(mode == .volume ? "This week's gaps" : "Ready to train").font(.system(size: 17, weight: .bold))
            if mode == .volume {
                ForEach(TrainingAnalytics.insights(groupSets: groupSets)) { i in
                    HStack(spacing: 10) {
                        Circle().fill(Color(uiColor: Theme.heatColor(TrainingAnalytics.heat(sets: i.sets)))).frame(width: 10, height: 10)
                        Text(i.message).font(.system(size: 13.5))
                        Spacer()
                    }
                    .onTapGesture { app.selectGroupHighlightOnly(i.group) }
                }
            } else {
                let sorted = recovery.filter { ["chest", "shoulders", "lats", "upper_back", "biceps", "triceps", "quads", "hamstrings", "glutes", "calves", "abs"].contains($0.key) }
                    .sorted { $0.value < $1.value }
                ForEach(sorted, id: \.key) { item in
                    HStack {
                        Text(BodyGroup.named(item.key).name).font(.system(size: 14, weight: .semibold))
                        Spacer()
                        Text("\(Int(item.value * 100))%").font(Theme.mono(13, weight: .medium))
                    }
                }
                Text("Estimate from your log, not a measurement.").font(.system(size: 11.5)).foregroundStyle(Theme.secondaryText)
            }
        }
        .card()
    }
}
