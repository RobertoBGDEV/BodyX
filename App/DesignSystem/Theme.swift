import SwiftUI
import UIKit
import BodyXCore

/// Pearl (docs/looks.md): matte black, white light, periwinkle for the muscles that help. Shapes are round, buttons
/// that are on have a glowing outline, and text is Unbounded for names and Inter Tight for everything else. The same
/// colours as web/clay.css.
enum Theme {
    // the light of the main, the helping and the steadying muscles
    static let main = Color(hex: 0xEEF2FA)
    static let helps = Color(hex: 0x86A8FF)
    static let steadies = Color(hex: 0x66779F)

    // text
    static let ink = main
    static let soft = Color(hex: 0x9AA5B9)
    static let dim = Color(hex: 0x707B90)

    // surfaces
    static let top = Color(hex: 0x151922)
    static let bottom = Color(hex: 0x040506)
    static let panel = Color(hex: 0x0D0F14, opacity: 0.78)
    static let raise = Color(hex: 0xEEF2FA, opacity: 0.055)
    static let raiseMore = Color(hex: 0xEEF2FA, opacity: 0.1)
    static let line = Color(hex: 0xEEF2FA, opacity: 0.1)
    static let track = Color(hex: 0xEEF2FA, opacity: 0.08)
    /// a part of a joint's figure that stays still
    static let still = Color(hex: 0x465068)

    static let background = LinearGradient(colors: [Color(hex: 0x0D1016), bottom], startPoint: .top, endPoint: .bottom)

    // the sculpture (UIKit colours for RealityKit)
    static let uiMain = UIColor(hex: 0xEEF2FA)
    static let uiHelps = UIColor(hex: 0x86A8FF)
    static let uiSteadies = UIColor(hex: 0x66779F)
    static let uiBackground = UIColor(hex: 0x0A0C11)
    // the older models' tissues
    static let uiMuscle = UIColor(hex: 0x5C626D)
    static let uiTendon = UIColor(hex: 0x8D8F92)
    static let uiBone = UIColor(hex: 0xA9A69C)
    static let uiEye = UIColor(hex: 0xEAE8E2)
    static let uiSkin = UIColor(hex: 0xC9A98F)
    /// the body skin while a muscle or an exercise is shown (the colour belongs to the anatomy)
    static let uiSkinGrey = UIColor(hex: 0x6E737C)
    static let uiHair = UIColor(hex: 0x1B1B1B)
    static let uiBrows = UIColor(hex: 0x241B16)
    static let uiLips = UIColor(hex: 0xB87373)
    static let uiSclera = UIColor(hex: 0xECE8E2)
    static let uiIris = UIColor(hex: 0x3B2A21)
    static let uiPupil = UIColor(hex: 0x0A0A0A)

    static func color(_ role: MuscleRole) -> Color {
        switch role {
        case .primary: return main
        case .secondary: return helps
        case .stabilizer: return steadies
        }
    }

    static func uiColor(_ role: MuscleRole) -> UIColor {
        switch role {
        case .primary: return uiMain
        case .secondary: return uiHelps
        case .stabilizer: return uiSteadies
        }
    }

    /// Weekly workload, 0 to 20 sets and more: from nearly dark to white.
    static let heatStops: [(Double, UIColor)] = [
        (0.0, UIColor(hex: 0x232A38)), (0.35, uiSteadies), (0.7, uiHelps), (1.0, uiMain)
    ]

    static func heatColor(_ t: Double) -> UIColor {
        let x = min(max(t, 0), 1)
        for i in 0..<(heatStops.count - 1) {
            let (a, ca) = heatStops[i]
            let (b, cb) = heatStops[i + 1]
            if x <= b { return ca.mixed(with: cb, amount: CGFloat((x - a) / (b - a))) }
        }
        return heatStops.last!.1
    }

    /// Names and titles (App/Fonts, Unbounded): it runs wide, so it needs smaller sizes than a system font.
    static func display(_ size: CGFloat) -> Font { .custom("Unbounded-Medium", size: size, relativeTo: .title) }

    /// Everything else (Inter Tight). Grows with the text size set on the phone.
    static func text(_ size: CGFloat, _ weight: Font.Weight = .regular) -> Font {
        let name = weight == .regular ? "InterTight-Regular" : weight == .medium ? "InterTight-Medium" : "InterTight-SemiBold"
        return .custom(name, size: size, relativeTo: .body)
    }

