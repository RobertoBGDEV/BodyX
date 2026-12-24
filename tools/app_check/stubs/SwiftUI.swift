// Stand-in for Apple's SwiftUI, only so tools/app_check/check.sh can type-check the app on Linux. It does nothing.
@_exported import UIKit
@_exported import Combine
@MainActor @preconcurrency public protocol View { associatedtype Body: View; @ViewBuilder @MainActor @preconcurrency var body: Body { get } }
extension Never: View { public var body: Never { fatalError() } }
public protocol P0: View where Body == Never {}
extension P0 { public var body: Never { fatalError() } }
public struct EmptyView: P0 { public init() {} }
public struct TupleView<T>: P0 {}
public struct CondV<A, B>: P0 {}
extension Optional: View where Wrapped: View { public var body: Never { fatalError() } }
@resultBuilder public enum ViewBuilder {
  public static func buildExpression<C: View>(_ c: C) -> C { c }
  public static func buildBlock() -> EmptyView { EmptyView() }
  public static func buildBlock<C: View>(_ c: C) -> C { c }
  public static func buildBlock<each C: View>(_ c: repeat each C) -> TupleView<(repeat each C)> { TupleView() }
  public static func buildIf<C: View>(_ c: C?) -> C? { c }
  public static func buildEither<A: View, B: View>(first: A) -> CondV<A, B> { CondV() }
  public static func buildEither<A: View, B: View>(second: B) -> CondV<A, B> { CondV() }
  public static func buildLimitedAvailability<C: View>(_ c: C) -> some View { c } }
public protocol Scene { associatedtype Body }
public struct WindowGroup<C: View>: Scene { public typealias Body = Never; public init(@ViewBuilder content: () -> C) {} }
@resultBuilder public enum SceneBuilder { public static func buildBlock<C: Scene>(_ c: C) -> C { c } }
@MainActor @preconcurrency public protocol App { associatedtype Body: Scene; @SceneBuilder var body: Body { get }; init() }
extension App { public static func main() {} }
// state
@propertyWrapper public struct State<V> { public init(wrappedValue: V) { w = wrappedValue }; public init(initialValue: V) { w = initialValue }; let w: V; public var wrappedValue: V { get { w } nonmutating set {} }; public var projectedValue: Binding<V> { fatalError() } }
extension State where V: ExpressibleByNilLiteral { public init() { w = nil } }
@propertyWrapper @dynamicMemberLookup public struct Binding<V> { public init(get: @escaping () -> V, set: @escaping (V) -> Void) { g = get }; let g: () -> V; public var wrappedValue: V { get { g() } nonmutating set {} }; public var projectedValue: Binding<V> { self }; public subscript<S>(dynamicMember k: WritableKeyPath<V, S>) -> Binding<S> { fatalError() }; public static func constant(_ v: V) -> Binding<V> { fatalError() } }
@MainActor @dynamicMemberLookup public struct OWrapper<O: ObservableObject> { public subscript<S>(dynamicMember k: ReferenceWritableKeyPath<O, S>) -> Binding<S> { fatalError() } }
@MainActor @propertyWrapper public struct ObservedObject<O: ObservableObject> { public init(wrappedValue: O) { wrappedValue_ = wrappedValue }; let wrappedValue_: O; public var wrappedValue: O { get { wrappedValue_ } set {} }; public var projectedValue: OWrapper<O> { fatalError() } }
@MainActor @propertyWrapper public struct StateObject<O: ObservableObject> { public init(wrappedValue: @autoclosure @escaping () -> O) { f = wrappedValue }; let f: () -> O; public var wrappedValue: O { f() }; public var projectedValue: OWrapper<O> { fatalError() } }
@MainActor @propertyWrapper public struct EnvironmentObject<O: ObservableObject> { public init() {}; public var wrappedValue: O { fatalError() }; public var projectedValue: OWrapper<O> { fatalError() } }
@propertyWrapper public struct AppStorage<V> { let d: V; public init(wrappedValue: V, _ k: String) { d = wrappedValue }; public var wrappedValue: V { get { d } nonmutating set {} }; public var projectedValue: Binding<V> { fatalError() } }
public protocol EnvironmentKey { associatedtype Value; static var defaultValue: Value { get } }
@MainActor public struct DismissAction { public func callAsFunction() {} }
public struct EnvironmentValues { public subscript<K: EnvironmentKey>(k: K.Type) -> K.Value { get { K.defaultValue } set {} }; public var dismiss: DismissAction { fatalError() }; public var accessibilityReduceMotion: Bool { false }; public var colorScheme: ColorScheme { get { .dark } set {} } }
public enum ColorScheme { case light, dark }
@propertyWrapper public struct Environment<V> { public init(_ k: KeyPath<EnvironmentValues, V>) {}; public var wrappedValue: V { fatalError() } }
// styles
public protocol ShapeStyle {}
public struct Color: ShapeStyle, P0, Hashable, Sendable { public enum RGBColorSpace { case sRGB }; public init(_ s: RGBColorSpace = .sRGB, red: Double, green: Double, blue: Double, opacity: Double = 1) {}; public init(uiColor: UIColor) {}; public init(white: Double, opacity: Double = 1) {}
  public func opacity(_ d: Double) -> Color { self }; public static let clear = Color(white: 0), black = Color(white: 0), white = Color(white: 1), red = Color(white: 1) }
