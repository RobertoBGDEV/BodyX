// Stand-in for Apple's ImageIO, only so tools/app_check/check.sh can type-check the app on Linux. It does nothing.
@_exported import CoreGraphics
public final class CGImageSource {}
public func CGImageSourceCreateWithURL(_ u: CFURL, _ o: CFDictionary?) -> CGImageSource? { nil }
public func CGImageSourceCreateImageAtIndex(_ s: CGImageSource, _ i: Int, _ o: CFDictionary?) -> CGImage? { nil }