    /// The parts SwiftUI has no say in: the titles of the navigation bars.
    @MainActor static func dressBars() {
        let bar = UINavigationBarAppearance()
        bar.configureWithTransparentBackground()
        let ink = UIColor(hex: 0xEEF2FA)
        bar.titleTextAttributes = [.foregroundColor: ink, .font: UIFont(name: "Unbounded-Medium", size: 15) ?? .systemFont(ofSize: 17, weight: .medium)]
        bar.largeTitleTextAttributes = [.foregroundColor: ink, .font: UIFont(name: "Unbounded-Medium", size: 25) ?? .systemFont(ofSize: 32, weight: .medium)]
        UINavigationBar.appearance().standardAppearance = bar
        UINavigationBar.appearance().scrollEdgeAppearance = bar
        UINavigationBar.appearance().compactAppearance = bar
    }
}

extension Color {
    init(hex: UInt32, opacity: Double = 1) {
        self.init(.sRGB,
                  red: Double((hex >> 16) & 0xFF) / 255,
                  green: Double((hex >> 8) & 0xFF) / 255,
                  blue: Double(hex & 0xFF) / 255,
                  opacity: opacity)
    }
}

extension UIColor {
    convenience init(hex: UInt32, alpha: CGFloat = 1) {
        self.init(red: CGFloat((hex >> 16) & 0xFF) / 255,
                  green: CGFloat((hex >> 8) & 0xFF) / 255,
                  blue: CGFloat(hex & 0xFF) / 255,
                  alpha: alpha)
    }

    func mixed(with other: UIColor, amount: CGFloat) -> UIColor {
        var r1: CGFloat = 0, g1: CGFloat = 0, b1: CGFloat = 0, a1: CGFloat = 0
        var r2: CGFloat = 0, g2: CGFloat = 0, b2: CGFloat = 0, a2: CGFloat = 0
        getRed(&r1, green: &g1, blue: &b1, alpha: &a1)
        other.getRed(&r2, green: &g2, blue: &b2, alpha: &a2)
        let t = min(max(amount, 0), 1)
        return UIColor(red: r1 + (r2 - r1) * t, green: g1 + (g2 - g1) * t, blue: b1 + (b2 - b1) * t, alpha: a1 + (a2 - a1) * t)
    }
}

// MARK: - Surfaces

extension View {
    /// A dark, slightly see-through panel over the body.
    func panel(_ radius: CGFloat = 28) -> some View {
        let shape = RoundedRectangle(cornerRadius: radius, style: .continuous)
        return background(Theme.panel, in: shape)
            .background(.ultraThinMaterial, in: shape)
            .overlay(shape.strokeBorder(Theme.line, lineWidth: 1))
    }

    func panelCapsule() -> some View {
        background(Theme.panel, in: Capsule())
            .background(.ultraThinMaterial, in: Capsule())
            .overlay(Capsule().strokeBorder(Theme.line, lineWidth: 1))
    }

    /// A raised block of a page.
    func card(_ radius: CGFloat = 24) -> some View {
        padding(16)
            .frame(maxWidth: .infinity, alignment: .leading)
            .background(Theme.raise, in: RoundedRectangle(cornerRadius: radius, style: .continuous))
    }

    /// The glowing outline of what is on or chosen.
    func lit<S: InsettableShape>(_ on: Bool, in shape: S) -> some View {
        overlay(shape.strokeBorder(Theme.main.opacity(on ? 0.5 : 0), lineWidth: 1))
            .shadow(color: Theme.main.opacity(on ? 0.2 : 0), radius: 9)
    }

    /// A page's background and default type.
    func page() -> some View {
        font(Theme.text(16))
            .foregroundStyle(Theme.ink)
            .background(Theme.background.ignoresSafeArea())
    }

    /// A list or form on the page's background.
    func pageList() -> some View {
        scrollContentBackground(.hidden).page()
    }
}

// MARK: - Small components

/// A heading inside a page.
struct Heading: View {
    let title: String
    var note: String?
    var body: some View {
        HStack(alignment: .firstTextBaseline, spacing: 8) {
            Text(title).font(Theme.display(14)).foregroundStyle(Theme.ink)
            if let note { Text(note).font(Theme.text(13)).foregroundStyle(Theme.soft) }
        }
        .accessibilityElement(children: .combine)
        .accessibilityAddTraits(.isHeader)
    }
}

