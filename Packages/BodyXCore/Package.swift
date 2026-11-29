// swift-tools-version:5.9
import PackageDescription

let package = Package(
    name: "BodyXCore",
    platforms: [.iOS(.v17), .macOS(.v14), .watchOS(.v10)],
    products: [
        .library(name: "BodyXCore", targets: ["BodyXCore"])
    ],
    targets: [
        .target(name: "BodyXCore"),
        .testTarget(name: "BodyXCoreTests", dependencies: ["BodyXCore"])
    ]
)
