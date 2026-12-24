import SwiftUI
import BodyXCore

/// How the body moves through a rep: a dot that runs along it (or follows the finger), each joint's little figure
/// swinging through its range, and how hard each muscle works in each phase. The body's muscles follow the same dot.
struct MovementPart: View {
    let research: ExerciseResearch
    @ObservedObject var player: RepPlayer

    private var kind: RepKind { research.rep ?? .positions }
    private var measuredRanges: [RangeOfMotion] { research.rom.filter { $0.drawing != nil } }

    var body: some View {
        VStack(alignment: .leading, spacing: 22) {
            if kind == .hold {
                Text("You hold this one still, so the muscles work at one steady level.")
            } else {
                running(each: 1.0 / 30) { t in Scrubber(research: research, kind: kind, player: player, moment: t) }
            }
            if !research.rom.isEmpty { joints }
            if research.phaseMuscles.isEmpty {
                Text("No study has looked at how the work changes through this rep, so the muscles keep one steady light.")
                    .foregroundStyle(Theme.soft)
            } else {
                VStack(alignment: .leading, spacing: 12) {
                    Heading(title: "How hard each muscle works")
                    running(each: 1.0 / 10) { t in
                        PhaseGrid(research: research, current: kind == .hold ? nil : Rep.phase(kind, phases: research.phases.count, t))
                    }
                    EvidenceKey()
                }
            }
            if let h = research.hardest {
                VStack(alignment: .leading, spacing: 6) {
                    Heading(title: "Hardest part")
                    Text(h.text)
                    Cites(ids: h.studies)
                }
                .card()
                .lit(true, in: RoundedRectangle(cornerRadius: 24, style: .continuous))
            }
        }
    }

    /// Something that moves with the rep: drawn again as it runs, and when the finger moves the dot.
    private func running<Content: View>(each interval: Double, @ViewBuilder _ content: @escaping (Double) -> Content) -> some View {
        TimelineView(.animation(minimumInterval: interval, paused: !player.playing)) { context in
            content(player.moment(context.date))
        }
    }

    private var joints: some View {
        let words = research.rom.filter { $0.drawing == nil }
        return VStack(alignment: .leading, spacing: 12) {
            Heading(title: "How you move")
            if !measuredRanges.isEmpty {
                running(each: 1.0 / 30) { t in
                    let p = Rep.travel(kind, t)
                    Grid(horizontalSpacing: 10, verticalSpacing: 10) {
                        ForEach(Array(stride(from: 0, to: measuredRanges.count, by: 2)), id: \.self) { i in
                            GridRow {
                                if i + 1 < measuredRanges.count {
                                    JointCard(range: measuredRanges[i], progress: p, wide: false)
                                    JointCard(range: measuredRanges[i + 1], progress: p, wide: false)
                                } else {
                                    JointCard(range: measuredRanges[i], progress: p, wide: true).gridCellColumns(2)
                                }
                            }
                        }
                    }
                }
            }
            ForEach(Array(words.enumerated()), id: \.offset) { _, r in
                VStack(alignment: .leading, spacing: 1) {
                    Text(r.joint.capitalizedFirst).font(Theme.text(16, .semibold))
                    Text(r.text).foregroundStyle(Theme.soft)
                }
            }
        }
    }
}

/// Play or hold, the track with its dot and the hardest place marked, and the names of the phases under it.
struct Scrubber: View {
    let research: ExerciseResearch
    let kind: RepKind
    @ObservedObject var player: RepPlayer
    let moment: Double

    private var n: Int { research.phases.count }
    private var current: Int { Rep.phase(kind, phases: n, moment) }
    /// where the dot is, 0 … 1
    private var place: Double { kind == .positions ? Rep.travel(kind, moment) : moment }

    private func move(to x: Double) {
        let x = min(max(x, 0), 1)
        player.hold(at: kind == .positions ? Rep.time(at: x) : min(x, 0.9999))
    }

