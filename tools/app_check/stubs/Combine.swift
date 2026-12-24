// Stand-in for Apple's Combine, only so tools/app_check/check.sh can type-check the app on Linux. It does nothing.
@_exported import Foundation
public protocol Cancellable { func cancel() }
public final class AnyCancellable: Cancellable { public func cancel() {} }
public protocol Publisher {}
public final class ObservableObjectPublisher: Publisher { public init() {}; public func send() {} }
public protocol ObservableObject: AnyObject { associatedtype ObjectWillChangePublisher = ObservableObjectPublisher }
@propertyWrapper public struct Published<Value> { public init(wrappedValue: Value) { v = wrappedValue }; public init(initialValue: Value) { v = initialValue }; var v: Value; public var wrappedValue: Value { get { v } set { v = newValue } }
  public struct Pub: Publisher {}
  public var projectedValue: Pub { get { Pub() } set {} } }
