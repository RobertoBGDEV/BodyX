import Foundation
import SwiftUI
#if canImport(ActivityKit)
import ActivityKit
#endif

/// Rest timer with a Live Activity mirror on the Lock Screen and in the Dynamic Island.
@MainActor
final class RestTimer: ObservableObject {
    @Published private(set) var endDate: Date?
    @Published private(set) var duration: TimeInterval = 90
    @Published private(set) var now = Date()
    private var ticker: Timer?
    private var warned = false

    #if canImport(ActivityKit)
    private var activity: Activity<RestActivityAttributes>?
    #endif

    var remaining: TimeInterval { max(0, (endDate ?? now).timeIntervalSince(now)) }
    var isRunning: Bool { endDate != nil && remaining > 0 }
    var progress: Double { duration > 0 ? 1 - remaining / duration : 0 }

    func start(seconds: TimeInterval, exercise: String, nextSet: String, session: String) {
        duration = seconds
        endDate = Date().addingTimeInterval(seconds)
        warned = false
        startTicker()
        startActivity(exercise: exercise, nextSet: nextSet, session: session)
    }

    func add(_ seconds: TimeInterval) {
        guard let end = endDate else { return }
        endDate = end.addingTimeInterval(seconds)
        duration += seconds
        updateActivity()
    }

    func skip() { finish() }

    private func startTicker() {
        ticker?.invalidate()
        ticker = Timer.scheduledTimer(withTimeInterval: 0.25, repeats: true) { [weak self] _ in
            MainActor.assumeIsolated { self?.tick() }
        }
    }

    private func tick() {
        now = Date()
        guard endDate != nil else { return }
        if remaining <= 10 && !warned {
            warned = true
            Haptics.tick()
        }
        if remaining <= 0 { finish(); Haptics.success() }
    }

    private func finish() {
        endDate = nil
        ticker?.invalidate()
        ticker = nil
        endActivity()
    }

    // MARK: - Live Activity

    private func startActivity(exercise: String, nextSet: String, session: String) {
        #if canImport(ActivityKit)
        guard ActivityAuthorizationInfo().areActivitiesEnabled, let end = endDate else { return }
        endActivity()
        let state = RestActivityAttributes.ContentState(endDate: end, exerciseName: exercise, nextSet: nextSet)
        activity = try? Activity.request(attributes: RestActivityAttributes(sessionTitle: session),
                                         content: ActivityContent(state: state, staleDate: end.addingTimeInterval(120)),
                                         pushType: nil)
        #endif
    }

    private func updateActivity() {
        #if canImport(ActivityKit)
        guard let activity, let end = endDate else { return }
        var state = activity.content.state
        state.endDate = end
        Task { await activity.update(ActivityContent(state: state, staleDate: end.addingTimeInterval(120))) }
        #endif
    }

    private func endActivity() {
        #if canImport(ActivityKit)
        guard let activity else { return }
        let state = activity.content.state
        Task { await activity.end(ActivityContent(state: state, staleDate: nil), dismissalPolicy: .immediate) }
        self.activity = nil
        #endif
    }
}
