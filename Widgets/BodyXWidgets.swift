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
            Text("MUSCLE OF THE DAY")
                .font(.system(size: 9, weight: .medium, design: .monospaced))
                .tracking(1.2)
                .foregroundStyle(Color(red: 0.64, green: 0.66, blue: 0.70))
            Text(entry.fact.name)
                .font(.system(size: 22, weight: .regular, design: .serif))
                .foregroundStyle(.white)
                .minimumScaleFactor(0.7)
            Text(entry.fact.fact)
                .font(.system(size: 11.5))
                .foregroundStyle(Color(red: 0.79, green: 0.8, blue: 0.83))
            Spacer(minLength: 0)
        }
        .containerBackground(for: .widget) { Color(red: 0.067, green: 0.075, blue: 0.09) }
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
    private let ember = Color(red: 1, green: 0.353, blue: 0.122)

    var body: some WidgetConfiguration {
        ActivityConfiguration(for: RestActivityAttributes.self) { context in
            VStack(alignment: .leading, spacing: 8) {
                HStack {
                    Text(context.attributes.sessionTitle).font(.system(size: 18, weight: .regular, design: .serif))
                    Spacer()
                    Text(timerInterval: Date()...max(Date(), context.state.endDate), countsDown: true)
                        .font(.system(size: 22, weight: .medium, design: .monospaced))
                        .foregroundStyle(ember)
                        .multilineTextAlignment(.trailing)
                        .frame(width: 90)
                }
                Text("Next · \(context.state.exerciseName)").font(.system(size: 12.5)).foregroundStyle(.secondary)
                Text(context.state.nextSet).font(.system(size: 14, weight: .semibold))
            }
            .padding(14)
            .activityBackgroundTint(Color(red: 0.12, green: 0.13, blue: 0.15))
            .activitySystemActionForegroundColor(.white)
        } dynamicIsland: { context in
            DynamicIsland {
                DynamicIslandExpandedRegion(.leading) {
                    Image(systemName: "dumbbell.fill").foregroundStyle(ember)
                }
                DynamicIslandExpandedRegion(.trailing) {
                    Text(timerInterval: Date()...max(Date(), context.state.endDate), countsDown: true)
                        .font(.system(size: 17, weight: .medium, design: .monospaced))
                        .foregroundStyle(ember)
                        .frame(width: 64)
                }
                DynamicIslandExpandedRegion(.bottom) {
                    Text("\(context.state.exerciseName) · \(context.state.nextSet)").font(.system(size: 13))
                }
            } compactLeading: {
                Image(systemName: "dumbbell.fill").foregroundStyle(ember)
            } compactTrailing: {
                Text(timerInterval: Date()...max(Date(), context.state.endDate), countsDown: true)
                    .font(.system(size: 13, weight: .medium, design: .monospaced))
                    .foregroundStyle(ember)
                    .frame(width: 44)
            } minimal: {
                Image(systemName: "timer").foregroundStyle(ember)
            }
        }
    }
}
