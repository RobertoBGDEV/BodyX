import Foundation
#if canImport(ActivityKit)
import ActivityKit

/// Live Activity for the rest timer (Lock Screen + Dynamic Island). Shared by the app and the widget extension.
struct RestActivityAttributes: ActivityAttributes {
    public struct ContentState: Codable, Hashable {
        var endDate: Date
        var exerciseName: String
        var nextSet: String
    }

    var sessionTitle: String
}
#endif
