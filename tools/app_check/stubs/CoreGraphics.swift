// Stand-in for Apple's CoreGraphics, only so tools/app_check/check.sh can type-check the app on Linux. It does nothing.
@_exported import Foundation
public final class CGColor { public init() {} }
public final class CGColorSpace { public init?(name: CFString) {}; public static let sRGB: CFString = "" as CFString }
public typealias CFString = NSString
public typealias CFArray = NSArray
public typealias CFData = NSData
public final class CGImage { public var width: Int { 0 }; public var height: Int { 0 }; public var bitsPerPixel: Int { 0 }; public var bytesPerRow: Int { 0 }; public var dataProvider: CGDataProvider? { nil }; public init?(width: Int, height: Int, bitsPerComponent: Int, bitsPerPixel: Int, bytesPerRow: Int, space: CGColorSpace, bitmapInfo: CGBitmapInfo, provider: CGDataProvider, decode: UnsafePointer<CGFloat>?, shouldInterpolate: Bool, intent: CGColorRenderingIntent) {} }
public enum CGColorRenderingIntent { case defaultIntent }
public final class CGDataProvider { public init?(data: CFData) {}; public var data: CFData? { nil } }
public typealias CFURL = NSURL
public typealias CFDictionary = NSDictionary
public func CFDataGetBytePtr(_ d: CFData) -> UnsafePointer<UInt8>! { nil }
public enum CGImageAlphaInfo: UInt32 { case noneSkipLast, premultipliedLast }
public struct CGBitmapInfo: OptionSet { public let rawValue: UInt32; public init(rawValue: UInt32) { self.rawValue = rawValue } }
public final class CGGradient { public init?(colorsSpace: CGColorSpace?, colors: CFArray, locations: UnsafePointer<CGFloat>?) {} }
public struct CGGradientDrawingOptions: OptionSet { public let rawValue: UInt32; public init(rawValue: UInt32) { self.rawValue = rawValue } }
public final class CGContext { public init?(data: UnsafeMutableRawPointer?, width: Int, height: Int, bitsPerComponent: Int, bytesPerRow: Int, space: CGColorSpace, bitmapInfo: UInt32) {}
  public func drawLinearGradient(_ g: CGGradient, start: CGPoint, end: CGPoint, options: CGGradientDrawingOptions) {}
  public func setFillColor(_ c: CGColor) {}; public func fillEllipse(in: CGRect) {}; public func makeImage() -> CGImage? { nil } }
public func CGColorSpaceCreateDeviceRGB() -> CGColorSpace { fatalError() }
public struct CGAffineTransform {}