extension ShapeStyle where Self == Color { public static var clear: Color { .clear }; public static var white: Color { .white }; public static var black: Color { .black }; public static var red: Color { .red } }
public struct Material_: ShapeStyle { }
extension ShapeStyle where Self == Material_ { public static var ultraThinMaterial: Material_ { Material_() } }
public struct Hier: ShapeStyle {}
extension ShapeStyle where Self == Hier { public static var secondary: Hier { Hier() }; public static var primary: Hier { Hier() } }
public struct UnitPoint: Sendable { public static let top = UnitPoint(), bottom = UnitPoint(), leading = UnitPoint(), trailing = UnitPoint(), center = UnitPoint() }
public struct LinearGradient: ShapeStyle, P0 { public init(colors: [Color], startPoint: UnitPoint, endPoint: UnitPoint) {} }
public struct RadialGradient: ShapeStyle, P0 { public init(colors: [Color], center: UnitPoint, startRadius: CGFloat, endRadius: CGFloat) {} }
public struct Font: Sendable { public enum Weight: Sendable { case regular, medium, semibold, bold }; public enum Design { case serif, rounded, monospaced, `default` }; public enum TextStyle { case title, title2, body, largeTitle, footnote }
  public static func custom(_ n: String, size: CGFloat, relativeTo: TextStyle) -> Font { Font() }; public static func custom(_ n: String, size: CGFloat) -> Font { Font() }; public static func system(size: CGFloat, weight: Weight? = nil, design: Design? = nil) -> Font { Font() }; public static let largeTitle = Font(), footnote = Font(), body = Font(); public func monospacedDigit() -> Font { self }; public func italic() -> Font { self } }
