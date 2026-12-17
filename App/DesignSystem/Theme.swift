import SwiftUI
import UIKit
import BodyXCore

/// "Plaster & Ember": grey at rest, Ember when touched, the anatomy spectrum inside analysis.
enum Theme {
    // Neutrals
    static let plaster = Color(hex: 0xF4F5F7)
    static let marble = Color(hex: 0xDADDE2)
    static let stone = Color(hex: 0xA3A7AE)
    static let graphite = Color(hex: 0x3A3F47)
    static let ink = Color(hex: 0x111317)
    static let secondaryText = Color(hex: 0x4A4F57)

    // Accent
    static let ember = Color(hex: 0xFF5A1F)
    static let emberText = Color(hex: 0xB33A0E)

    // Sculpture materials (UIKit colours for RealityKit)
    static let uiBackground = UIColor(hex: 0xEEF0F3)
    static let uiMuscle = UIColor(hex: 0xA6A9B0)
    static let uiTendon = UIColor(hex: 0xDAD6CC)
    static let uiBone = UIColor(hex: 0xD8D3C6)
    static let uiEye = UIColor(hex: 0xEAE8E2)
    // sculpted athlete head, from the character reference sheet palette
    static let uiSkin = UIColor(hex: 0xC9A98F)
    /// the body skin while a muscle or an exercise is shown (the colour belongs to the anatomy)
    static let uiSkinGrey = UIColor(hex: 0xB3B5BA)
    static let uiAmber = UIColor(hex: 0xFFA25C)
    static let uiPale = UIColor(hex: 0xF1CFB4)
    static let uiHair = UIColor(hex: 0x1B1B1B)
    static let uiBrows = UIColor(hex: 0x241B16)
    static let uiLips = UIColor(hex: 0xB87373)
    static let uiSclera = UIColor(hex: 0xECE8E2)
    static let uiIris = UIColor(hex: 0x3B2A21)
    static let uiPupil = UIColor(hex: 0x0A0A0A)
    static let uiEmber = UIColor(hex: 0xFF5A1F)

    /// Analysis spectrum from the Military Press boards (front delt red, side delt orange, …).
    static let spectrum: [Color] = [
        Color(hex: 0xE5484D), Color(hex: 0xF5A524), Color(hex: 0x46C46B), Color(hex: 0x9B6CF2),
        Color(hex: 0xF2D33D), Color(hex: 0x2FD0E0), Color(hex: 0x3E7BFA), Color(hex: 0xEC6FB5)
    ]
    static let uiSpectrum: [UIColor] = [
        UIColor(hex: 0xE5484D), UIColor(hex: 0xF5A524), UIColor(hex: 0x46C46B), UIColor(hex: 0x9B6CF2),
        UIColor(hex: 0xF2D33D), UIColor(hex: 0x2FD0E0), UIColor(hex: 0x3E7BFA), UIColor(hex: 0xEC6FB5)
    ]

    /// Weekly-volume heat ramp (0 → 20+ sets).
    static let heatStops: [(Double, UIColor)] = [
        (0.0, UIColor(hex: 0xA6A9B0)), (0.25, UIColor(hex: 0xC9C2B6)), (0.5, UIColor(hex: 0xFFB37A)),
        (0.75, UIColor(hex: 0xFF7A3D)), (1.0, UIColor(hex: 0xE02E12))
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

    // Typography: New York for names, SF for UI, SF Mono for data.
    static func display(_ size: CGFloat, italic: Bool = false) -> Font {
        let f = Font.system(size: size, weight: .regular, design: .serif)
        return italic ? f.italic() : f
    }

    static func mono(_ size: CGFloat, weight: Font.Weight = .regular) -> Font {
        .system(size: size, weight: weight, design: .monospaced)
    }

    static let background = LinearGradient(colors: [Color(hex: 0xF7F7F8), Color(hex: 0xE6E8EC)], startPoint: .top, endPoint: .bottom)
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

// MARK: - Glass

extension View {
    /// Liquid Glass on iOS 26+, ultra-thin material before that.
    @ViewBuilder
    func glassSurface(cornerRadius: CGFloat = 24) -> some View {
        #if compiler(>=6.2)
        if #available(iOS 26.0, *) {
            self.glassEffect(.regular, in: RoundedRectangle(cornerRadius: cornerRadius, style: .continuous))
        } else {
            self.background(.ultraThinMaterial, in: RoundedRectangle(cornerRadius: cornerRadius, style: .continuous))
        }
        #else
        self.background(.ultraThinMaterial, in: RoundedRectangle(cornerRadius: cornerRadius, style: .continuous))
        #endif
    }

    @ViewBuilder
    func glassCapsule() -> some View {
        #if compiler(>=6.2)
        if #available(iOS 26.0, *) {
            self.glassEffect(.regular, in: Capsule())
        } else {
            self.background(.ultraThinMaterial, in: Capsule())
        }
        #else
        self.background(.ultraThinMaterial, in: Capsule())
        #endif
    }

    func card(_ radius: CGFloat = 20) -> some View {
        self.padding(14)
            .background(Color.white, in: RoundedRectangle(cornerRadius: radius, style: .continuous))
            .shadow(color: .black.opacity(0.05), radius: 12, y: 6)
    }
}

// MARK: - Small components

struct Eyebrow: View {
    let text: String
    var body: some View {
        Text(text.uppercased())
            .font(Theme.mono(10.5, weight: .medium))
            .tracking(1.6)
            .foregroundStyle(Theme.secondaryText)
    }
}

struct RoleBadge: View {
    let role: String
    var strong: Bool { role == MuscleRole.primary.label }
    var body: some View {
        Text(role)
            .font(.system(size: 11, weight: .semibold))
            .padding(.horizontal, 8).padding(.vertical, 3)
            .background(strong ? Theme.ink : Theme.ink.opacity(0.07), in: Capsule())
            .foregroundStyle(strong ? Color.white : Theme.graphite)
    }
}

struct Chip: View {
    let title: String
    var selected = false
    var color: Color = Theme.ink
    var body: some View {
        Text(title)
            .font(.system(size: 13, weight: selected ? .semibold : .medium))
            .padding(.horizontal, 12).padding(.vertical, 7)
            .background(selected ? color : Color.black.opacity(0.06), in: Capsule())
            .foregroundStyle(selected ? Color.white : Theme.graphite)
    }
}

struct EmphasisBars: View {
    let level: Int // 1…3
    var color: Color = Theme.ember
    var body: some View {
        HStack(spacing: 3) {
            ForEach(1...3, id: \.self) { i in
                RoundedRectangle(cornerRadius: 2).fill(i <= level ? color : Theme.ink.opacity(0.12)).frame(width: 6, height: 16)
            }
        }
        .accessibilityLabel("Emphasis \(level) of 3")
    }
}

extension MuscleRoleDisplay {
    static func level(_ weight: Double) -> Int { weight >= 1 ? 3 : weight >= 0.5 ? 2 : 1 }
}

enum MuscleRoleDisplay {}
