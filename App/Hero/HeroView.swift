import SwiftUI
import BodyXCore

/// Home sculpture as a pre-rendered studio turntable. Drag to spin, pinch to zoom (drag pans while
/// zoomed), tap a muscle: the target under the finger comes from the frame's ID map, so the tap and
/// the highlight always match what is on screen.
struct HeroView: View {
    @EnvironmentObject private var app: AppModel
    let assets: HeroAssets

    @State private var frame = 0
    @State private var zoom: CGFloat = 1
    @State private var center = CGPoint(x: 0.5, y: 0.5)      // image point at the view centre (0...1)
    @State private var overlay: CGImage?
    @State private var dragStartFrame: Int?
    @State private var dragStartCenter: CGPoint?
    @State private var pinchStart: CGFloat?
    @State private var spinTask: Task<Void, Never>?

    /// Leaves room for the bottom sheet when a muscle is selected.
    var bottomInset: CGFloat = 0

    var body: some View {
        GeometryReader { geo in
            let fit = fittedSize(geo.size)
            let shown = CGSize(width: fit.width * zoom, height: fit.height * zoom)
            let pos = CGPoint(x: geo.size.width / 2 + (0.5 - center.x) * shown.width,
                              y: geo.size.height / 2 + (0.5 - center.y) * shown.height)
            ZStack {
                if let img = assets.beauty(frame) {
                    Image(uiImage: img).resizable().interpolation(.high)
                }
                if let overlay {
                    // colour blend keeps the statue's shading and fibres; overlay adds saturation
                    Image(decorative: overlay, scale: 1).resizable().blendMode(.color)
                    Image(decorative: overlay, scale: 1).resizable().blendMode(.overlay).opacity(0.45)
                }
            }
            .compositingGroup()
            .frame(width: shown.width, height: shown.height)
            .position(pos)
            .contentShape(Rectangle())
            .gesture(dragGesture(fit: fit))
            .simultaneousGesture(pinchGesture)
            .gesture(SpatialTapGesture().onEnded { tap($0.location, size: geo.size, fit: fit) })
            .onChange(of: app.heroFocus) { _, f in
                if let f { focus(on: f.target, size: geo.size, fit: fit) }
            }
            .onChange(of: app.selectedTarget) { _, t in
                if t == nil { withAnimation(.spring(duration: 0.5)) { zoom = 1; center = CGPoint(x: 0.5, y: 0.5) } }
            }
        }
        .task(id: OverlayKey(frame: frame, tints: app.heroTints.mapValues(MaterialLibrary.key))) {
            overlay = assets.overlay(frame: frame, tints: app.heroTintsByIndex())
        }
        .accessibilityElement(children: .ignore)
        .accessibilityLabel("Muscle sculpture. Drag to turn it, tap a muscle to see how to train it.")
        .accessibilityAdjustableAction { dir in
            frame = assets.wrap(frame + (dir == .increment ? 1 : -1))
        }
    }

    private struct OverlayKey: Equatable { let frame: Int; let tints: [String: String] }

    private func fittedSize(_ size: CGSize) -> CGSize {
        let h = min(size.height, size.width / assets.aspect)
        return CGSize(width: h * assets.aspect, height: h)
    }

    // MARK: - Gestures

    private func dragGesture(fit: CGSize) -> some Gesture {
        DragGesture(minimumDistance: 6)
            .onChanged { v in
                spinTask?.cancel()
                if zoom <= 1.02 {
                    if dragStartFrame == nil { dragStartFrame = frame }
                    let step = Int((v.translation.width / 14).rounded())
                    let f = assets.wrap((dragStartFrame ?? 0) + step)
                    if f != frame { frame = f; Haptics.tick() }
                } else {
                    if dragStartCenter == nil { dragStartCenter = center }
                    let c0 = dragStartCenter ?? center
                    center = CGPoint(x: clamp(c0.x - v.translation.width / (fit.width * zoom)),
                                     y: clamp(c0.y - v.translation.height / (fit.height * zoom)))
                }
            }
            .onEnded { _ in dragStartFrame = nil; dragStartCenter = nil }
    }

    private var pinchGesture: some Gesture {
        MagnifyGesture()
            .onChanged { v in
                if pinchStart == nil { pinchStart = zoom }
                zoom = min(max((pinchStart ?? 1) * v.magnification, 1), 3.5)
                if zoom <= 1.01 { center = CGPoint(x: 0.5, y: 0.5) }
            }
            .onEnded { _ in pinchStart = nil }
    }

    private func clamp(_ v: CGFloat) -> CGFloat { min(max(v, 0), 1) }

    private func tap(_ p: CGPoint, size: CGSize, fit: CGSize) {
        let u = CGPoint(x: center.x + (p.x - size.width / 2) / (fit.width * zoom),
                        y: center.y + (p.y - size.height / 2) / (fit.height * zoom))
        guard let map = assets.idMap(frame) else { return }
        let k = map.index(at: u)
        if let r = assets.regionsByIndex[k] {
            Haptics.tick()
            app.selectTarget(r.id, focus: false)
            zoomTo(r, frame: frame, size: size, fit: fit)
        } else if app.selectedTarget != nil {
            app.selectTarget(nil)
        }
    }

    // MARK: - Focus: spin to the frame where the target is seen best, then zoom on it

    private func focus(on target: String, size: CGSize, fit: CGSize) {
        guard let r = assets.regionsByTarget[target], r.visible else { return }
        // keep the current angle if the target is already well visible from here
        let here = r.pixels[assets.wrap(frame)], best = r.pixels[r.bestFrame]
        let goal = Double(here) >= 0.6 * Double(best) ? frame : r.bestFrame
        spinTask?.cancel()
        spinTask = Task { @MainActor in
            for f in assets.path(from: frame, to: goal) {
                if Task.isCancelled { return }
                frame = f
                try? await Task.sleep(nanoseconds: 22_000_000)
            }
            zoomTo(r, frame: goal, size: size, fit: fit)
        }
    }

    private func zoomTo(_ r: HeroManifest.Region, frame f: Int, size: CGSize, fit: CGSize) {
        // bounding box of the target in this frame (from the ID map; the manifest has the best frame's)
        var box = r.box
        if f != r.bestFrame, let map = assets.idMap(f) {
            var x0 = map.width, y0 = map.height, x1 = 0, y1 = 0
            for y in stride(from: 0, to: map.height, by: 2) {
                for x in stride(from: 0, to: map.width, by: 2) where map.index(atX: x, y: y) == r.index {
                    x0 = min(x0, x); y0 = min(y0, y); x1 = max(x1, x); y1 = max(y1, y)
                }
            }
            if x1 > x0 {
                box = [Double(x0) / Double(map.width), Double(y0) / Double(map.height),
                       Double(x1) / Double(map.width), Double(y1) / Double(map.height)]
            }
        }
        let bw = max(box[2] - box[0], 0.02), bh = max(box[3] - box[1], 0.02)
        let usableH = size.height - bottomInset - 120
        let z = min(max(min(0.7 * size.width / (bw * fit.width), 0.8 * usableH / (bh * fit.height)), 1), 3)
        let cx = (box[0] + box[2]) / 2, cy = (box[1] + box[3]) / 2
        // place the target in the visible part above the sheet
        let shiftY = (bottomInset / 2) / (fit.height * z)
        withAnimation(.spring(duration: 0.7, bounce: 0.15)) {
            zoom = z
            center = CGPoint(x: clamp(cx), y: clamp(cy + shiftY))
        }
    }
}