// shapes
public protocol Shape: View {}
extension Shape { public var body: Never { fatalError() }; public func fill<S: ShapeStyle>(_ s: S) -> some View { EmptyView() }; public func stroke<S: ShapeStyle>(_ s: S, lineWidth: CGFloat = 1) -> some View { EmptyView() }; public func stroke<S: ShapeStyle>(_ s: S, style: StrokeStyle) -> some View { EmptyView() }; public func trim(from: CGFloat = 0, to: CGFloat = 1) -> some Shape { self } }
public protocol InsettableShape: Shape {}
extension InsettableShape { public func strokeBorder<S: ShapeStyle>(_ s: S, lineWidth: CGFloat = 1) -> some View { EmptyView() } }
public struct Circle: InsettableShape { public init() {} }
public struct Capsule: InsettableShape { public init() {} }
public enum RoundedCornerStyle { case continuous, circular }
public struct RoundedRectangle: InsettableShape { public init(cornerRadius: CGFloat, style: RoundedCornerStyle = .continuous) {} }
public struct Rectangle: InsettableShape { public init() {} }
public struct Path: Shape { public init() {}; public init(ellipseIn: CGRect) {}; public mutating func move(to: CGPoint) {}; public mutating func addLine(to: CGPoint) {} }
public enum CGLineCap { case butt, round }; public enum CGLineJoin { case miter, round }
public struct StrokeStyle { public init(lineWidth: CGFloat = 1, lineCap: CGLineCap = .butt, lineJoin: CGLineJoin = .miter, miterLimit: CGFloat = 10, dash: [CGFloat] = [], dashPhase: CGFloat = 0) {} }
public struct GraphicsContext { public struct Shading { public static func color(_ c: Color) -> Shading { Shading() } }; public func fill(_ p: Path, with: Shading) {}; public func stroke(_ p: Path, with: Shading, style: StrokeStyle) {}; public func stroke(_ p: Path, with: Shading, lineWidth: CGFloat = 1) {} }
public struct Canvas: P0 { public init(opaque: Bool = false, renderer: @escaping (inout GraphicsContext, CGSize) -> Void) {} }
// layout
public struct Alignment: Equatable, Sendable { let i: Int; public static let center = Alignment(i: 0), leading = Alignment(i: 1), trailing = Alignment(i: 2), top = Alignment(i: 3), bottom = Alignment(i: 4), topLeading = Alignment(i: 5), topTrailing = Alignment(i: 6), bottomLeading = Alignment(i: 7), bottomTrailing = Alignment(i: 8) }
public enum HorizontalAlignment { case leading, center, trailing }
public struct VerticalAlignment { public static let top = VerticalAlignment(), center = VerticalAlignment(), bottom = VerticalAlignment(), firstTextBaseline = VerticalAlignment() }
public enum TextAlignment { case leading, center, trailing }
public struct VStack<C: View>: P0 { public init(alignment: HorizontalAlignment = .center, spacing: CGFloat? = nil, @ViewBuilder content: () -> C) {} }
public struct HStack<C: View>: P0 { public init(alignment: VerticalAlignment = .center, spacing: CGFloat? = nil, @ViewBuilder content: () -> C) {} }
public struct ZStack<C: View>: P0 { public init(alignment: Alignment = .center, @ViewBuilder content: () -> C) {} }
public struct Group<C: View>: P0 { public init(@ViewBuilder content: () -> C) {} }
public struct Grid<C: View>: P0 { public init(alignment: Alignment = .center, horizontalSpacing: CGFloat? = nil, verticalSpacing: CGFloat? = nil, @ViewBuilder content: () -> C) {} }
public struct GridRow<C: View>: P0 { public init(alignment: VerticalAlignment? = nil, @ViewBuilder content: () -> C) {} }
public struct GridItem { public enum Size { case flexible(minimum: CGFloat = 10, maximum: CGFloat = .infinity) }; public init(_ s: Size = .flexible(), spacing: CGFloat? = nil, alignment: Alignment? = nil) {} }
public struct LazyVGrid<C: View>: P0 { public init(columns: [GridItem], alignment: HorizontalAlignment = .center, spacing: CGFloat? = nil, @ViewBuilder content: () -> C) {} }
public protocol Layout {}
extension Layout { public func callAsFunction<V: View>(@ViewBuilder _ c: () -> V) -> some View { c() } }
public struct AnyLayout: Layout { public init<L: Layout>(_ l: L) {} }
public struct HStackLayout: Layout { public init(alignment: VerticalAlignment = .center, spacing: CGFloat? = nil) {} }
public struct VStackLayout: Layout { public init(alignment: HorizontalAlignment = .center, spacing: CGFloat? = nil) {} }
public struct Spacer: P0 { public init(minLength: CGFloat? = nil) {} }
public struct Divider: P0 { public init() {} }
public struct GeometryProxy { public var size: CGSize { .zero } }
public struct GeometryReader<C: View>: P0 { public init(@ViewBuilder content: @escaping (GeometryProxy) -> C) {} }
public struct Axis { public struct Set: OptionSet { public let rawValue: Int; public init(rawValue: Int) { self.rawValue = rawValue }; public static let horizontal = Set(rawValue: 1), vertical = Set(rawValue: 2) } }
public struct ScrollView<C: View>: P0 { public init(_ a: Axis.Set = .vertical, showsIndicators: Bool = true, @ViewBuilder content: () -> C) {} }
public struct ScrollViewProxy { public func scrollTo<ID: Hashable>(_ id: ID, anchor: UnitPoint? = nil) {} }
public struct ScrollViewReader<C: View>: P0 { public init(@ViewBuilder content: @escaping (ScrollViewProxy) -> C) {} }
public struct ForEach<D: RandomAccessCollection, ID: Hashable, C: View>: P0 { public init(_ d: D, id: KeyPath<D.Element, ID>, @ViewBuilder content: @escaping (D.Element) -> C) {} }
extension ForEach where D.Element: Identifiable, ID == D.Element.ID { public init(_ d: D, @ViewBuilder content: @escaping (D.Element) -> C) {}
  public init<E>(_ d: Binding<D>, @ViewBuilder content: @escaping (Binding<E>) -> C) where D: MutableCollection, D.Element == E {} }
