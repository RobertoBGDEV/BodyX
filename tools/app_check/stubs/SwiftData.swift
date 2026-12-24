// Stand-in for Apple's SwiftData, only so tools/app_check/check.sh can type-check the app on Linux. It does nothing.
import SwiftUI
public protocol PersistentModel: AnyObject, Identifiable, Hashable {}
extension PersistentModel { public static func == (a: Self, b: Self) -> Bool { a === b }; public func hash(into h: inout Hasher) { h.combine(ObjectIdentifier(self)) } }
public struct FetchDescriptor<T> { public init(predicate: Any? = nil, sortBy: [SortDescriptor<T>] = []) {} ; public var fetchLimit: Int? }
public final class ModelContext { public func insert<T: PersistentModel>(_ m: T) {}; public func delete<T: PersistentModel>(_ m: T) {}; public func save() throws {}; public func fetch<T>(_ d: FetchDescriptor<T>) throws -> [T] { [] } }
extension EnvironmentValues { public var modelContext: ModelContext { get { ModelContext() } set {} } }
@propertyWrapper public struct Query<E, R> { init(x: Int) {}; public var wrappedValue: R { fatalError() } }
extension Query where R == [E] { public init<K: Comparable>(sort: KeyPath<E, K>, order: SortOrder = .forward) { self.init(x: 0) }; public init<K>(filter: Any?, sort: KeyPath<E, K>, order: SortOrder = .forward) { self.init(x: 0) } }
extension View { public func modelContainer(for: [any PersistentModel.Type]) -> some View { self } }
extension Scene { public func modelContainer(for: [any PersistentModel.Type]) -> some Scene { self } }
