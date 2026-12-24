import WidgetKit
import SwiftUI
import ActivityKit

@main
struct BodyXWidgetBundle: WidgetBundle {
    var body: some Widget {
        MuscleOfTheDayWidget()
        RestTimerLiveActivity()
    }
}

/// The app's look (App/DesignSystem/Theme.swift), as much of it as the widgets need.
enum Pearl {
    static let ink = Color(red: 0.933, green: 0.949, blue: 0.98)
    static let soft = Color(red: 0.604, green: 0.647, blue: 0.725)
    static let helps = Color(red: 0.525, green: 0.659, blue: 1)
    static func display(_ size: CGFloat) -> Font { .custom("Unbounded-Medium", size: size) }
    static func text(_ size: CGFloat) -> Font { .custom("InterTight-Regular", size: size) }
}

// MARK: - Muscle of the day

struct MuscleFact: Hashable {
    let name: String
    let fact: String
}

enum MuscleFacts {
    static let all: [MuscleFact] = [
        .init(name: "Serratus anterior", fact: "Rotates your shoulder blade so the bar can lock out overhead."),
        .init(name: "Soleus", fact: "Does most of the work in calf raises when the knee is bent."),
        .init(name: "Rectus femoris", fact: "The only quad that crosses the hip, so leg extensions train it fully."),
        .init(name: "Long head of triceps", fact: "Crosses the shoulder: overhead extensions train it at long length."),
        .init(name: "Gluteus medius", fact: "Keeps your pelvis level every time you stand on one leg."),
        .init(name: "Lower trapezius", fact: "Pulls the shoulder blades down and helps them rotate upward."),
        .init(name: "Brachialis", fact: "Pure elbow flexor under the biceps; hammer curls emphasise it."),
        .init(name: "Lateral deltoid", fact: "Builds shoulder width; cables keep it loaded at the bottom of a raise."),
        .init(name: "Adductor magnus", fact: "A powerful hip extender in deep squats, not just an inner-thigh muscle."),
        .init(name: "Hamstrings", fact: "Grew more with seated leg curls (trained long) than lying curls in a 2021 trial.")
    ]

    static func today(_ date: Date = Date()) -> MuscleFact {
        let day = Calendar.current.ordinality(of: .day, in: .era, for: date) ?? 0
        return all[day % all.count]
    }
}

struct FactEntry: TimelineEntry {
    let date: Date
    let fact: MuscleFact
}

struct FactProvider: TimelineProvider {
    func placeholder(in context: Context) -> FactEntry { FactEntry(date: Date(), fact: MuscleFacts.all[0]) }

    func getSnapshot(in context: Context, completion: @escaping (FactEntry) -> Void) {
        completion(FactEntry(date: Date(), fact: MuscleFacts.today()))
    }

    func getTimeline(in context: Context, completion: @escaping (Timeline<FactEntry>) -> Void) {
        let now = Date()
        let tomorrow = Calendar.current.startOfDay(for: now.addingTimeInterval(86_400))
        completion(Timeline(entries: [FactEntry(date: now, fact: MuscleFacts.today(now))], policy: .after(tomorrow)))
    }
}

struct MuscleOfTheDayView: View {
    let entry: FactEntry
    var body: some View {
        VStack(alignment: .leading, spacing: 6) {
            Text("Muscle of the day")
                .font(Pearl.text(12))
                .foregroundStyle(Pearl.soft)
            Text(entry.fact.name)
                .font(Pearl.display(16))
                .foregroundStyle(Pearl.ink)
                .minimumScaleFactor(0.7)
            Text(entry.fact.fact)
                .font(Pearl.text(13))
                .foregroundStyle(Pearl.soft)
            Spacer(minLength: 0)
        }
        .containerBackground(for: .widget) { LinearGradient(colors: [Color(red: 0.082, green: 0.098, blue: 0.133), Color(red: 0.016, green: 0.02, blue: 0.024)], startPoint: .top, endPoint: .bottom) }
    }
}

struct MuscleOfTheDayWidget: Widget {
    var body: some WidgetConfiguration {
        StaticConfiguration(kind: "MuscleOfTheDay", provider: FactProvider()) { entry in
            MuscleOfTheDayView(entry: entry)
        }
        .configurationDisplayName("Muscle of the day")
        .description("One muscle, one useful fact, every day.")
        .supportedFamilies([.systemSmall, .systemMedium])
    }
}

// MARK: - Rest timer Live Activity

struct RestTimerLiveActivity: Widget {
    var body: some WidgetConfiguration {
        ActivityConfiguration(for: RestActivityAttributes.self) { context in
            VStack(alignment: .leading, spacing: 8) {
                HStack {
                    Text(context.attributes.sessionTitle).font(Pearl.display(14))
                    Spacer()
                    Text(timerInterval: Date()...max(Date(), context.state.endDate), countsDown: true)
                        .font(Pearl.text(22).monospacedDigit())
                        .foregroundStyle(Pearl.helps)
                        .multilineTextAlignment(.trailing)
                        .frame(width: 90)
                }
                Text("Next · \(context.state.exerciseName)").font(Pearl.text(13)).foregroundStyle(.secondary)
                Text(context.state.nextSet).font(Pearl.text(15))
            }
            .padding(14)
            .activityBackgroundTint(Color(red: 0.051, green: 0.059, blue: 0.078))
            .activitySystemActionForegroundColor(.white)
        } dynamicIsland: { context in
            DynamicIsland {
                DynamicIslandExpandedRegion(.leading) {
                    Image(systemName: "dumbbell.fill").foregroundStyle(Pearl.helps)
                }
                DynamicIslandExpandedRegion(.trailing) {
                    Text(timerInterval: Date()...max(Date(), context.state.endDate), countsDown: true)
                        .font(Pearl.text(17).monospacedDigit())
                        .foregroundStyle(Pearl.helps)
                        .frame(width: 64)
                }
                DynamicIslandExpandedRegion(.bottom) {
                    Text("\(context.state.exerciseName) · \(context.state.nextSet)").font(Pearl.text(14))
                }
            } compactLeading: {
                Image(systemName: "dumbbell.fill").foregroundStyle(Pearl.helps)
            } compactTrailing: {
                Text(timerInterval: Date()...max(Date(), context.state.endDate), countsDown: true)
                    .font(Pearl.text(13).monospacedDigit())
                    .foregroundStyle(Pearl.helps)
                    .frame(width: 44)
            } minimal: {
                Image(systemName: "timer").foregroundStyle(Pearl.helps)
            }
        }
    }
}