extension ForEach where D == Range<Int>, ID == Int { public init(_ d: Range<Int>, @ViewBuilder content: @escaping (Int) -> C) {} }
extension ForEach { public func onDelete(perform: ((IndexSet) -> Void)?) -> some View { self } }
// controls
public struct Text: P0, Equatable { public init<S: StringProtocol>(_ s: S) {}; public init(timerInterval: ClosedRange<Date>, pauseTime: Date? = nil, countsDown: Bool = true, showsHours: Bool = true) {}; public init(_ d: Date, style: DS) {}; public enum DS { case date, time, relative }; public static func + (a: Text, b: Text) -> Text { a }
  public func font(_ f: Font?) -> Text { self }; public func bold() -> Text { self }; public func italic() -> Text { self }; public func foregroundColor(_ c: Color?) -> Text { self }; public func foregroundStyle<S: ShapeStyle>(_ s: S) -> Text { self }; public func tracking(_ t: CGFloat) -> Text { self } }
public struct Image: P0 { public init(systemName: String) {}; public init(uiImage: UIImage) {}; public init(decorative: CGImage, scale: CGFloat) {}; public func resizable() -> Image { self }; public enum Interp { case high, medium, low }; public func interpolation(_ i: Interp) -> Image { self } }
public struct Label<T: View, I: View>: P0 { public init(@ViewBuilder title: () -> T, @ViewBuilder icon: () -> I) {} }
extension Label where T == Text, I == Image { public init<S: StringProtocol>(_ t: S, systemImage: String) {} }
public struct ButtonRole { public static let destructive = ButtonRole(), cancel = ButtonRole() }
public struct Button<L: View>: P0 { public init(action: @escaping @MainActor () -> Void, @ViewBuilder label: () -> L) {}; public init(role: ButtonRole?, action: @escaping @MainActor () -> Void, @ViewBuilder label: () -> L) {} }
extension Button where L == Text { public init<S: StringProtocol>(_ t: S, action: @escaping @MainActor () -> Void) {}; public init<S: StringProtocol>(_ t: S, role: ButtonRole?, action: @escaping @MainActor () -> Void) {} }
@MainActor @preconcurrency public protocol ButtonStyle { associatedtype Body: View; @ViewBuilder func makeBody(configuration: Configuration) -> Body; typealias Configuration = ButtonStyleConfiguration }
public struct ButtonStyleConfiguration { public struct Label: P0 {}; public var label: Label { Label() }; public var isPressed: Bool { false } }
public struct PlainButtonStyle: ButtonStyle { public init() {}; public func makeBody(configuration: Configuration) -> some View { configuration.label } }
extension ButtonStyle where Self == PlainButtonStyle { public static var plain: PlainButtonStyle { PlainButtonStyle() } }
public struct Menu<L: View, C: View>: P0 { public init(@ViewBuilder content: () -> C, @ViewBuilder label: () -> L) {} }
public struct Picker<L: View, V: Hashable, C: View>: P0 {}
extension Picker where L == Text { public init<S: StringProtocol>(_ t: S, selection: Binding<V>, @ViewBuilder content: () -> C) {} }
public struct PS { public static let segmented = PS(), inline = PS(), menu = PS() }
public struct Toggle<L: View>: P0 {}
extension Toggle where L == Text { public init<S: StringProtocol>(_ t: S, isOn: Binding<Bool>) {} }
public struct Stepper<L: View>: P0 {}
extension Stepper where L == Text { public init<S: StringProtocol, V: Strideable>(_ t: S, value: Binding<V>, in: ClosedRange<V>, step: V.Stride = 1) {} }
public struct TextField<L: View>: P0 {}
extension TextField where L == Text { public init<S: StringProtocol>(_ t: S, text: Binding<String>) {}; public init<S: StringProtocol, F: ParseableFormatStyle>(_ t: S, value: Binding<F.FormatInput>, format: F, prompt: Text? = nil) where F.FormatOutput == String {} }
public struct ProgressView<L: View>: P0 {}
extension ProgressView where L == EmptyView { public init() {}; public init<V: BinaryFloatingPoint>(value: V?, total: V = 1) {} }
public struct Link<L: View>: P0 {}
extension Link where L == Text { public init<S: StringProtocol>(_ t: S, destination: URL) {} }
public struct DisclosureGroup<L: View, C: View>: P0 { public init(@ViewBuilder content: @escaping () -> C, @ViewBuilder label: () -> L) {} }
public struct List<S, C: View>: P0 {}
extension List where S == Never { public init(@ViewBuilder content: () -> C) {} }
extension List where S == Never { public init<D: RandomAccessCollection, R: View>(_ d: D, @ViewBuilder rowContent: @escaping (D.Element) -> R) where C == ForEach<D, D.Element.ID, R>, D.Element: Identifiable {} }
public struct Section<H: View, C: View, F: View>: P0 {}
extension Section where F == EmptyView { public init(@ViewBuilder content: () -> C, @ViewBuilder header: () -> H) {} }
extension Section where H == EmptyView, F == EmptyView { public init(@ViewBuilder content: () -> C) {} }
extension Section where H == Text, F == EmptyView { public init<S: StringProtocol>(_ t: S, @ViewBuilder content: () -> C) {} }
public struct TabView<S: Hashable, C: View>: P0 { public init(selection: Binding<S>?, @ViewBuilder content: () -> C) {} }
public struct NavigationPath { public init() {} }
public struct NavigationStack<D, C: View>: P0 { public init(@ViewBuilder root: () -> C) where D == NavigationPath {}; public init(path: Binding<D>, @ViewBuilder root: () -> C) where D: MutableCollection, D: RandomAccessCollection, D: RangeReplaceableCollection, D.Element: Hashable {} }
public struct NavigationLink<L: View, D: View>: P0 {}
extension NavigationLink where D == Never { public init<P: Hashable>(value: P?, @ViewBuilder label: () -> L) {} }
public struct ToolbarItemPlacement { public static let cancellationAction = Self(), confirmationAction = Self(), topBarTrailing = Self(), topBarLeading = Self(), primaryAction = Self() }
public protocol ToolbarContent {}
public struct ToolbarItem<C: View>: ToolbarContent { public init(placement: ToolbarItemPlacement = .primaryAction, @ViewBuilder content: () -> C) {} }
@resultBuilder public enum ToolbarContentBuilder { public static func buildBlock<C: ToolbarContent>(_ c: C) -> C { c } }
public protocol TimelineSchedule {}
public struct AnimationTimelineSchedule: TimelineSchedule { }
extension TimelineSchedule where Self == AnimationTimelineSchedule { public static func animation(minimumInterval: Double? = nil, paused: Bool = false) -> AnimationTimelineSchedule { .init() }; public static var animation: AnimationTimelineSchedule { .init() } }
public struct TimelineViewDefaultContext { public var date: Date { Date() } }
public struct TimelineView<S: TimelineSchedule, C: View>: P0 { public init(_ s: S, @ViewBuilder content: @escaping (TimelineViewDefaultContext) -> C) {} }
@MainActor @preconcurrency public protocol UIViewRepresentable: View where Body == Never { associatedtype UIViewType: UIView; associatedtype Coordinator = Void; func makeUIView(context: Context) -> UIViewType; func updateUIView(_ v: UIViewType, context: Context); func makeCoordinator() -> Coordinator; typealias Context = UIViewRepresentableContext<Self> }
extension UIViewRepresentable { public var body: Never { fatalError() } }
extension UIViewRepresentable where Coordinator == Void { public func makeCoordinator() {} }
@MainActor public struct UIViewRepresentableContext<R: UIViewRepresentable> { public var coordinator: R.Coordinator { fatalError() } }
// gestures and animation
public protocol Gesture { associatedtype Value }
extension Gesture { public func onChanged(_ f: @escaping (Value) -> Void) -> some Gesture { self }; public func onEnded(_ f: @escaping (Value) -> Void) -> some Gesture { self } }
public struct DragGesture: Gesture { public struct Value { public var location: CGPoint, startLocation: CGPoint, translation: CGSize, predictedEndTranslation: CGSize }; public init(minimumDistance: CGFloat = 10) {} }
public struct MagnifyGesture: Gesture { public struct Value { public var magnification: CGFloat }; public init() {} }
public struct SpatialTapGesture: Gesture { public struct Value { public var location: CGPoint }; public init(count: Int = 1) {} }
public struct Animation { public static func easeOut(duration: Double) -> Animation { Animation() }; public static func easeInOut(duration: Double) -> Animation { Animation() }; public static func spring(response: Double = 0.5, dampingFraction: Double = 0.8) -> Animation { Animation() }; public static let `default` = Animation(); public static func linear(duration: Double) -> Animation { Animation() }; public static func spring(duration: Double, bounce: Double = 0) -> Animation { Animation() } }
public enum BlendMode { case overlay, color, normal, multiply, screen }
public func withAnimation<R>(_ a: Animation? = .default, _ b: () throws -> R) rethrows -> R { try b() }
public struct AnyTransition { public static let opacity = AnyTransition(); public func animation(_ a: Animation?) -> AnyTransition { self } }
public struct PresentationDetent: Hashable { public static let medium = PresentationDetent(), large = PresentationDetent(); public static func height(_ h: CGFloat) -> PresentationDetent { .medium } }
public struct PresentationBackgroundInteraction { public static func enabled(upThrough: PresentationDetent) -> Self { Self() } }
public enum Visibility { case automatic, visible, hidden }
public enum AccessibilityAdjustmentDirection { case increment, decrement }
public struct AccessibilityTraits: OptionSet { public let rawValue: Int; public init(rawValue: Int) { self.rawValue = rawValue }; public static let isSelected = Self(rawValue: 1), isHeader = Self(rawValue: 2) }
public struct AccessibilityChildBehavior { public static let combine = Self(), ignore = Self(), contain = Self() }
public struct EdgeInsets { public init() {}; public init(top: CGFloat, leading: CGFloat, bottom: CGFloat, trailing: CGFloat) {} }
public struct Edge { public struct Set: OptionSet, Sendable { public let rawValue: Int; public init(rawValue: Int) { self.rawValue = rawValue }; public static let top = Set(rawValue: 1), bottom = Set(rawValue: 2), leading = Set(rawValue: 4), trailing = Set(rawValue: 8), horizontal: Set = [.leading, .trailing], vertical: Set = [.top, .bottom], all: Set = [.horizontal, .vertical] } }
public enum VerticalEdge { case top, bottom }
public enum SubmitLabel { case send, done }
public enum ContentMode { case fit, fill }
public struct LS { public static let plain = LS(), insetGrouped = LS() }
public enum TFS { case plain, roundedBorder }
public enum TBDM { case inline, large, automatic }
public struct SFP { public enum M { case always, automatic }; public static func navigationBarDrawer(displayMode: M) -> SFP { SFP() }; public static let automatic = SFP() }
public enum KB { case decimalPad, numberPad }
public enum TextCase { case uppercase }
public struct Angle { public static func degrees(_ d: Double) -> Angle { Angle() } }
extension View {
  public typealias V = View
  public func font(_ f: Font?) -> some View { self }
  public func foregroundStyle<S: ShapeStyle>(_ s: S) -> some View { self }
  public func background<S: ShapeStyle, T: InsettableShape>(_ s: S, in: T) -> some View { self }
  public func background<S: ShapeStyle>(_ s: S, ignoresSafeAreaEdges: Edge.Set = .all) -> some View { self }
  @_disfavoredOverload public func background<B: View>(_ b: B, alignment: Alignment = .center) -> some View { self }
  public func background<B: View>(alignment: Alignment = .center, @ViewBuilder content: () -> B) -> some View { self }
  @_disfavoredOverload public func overlay<B: View>(_ b: B, alignment: Alignment = .center) -> some View { self }
  public func overlay<B: View>(alignment: Alignment = .center, @ViewBuilder content: () -> B) -> some View { self }
  public func overlay<S: ShapeStyle>(_ s: S, ignoresSafeAreaEdges: Edge.Set = .all) -> some View { self }
  public func shadow(color: Color = .black, radius: CGFloat, x: CGFloat = 0, y: CGFloat = 0) -> some View { self }
  public func padding(_ e: Edge.Set = .all, _ l: CGFloat? = nil) -> some View { self }
  public func padding(_ l: CGFloat) -> some View { self }
  public func frame(width: CGFloat? = nil, height: CGFloat? = nil, alignment: Alignment = .center) -> some View { self }
  public func frame(minWidth: CGFloat? = nil, idealWidth: CGFloat? = nil, maxWidth: CGFloat? = nil, minHeight: CGFloat? = nil, idealHeight: CGFloat? = nil, maxHeight: CGFloat? = nil, alignment: Alignment = .center) -> some View { self }
  public func offset(x: CGFloat = 0, y: CGFloat = 0) -> some View { self }
  public func position(x: CGFloat = 0, y: CGFloat = 0) -> some View { self }
  public func opacity(_ d: Double) -> some View { self }
  public func clipShape<S: Shape>(_ s: S) -> some View { self }
  public func contentShape<S: Shape>(_ s: S) -> some View { self }
  public func ignoresSafeArea(edges: Edge.Set = .all) -> some View { self }
  public func safeAreaInset<B: View>(edge: VerticalEdge, @ViewBuilder content: () -> B) -> some View { self }
  public func allowsHitTesting(_ b: Bool) -> some View { self }
  public func disabled(_ b: Bool) -> some View { self }
  public func tint(_ c: Color?) -> some View { self }
  public func aspectRatio(_ r: CGFloat? = nil, contentMode: ContentMode) -> some View { self }
  public func fixedSize(horizontal: Bool, vertical: Bool) -> some View { self }
  public func lineLimit(_ n: Int?) -> some View { self }
  public func lineSpacing(_ n: CGFloat) -> some View { self }
  public func minimumScaleFactor(_ n: CGFloat) -> some View { self }
  public func multilineTextAlignment(_ a: TextAlignment) -> some View { self }
  public func textCase(_ c: TextCase?) -> some View { self }
  public func buttonStyle<S: ButtonStyle>(_ s: S) -> some View { self }
  public func pickerStyle(_ s: PS) -> some View { self }
  public func labelsHidden() -> some View { self }
  public func listStyle(_ s: LS) -> some View { self }
  public func listRowInsets(_ e: EdgeInsets?) -> some View { self }
  public func listRowBackground<B: View>(_ b: B?) -> some View { self }
  public func listRowSeparator(_ v: Visibility) -> some View { self }
  public func listRowSeparatorTint(_ c: Color?) -> some View { self }
  public func scrollContentBackground(_ v: Visibility) -> some View { self }
  public func searchable<S: StringProtocol>(text: Binding<String>, placement: SFP = .automatic, prompt: S) -> some View { self }
  public func searchable(text: Binding<String>, placement: SFP = .automatic, prompt: Text? = nil) -> some View { self }
  public func navigationTitle<S: StringProtocol>(_ s: S) -> some View { self }
  public func navigationBarTitleDisplayMode(_ m: TBDM) -> some View { self }
  public func navigationDestination<D: Hashable, C: View>(for: D.Type, @ViewBuilder destination: @escaping (D) -> C) -> some View { self }
  public func navigationDestination<D: Hashable, C: View>(item: Binding<D?>, @ViewBuilder destination: @escaping (D) -> C) -> some View { self }
  public func toolbar<C: ToolbarContent>(@ToolbarContentBuilder content: () -> C) -> some View { self }
  public func tabItem<C: View>(@ViewBuilder _ c: () -> C) -> some View { self }
  public func tag<H: Hashable>(_ h: H) -> some View { self }
  public func id<H: Hashable>(_ h: H) -> some View { self }
  public func sheet<C: View>(isPresented: Binding<Bool>, onDismiss: (() -> Void)? = nil, @ViewBuilder content: @escaping () -> C) -> some View { self }
  public func fullScreenCover<C: View>(isPresented: Binding<Bool>, onDismiss: (() -> Void)? = nil, @ViewBuilder content: @escaping () -> C) -> some View { self }
  public func presentationDetents(_ d: Set<PresentationDetent>, selection: Binding<PresentationDetent>) -> some View { self }
  public func presentationDetents(_ d: Set<PresentationDetent>) -> some View { self }
  public func presentationBackgroundInteraction(_ i: PresentationBackgroundInteraction) -> some View { self }
  public func presentationCornerRadius(_ r: CGFloat?) -> some View { self }
  public func presentationDragIndicator(_ v: Visibility) -> some View { self }
  public func presentationBackground<S: ShapeStyle>(_ s: S) -> some View { self }
  public func environmentObject<O: ObservableObject>(_ o: O) -> some View { self }
  public func environment<T>(_ k: WritableKeyPath<EnvironmentValues, T>, _ v: T) -> some View { self }
  public func preferredColorScheme(_ c: ColorScheme?) -> some View { self }
  public func onAppear(perform: (() -> Void)? = nil) -> some View { self }
  public func onDisappear(perform: (() -> Void)? = nil) -> some View { self }
  public func onChange<E: Equatable>(of: E, initial: Bool = false, _ a: @escaping (E, E) -> Void) -> some View { self }
  public func task(priority: TaskPriority = .userInitiated, @_inheritActorContext _ a: @escaping @Sendable () async -> Void) -> some View { self }
  public func onTapGesture(count: Int = 1, perform: @escaping () -> Void) -> some View { self }
  public func onSubmit(_ f: @escaping () -> Void) -> some View { self }
  public func submitLabel(_ l: SubmitLabel) -> some View { self }
  public func textFieldStyle(_ s: TFS) -> some View { self }
  public func keyboardType(_ k: KB) -> some View { self }
  public func gesture<G: Gesture>(_ g: G) -> some View { self }
  public func simultaneousGesture<G: Gesture>(_ g: G) -> some View { self }
  public func animation<E: Equatable>(_ a: Animation?, value: E) -> some View { self }
  public func transition(_ t: AnyTransition) -> some View { self }
  public func blendMode(_ b: BlendMode) -> some View { self }
  public func position(_ p: CGPoint) -> some View { self }
  public func compositingGroup() -> some View { self }
  public func blur(radius: CGFloat) -> some View { self }
  public func task<T: Equatable>(id: T, priority: TaskPriority = .userInitiated, @_inheritActorContext _ a: @escaping @Sendable () async -> Void) -> some View { self }
  public func gridCellColumns(_ n: Int) -> some View { self }
  public func scaleEffect(_ s: CGFloat) -> some View { self }
  public func rotationEffect(_ a: Angle) -> some View { self }
  public func accessibilityLabel<S: StringProtocol>(_ s: S) -> some View { self }
  public func accessibilityValue<S: StringProtocol>(_ s: S) -> some View { self }
  public func accessibilityHidden(_ b: Bool) -> some View { self }
  public func accessibilityAddTraits(_ t: AccessibilityTraits) -> some View { self }
  public func accessibilityElement(children: AccessibilityChildBehavior = .ignore) -> some View { self }
  public func accessibilityAdjustableAction(_ f: @escaping (AccessibilityAdjustmentDirection) -> Void) -> some View { self }
}

@dynamicMemberLookup @propertyWrapper public struct Bindable<V> { public init(wrappedValue: V) { self.wrappedValue = wrappedValue }; public var wrappedValue: V; public var projectedValue: Bindable<V> { self }; public subscript<S>(dynamicMember k: ReferenceWritableKeyPath<V, S>) -> Binding<S> { fatalError() } }
public struct BorderedButtonStyle: ButtonStyle { public init() {}; public func makeBody(configuration: Configuration) -> some View { configuration.label } }
extension ButtonStyle where Self == BorderedButtonStyle { public static var bordered: BorderedButtonStyle { .init() } }
