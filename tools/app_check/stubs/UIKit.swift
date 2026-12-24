// Stand-in for Apple's UIKit, only so tools/app_check/check.sh can type-check the app on Linux. It does nothing.
@_exported import CoreGraphics
@_exported import ImageIO
@MainActor open class UIResponder {}
public struct UIEdgeInsets { public init() {}; public var top: CGFloat = 0, left: CGFloat = 0, bottom: CGFloat = 0, right: CGFloat = 0 }
@MainActor open class UIView: UIResponder { public init(frame: CGRect) {}; public override init() {}; public var backgroundColor: UIColor?; public var window: UIWindow?; public var bounds: CGRect { .zero }; public var safeAreaInsets: UIEdgeInsets { UIEdgeInsets() }; public var frame: CGRect = .zero; public weak var superview: UIView?
  public func addSubview(_ v: UIView) {}; public func removeFromSuperview() {}; public func addGestureRecognizer(_ g: UIGestureRecognizer) {}; open func didMoveToWindow() {}
  public struct AutoresizingMask: OptionSet { public let rawValue: Int; public init(rawValue: Int) { self.rawValue = rawValue }; public static let flexibleWidth = AutoresizingMask(rawValue: 1), flexibleHeight = AutoresizingMask(rawValue: 2) }
  public var autoresizingMask: AutoresizingMask = [] }
open class UIWindow: UIView {}
open class UIColor: @unchecked Sendable { public init(red: CGFloat, green: CGFloat, blue: CGFloat, alpha: CGFloat) {}; public init(white: CGFloat, alpha: CGFloat) {}
  @discardableResult public func getRed(_ r: UnsafeMutablePointer<CGFloat>?, green: UnsafeMutablePointer<CGFloat>?, blue: UnsafeMutablePointer<CGFloat>?, alpha: UnsafeMutablePointer<CGFloat>?) -> Bool { true }
  public var cgColor: CGColor { CGColor() }; public func withAlphaComponent(_ a: CGFloat) -> UIColor { self }; public static let white = UIColor(white: 1, alpha: 1), black = UIColor(white: 0, alpha: 1)
}
extension UIColor: Equatable { public static func == (a: UIColor, b: UIColor) -> Bool { a === b } }
open class UIFont { public init?(name: String, size: CGFloat) {}; public struct Weight { public static let medium = Weight() }; public static func systemFont(ofSize: CGFloat, weight: Weight) -> UIFont { fatalError() } }
@MainActor public enum UIAccessibility { nonisolated public static var isReduceMotionEnabled: Bool { false } }
public struct Selector { public init() {} }
@MainActor open class UIGestureRecognizer { public enum State { case began, changed, ended }; public init(target: Any?, action: Selector?) {}; public weak var delegate: UIGestureRecognizerDelegate?; public var state: State { .began }; public func location(in v: UIView?) -> CGPoint { .zero }; public func require(toFail: UIGestureRecognizer) {} }
@MainActor public protocol UIGestureRecognizerDelegate: AnyObject {}
open class UIPanGestureRecognizer: UIGestureRecognizer { public var minimumNumberOfTouches = 1, maximumNumberOfTouches = 1; public func translation(in: UIView?) -> CGPoint { .zero }; public func setTranslation(_ p: CGPoint, in: UIView?) {} }
open class UIPinchGestureRecognizer: UIGestureRecognizer { public var scale: CGFloat = 1 }
open class UITapGestureRecognizer: UIGestureRecognizer { public var numberOfTapsRequired = 1 }
@MainActor open class UIDevice { public static let current = UIDevice(); public enum Idiom { case phone, pad }; public var userInterfaceIdiom: Idiom { .phone } }
extension NSAttributedString.Key { public static let foregroundColor = NSAttributedString.Key("f"), font = NSAttributedString.Key("g") }
@MainActor open class UINavigationBarAppearance { public init() {}; public func configureWithTransparentBackground() {}; public var titleTextAttributes: [NSAttributedString.Key: Any] = [:]; public var largeTitleTextAttributes: [NSAttributedString.Key: Any] = [:] }
open class UINavigationBar: UIView { public static func appearance() -> UINavigationBar { fatalError() }; public var standardAppearance = UINavigationBarAppearance(); public var scrollEdgeAppearance: UINavigationBarAppearance?; public var compactAppearance: UINavigationBarAppearance? }
@MainActor open class UIImpactFeedbackGenerator { public enum Style { case light, medium, soft, rigid }; public init(style: Style) {}; public func impactOccurred(intensity: CGFloat = 1) {}; public func prepare() {} }
@MainActor open class UISelectionFeedbackGenerator { public init() {}; public func selectionChanged() {} }
@MainActor open class UINotificationFeedbackGenerator { public init() {}; public enum F { case success, warning }; public func notificationOccurred(_ f: F) {} }
open class UIImage { public init?(contentsOfFile: String) {}; public init(cgImage: CGImage) {}; public var cgImage: CGImage? { nil }; public var size: CGSize { .zero } }