    var body: some View {
        VStack(alignment: .leading, spacing: 8) {
            HStack(spacing: 12) {
                RoundButton(icon: player.playing ? "pause.fill" : "play.fill", label: player.playing ? "Pause" : "Play", on: true) { player.toggle() }
                VStack(alignment: .leading, spacing: 1) {
                    if research.phases.indices.contains(current) { Text(research.phases[current].name).font(Theme.text(16, .medium)) }
                    Text("Drag the dot to move through the rep").font(Theme.text(13)).foregroundStyle(Theme.soft)
                }
            }
            track
            HStack(alignment: .top, spacing: 8) {
                ForEach(Array(research.phases.enumerated()), id: \.offset) { i, p in
                    Text(p.name)
                        .font(Theme.text(13))
                        .foregroundStyle(i == current ? Theme.ink : Theme.soft)
                        .multilineTextAlignment(alignment(i) == .leading ? .leading : alignment(i) == .trailing ? .trailing : .center)
                        .frame(maxWidth: .infinity, alignment: alignment(i))
                }
            }
            .accessibilityHidden(true)
        }
    }

    /// Places stand under their point of the track, so the first and the last keep to its ends.
    private func alignment(_ i: Int) -> Alignment {
        guard kind == .positions else { return .center }
        return i == 0 ? .leading : i == n - 1 ? .trailing : .center
    }

    private var track: some View {
        GeometryReader { geo in
            let w = geo.size.width - 20
            ZStack(alignment: .leading) {
                Capsule().fill(Theme.main.opacity(0.14)).frame(height: 4)
                if kind == .directions {
                    Capsule().fill(Theme.main.opacity(0.3)).frame(width: 3, height: 14).offset(x: geo.size.width / 2 - 1.5)
                }
                if let i = research.phases.firstIndex(where: { $0.id == research.hardest?.phase }) {
                    Circle().strokeBorder(Theme.helps, lineWidth: 2).frame(width: 16, height: 16)
                        .offset(x: 2 + w * Rep.place(kind, phases: n, of: i))
                }
                Circle().fill(Theme.main).frame(width: 20, height: 20)
                    .background(Circle().fill(Theme.main.opacity(0.16)).frame(width: 30, height: 30))
                    .offset(x: w * place)
            }
            .frame(maxHeight: .infinity)
            .contentShape(Rectangle())
            .gesture(DragGesture(minimumDistance: 0).onChanged { move(to: ($0.location.x - 10) / max(w, 1)) })
        }
        .frame(height: 44)
        .accessibilityElement()
        .accessibilityLabel("Where you are in the rep")
        .accessibilityValue(research.phases.indices.contains(current) ? research.phases[current].name : "")
        .accessibilityAdjustableAction { direction in
            let step = direction == .increment ? 1 : -1
            move(to: Rep.place(kind, phases: n, of: min(max(current + step, 0), n - 1)))
        }
    }
}

struct JointCard: View {
    let range: RangeOfMotion
    let progress: Double
    let wide: Bool

    var body: some View {
        let held = range.heldAt
        let degrees = Int((held ?? range.movement ?? 0).rounded())
        let layout = wide ? AnyLayout(HStackLayout(alignment: .center, spacing: 14)) : AnyLayout(VStackLayout(alignment: .leading, spacing: 4))
        layout {
            if let d = range.drawing {
                JointFigure(dial: d.dial, from: d.from, to: d.to, progress: progress)
                    .frame(maxWidth: 150)
                    .frame(maxWidth: .infinity)
            }
            VStack(alignment: .leading, spacing: 2) {
                Text("\(degrees)°").font(Theme.display(20))
                Text(range.joint).font(Theme.text(15, .semibold))
                Text((held == nil ? "" : "Held at this angle. ") + range.text + (range.measured == true ? "" : " (the usual range, not measured)"))
                    .font(Theme.text(13)).foregroundStyle(Theme.soft)
                    .fixedSize(horizontal: false, vertical: true)
            }
            .frame(maxWidth: .infinity, alignment: .leading)
        }
        .padding(14)
        .frame(maxWidth: .infinity, maxHeight: .infinity, alignment: .top)
        .background(Theme.raise, in: RoundedRectangle(cornerRadius: 24, style: .continuous))
        .accessibilityElement(children: .combine)
    }
}

/// A joint's little figure (BodyXCore JointDial): the part that stays, the range as a soft band, and the part that
/// swings, `progress` of the way from the start of the movement to its end.
struct JointFigure: View {
    let dial: JointDial
    let from: Double
    let to: Double
    let progress: Double