struct SmallLabel: View {
    let text: String
    var body: some View { Text(text).font(Theme.text(13, .medium)).foregroundStyle(Theme.soft) }
}

struct RoleDot: View {
    let role: MuscleRole
    var body: some View { Circle().fill(Theme.color(role)).frame(width: 9, height: 9) }
}

struct RoleBadge: View {
    let role: MuscleRole
    var body: some View {
        HStack(spacing: 6) {
            RoleDot(role: role)
            Text(role.label).font(Theme.text(13, .medium)).foregroundStyle(Theme.soft)
        }
    }
}

struct Chip: View {
    let title: String
    var selected = false
    var body: some View {
        Text(title)
            .font(Theme.text(14, .medium))
            .padding(.horizontal, 14).padding(.vertical, 9)
            .background(Theme.raise, in: Capsule())
            .foregroundStyle(selected ? Theme.ink : Theme.soft)
            .lit(selected, in: Capsule())
            .accessibilityAddTraits(selected ? .isSelected : [])
    }
}

/// How hard a muscle works: a solid bar when a study measured it, an outline when it is estimated.
struct EffortBar: View {
    let strength: Double
    let measured: Bool
    var color: Color = Theme.main
    var body: some View {
        GeometryReader { geo in
            ZStack(alignment: .leading) {
                Capsule().fill(Theme.track)
                Group {
                    if measured { Capsule().fill(color) } else { Capsule().strokeBorder(color, lineWidth: 1.5) }
                }
                .frame(width: max(9, geo.size.width * min(max(strength, 0), 1)))
            }
        }
        .frame(height: 9)
        .accessibilityHidden(true)
    }
}

struct EvidenceKey: View {
    var body: some View {
        HStack(spacing: 16) {
            HStack(spacing: 7) { Capsule().fill(Theme.main).frame(width: 16, height: 9); Text("Measured in studies") }
            HStack(spacing: 7) { Capsule().strokeBorder(Theme.main, lineWidth: 1.5).frame(width: 16, height: 9); Text("Estimated") }
        }
        .font(Theme.text(13)).foregroundStyle(Theme.soft)
    }
}

/// A row of choices in one capsule; the chosen one glows.
struct Segments<Value: Hashable>: View {
    let options: [(value: Value, title: String)]
    @Binding var selection: Value
    var body: some View {
        HStack(spacing: 2) {
            ForEach(options, id: \.value) { o in
                let on = o.value == selection
                Button {
                    guard !on else { return }
                    Haptics.tick()
                    withAnimation(.easeOut(duration: 0.2)) { selection = o.value }
                } label: {
                    Text(o.title).font(Theme.text(15, .medium)).lineLimit(1).minimumScaleFactor(0.8)
                        .foregroundStyle(on ? Theme.ink : Theme.soft)
                        .padding(.horizontal, 12)
                        .frame(maxWidth: .infinity, minHeight: 38)
                        .background(on ? Theme.raise : .clear, in: Capsule())
                        .lit(on, in: Capsule())
                        .contentShape(Capsule())
                }
                .buttonStyle(.plain)
                .accessibilityAddTraits(on ? .isSelected : [])
            }
        }
        .padding(4)
        .panelCapsule()
    }
}

/// A round button with a symbol.
struct RoundButton: View {
    let icon: String
    let label: String
    var on = false
    let action: () -> Void
    var body: some View {
        Button(action: action) { RoundIcon(icon: icon, on: on) }
            .buttonStyle(.plain)
            .accessibilityLabel(label)
    }
}

struct RoundIcon: View {
    let icon: String
    var on = false
    var body: some View {
        Image(systemName: icon)
            .font(.system(size: 16, weight: .medium))
            .foregroundStyle(Theme.ink)
            .frame(width: 44, height: 44)
            .panelCapsule()
            .lit(on, in: Capsule())
    }
}

/// A capsule button; `glows` for the page's main one.
struct PillButtonStyle: ButtonStyle {
    var glows = false
    func makeBody(configuration: Configuration) -> some View {
        configuration.label
            .font(Theme.text(15, .medium))
            .foregroundStyle(Theme.ink)
            .padding(.horizontal, 18)
            .frame(minHeight: 44)
            .background(glows ? Theme.raiseMore : Theme.raise, in: Capsule())
            .lit(glows, in: Capsule())
            .contentShape(Capsule())
            .opacity(configuration.isPressed ? 0.6 : 1)
    }
}