    var body: some View {
        Canvas { context, size in
            let k = min(size.width, size.height) / 100, f = dial.figure
            func point(_ p: SIMD2<Double>) -> CGPoint { CGPoint(x: p.x * k, y: p.y * k) }
            func line(_ a: SIMD2<Double>, _ b: SIMD2<Double>) -> Path {
                var p = Path()
                p.move(to: point(a))
                p.addLine(to: point(b))
                return p
            }
            func disc(_ c: SIMD2<Double>, _ r: Double) -> Path {
                Path(ellipseIn: CGRect(x: (c.x - r) * k, y: (c.y - r) * k, width: 2 * r * k, height: 2 * r * k))
            }
            func limb(_ width: Double) -> StrokeStyle { StrokeStyle(lineWidth: width * k, lineCap: .round) }

            if abs(to - from) >= 0.5 {
                var band = Path()
                let steps = max(2, Int(abs(to - from) / 3))
                for i in 0...steps {
                    let p = point(dial.tip(from + (to - from) * Double(i) / Double(steps), f.length - 8))
                    if i == 0 { band.move(to: p) } else { band.addLine(to: p) }
                }
                context.stroke(band, with: .color(Theme.helps.opacity(0.24)), style: StrokeStyle(lineWidth: 16 * k, lineJoin: .round))
                for end in [from, to] {
                    context.stroke(line(f.at, dial.tip(end, f.length)), with: .color(Theme.main.opacity(0.5)),
                                   style: StrokeStyle(lineWidth: 1.3 * k, lineCap: .round, dash: [1.5 * k, 4 * k]))
                }
            }
            if let head = f.head { context.fill(disc(head, 6.5), with: .color(Theme.still)) }
            for s in f.still { context.stroke(line(SIMD2(s.x, s.y), SIMD2(s.z, s.w)), with: .color(Theme.still), style: limb(7)) }
            let now = from + (to - from) * progress
            let arm = line(f.at, dial.tip(now, f.length))
            context.stroke(arm, with: .color(Theme.main.opacity(0.14)), style: limb(13))
            context.stroke(arm, with: .color(Theme.main), style: limb(7))
            if f.headSwings { context.fill(disc(dial.tip(now, f.length + 11), 6.5), with: .color(Theme.main)) }
            context.fill(disc(f.at, 4), with: .color(Theme.bottom))
            context.stroke(disc(f.at, 4), with: .color(Theme.main), lineWidth: 2 * k)
        }
        .aspectRatio(1, contentMode: .fit)
        .accessibilityHidden(true)
    }
}

/// Phases across, muscles down: how high each bar stands is how hard that muscle works in that phase. The phase the
/// rep is in is bright.
struct PhaseGrid: View {
    let research: ExerciseResearch
    /// nil: every phase is bright (nothing moves)
    let current: Int?

    var body: some View {
        Grid(alignment: .bottom, horizontalSpacing: 4, verticalSpacing: 0) {
            GridRow {
                Color.clear.frame(width: 1, height: 1)
                ForEach(Array(research.phases.enumerated()), id: \.offset) { i, p in
                    Text(p.name).font(Theme.text(13)).multilineTextAlignment(.center)
                        .foregroundStyle(current == nil || current == i ? Theme.ink : Theme.soft)
                        .frame(maxWidth: .infinity)
                        .padding(.bottom, 8)
                }
            }
            ForEach(Array(research.phaseMuscles.enumerated()), id: \.offset) { _, m in
                GridRow {
                    Text(m.name.capitalizedFirst).font(Theme.text(14))
                        .frame(width: 112, alignment: .leading)
                        .padding(.bottom, 9)
                    ForEach(Array(research.phases.enumerated()), id: \.offset) { i, p in
                        cell(m.level(in: p.id), of: m, bright: current == nil || current == i)
                    }
                }
                Divider().overlay(Theme.line)
            }
        }
    }

    @ViewBuilder
    private func cell(_ level: ActivationLevel?, of m: ResearchMuscle, bright: Bool) -> some View {
        Group {
            if let level, let s = level.strength {
                Group {
                    if level.isMeasured { Capsule().fill(Theme.color(m.role)) } else { Capsule().strokeBorder(Theme.color(m.role), lineWidth: 1.5) }
                }
                .frame(width: 14, height: max(14, 38 * s))
                .opacity(bright ? 1 : 0.5)
                .accessibilityElement()
                .accessibilityLabel("\(m.name.capitalizedFirst) \(level.words ?? ""), \(level.isMeasured ? "measured in studies" : "estimated")")
            } else {
                Text("–").font(Theme.text(13)).foregroundStyle(Theme.dim).accessibilityLabel("not known")
            }
        }
        .frame(maxWidth: .infinity, minHeight: 38, alignment: .bottom)
        .padding(.vertical, 8)
    }
}
