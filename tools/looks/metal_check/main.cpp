// Draws a scene (scene.bin from draw.py) with the app's own shaders, on the processor.
//   metal_check scene.bin out.ppm
#include <thread>
#include "../../../App/Sculpture/Pearl.metal"
#include <cstdio>
#include <cstring>
#undef thread
using namespace glm;
struct Vert { vec3 p, n; vec2 uv; };
struct Part { uint first, count; vec4 custom; };                  // a range of triangles and its material's custom value

int main(int argc, char **argv) {
    FILE *f = fopen(argv[1], "rb");
    int head[6]; float cam[12];                                    // width, height, verts, tris, parts, samples a side
    if (!f || fread(head, 4, 6, f) != 6 || fread(cam, 4, 12, f) != 12) return 1;
    int W = head[0] * head[5], H = head[1] * head[5];
    std::vector<Vert> v(head[2]); std::vector<uvec3> t(head[3]); std::vector<Part> parts(head[4]);
    if (fread(v.data(), sizeof(Vert), v.size(), f) != v.size() || fread(t.data(), 12, t.size(), f) != t.size()
        || fread(parts.data(), sizeof(Part), parts.size(), f) != parts.size()) return 1;
    vec3 eye(cam[0], cam[1], cam[2]), target(cam[3], cam[4], cam[5]);
    float tanH = std::tan(radians(cam[6]) / 2), time = cam[7], beat = cam[8]; bool glass = cam[9] > 0;
    vec3 fw = normalize(target - eye), rt = normalize(cross(fw, vec3(0, 1, 0))), up = cross(rt, fw);
    auto toView = [&](vec3 p) { vec3 d = p - eye; return vec3(dot(d, rt), dot(d, up), dot(d, fw)); };
    auto toScreen = [&](vec3 q) { return vec3((q.x / (q.z * tanH) * H + W) * 0.5f, (H - q.y / (q.z * tanH) * H) * 0.5f, q.z); };
    std::vector<vec3> sv(v.size());
    for (size_t i = 0; i < v.size(); i++) sv[i] = toScreen(toView(v[i].p));
    // the nearest triangle of each pixel: one layer for what is drawn solid, one for the body over it when it is glass
    std::vector<uint> partOf(t.size());
    for (uint k = 0; k < parts.size(); k++) for (uint i = 0; i < parts[k].count; i++) partOf[parts[k].first + i] = k;
    const uint none = ~0u;
    std::vector<uint> top[2] = {std::vector<uint>(size_t(W) * H, none), std::vector<uint>(size_t(W) * H, none)};
    std::vector<float> z[2] = {std::vector<float>(size_t(W) * H, 1e9f), std::vector<float>(size_t(W) * H, 1e9f)};
    for (uint i = 0; i < t.size(); i++) {
        vec3 a = sv[t[i].x], b = sv[t[i].y], c = sv[t[i].z];
        if (a.z < 0.02f || b.z < 0.02f || c.z < 0.02f) continue;
        float area = (b.x - a.x) * (c.y - a.y) - (b.y - a.y) * (c.x - a.x);
        if (area >= 0) continue;                                    // facing away
        int l = glass && !(int(parts[partOf[i]].custom.w) & 2);
        int x0 = std::max(0, int(std::min({a.x, b.x, c.x}))), x1 = std::min(W - 1, int(std::max({a.x, b.x, c.x})) + 1);
        int y0 = std::max(0, int(std::min({a.y, b.y, c.y}))), y1 = std::min(H - 1, int(std::max({a.y, b.y, c.y})) + 1);
        for (int y = y0; y <= y1; y++) for (int x = x0; x <= x1; x++) {
            float px = x + 0.5f, py = y + 0.5f;
            float wb = ((px - a.x) * (c.y - a.y) - (py - a.y) * (c.x - a.x)) / area, wc = ((b.x - a.x) * (py - a.y) - (b.y - a.y) * (px - a.x)) / area, wa = 1 - wb - wc;
            if (wa < 0 || wb < 0 || wc < 0) continue;
            float d = 1 / (wa / a.z + wb / b.z + wc / c.z);
            size_t o = size_t(y) * W + x;
            if (d < z[l][o]) { z[l][o] = d; top[l][o] = i; }
        }
    }
    auto shade = [&](uint i, float px, float py) {                   // one pixel of one triangle, as RealityKit calls it
        vec3 a = sv[t[i].x], b = sv[t[i].y], c = sv[t[i].z];
        float area = (b.x - a.x) * (c.y - a.y) - (b.y - a.y) * (c.x - a.x);
        vec3 col(0);
        quad().seen[0].clear(); quad().seen[1].clear(); quad().n = 0;
        for (int pass = 0; pass < 3; pass++) {
            quad().pass = pass;
            float x = px + (pass == 0), y = py + (pass == 1);
            float wb = ((x - a.x) * (c.y - a.y) - (y - a.y) * (c.x - a.x)) / area, wc = ((b.x - a.x) * (y - a.y) - (b.y - a.y) * (x - a.x)) / area, wa = 1 - wb - wc;
            vec3 w(wa / a.z, wb / b.z, wc / c.z); float d = 1 / (w.x + w.y + w.z); w *= d;
            const Vert &A = v[t[i].x], &B = v[t[i].y], &C = v[t[i].z];
            realitykit::surface_parameters s;
            s.u = {time, parts[partOf[i]].custom};
            s.u.c.z = beat;
            vec3 p = A.p * w.x + B.p * w.y + C.p * w.z;
            s.g = {A.n * w.x + B.n * w.y + C.n * w.z, eye - p, p, p, A.uv * w.x + B.uv * w.y + C.uv * w.z, vec4(x, y, 0, 1 / d)};
            s.out.emission = &col;
            pearlSurface(s);
        }
        return col;
    };
    metal::Image big(W, H);
    auto rows = [&](int h, auto fn) {
        std::vector<std::thread> th;
        for (int k = 0; k < 4; k++) th.emplace_back([&, k] { for (int y = k; y < h; y += 4) fn(y); });
        for (auto &x : th) x.join();
    };
    rows(H, [&](int y) {
        for (int x = 0; x < W; x++) {
            size_t o = size_t(y) * W + x;
            vec3 col(0);
            realitykit::surface_parameters s;                        // the backdrop's plane, one metre high here
            s.u = {time, vec4(1, 0, beat, 0)};
            s.g.m = vec3((x + 0.5f - W * 0.5f) / H, 0.5f - (y + 0.5f) / H, 0);
            s.out.emission = &col;
            pearlBackdrop(s);
            if (top[0][o] != none) col = shade(top[0][o], x + 0.5f, y + 0.5f);
            if (top[1][o] != none) col = mix(col, shade(top[1][o], x + 0.5f, y + 0.5f), 0.28f);
            big.px[o] = vec4(col, 1);
        }
    });
    // four samples a pixel, like the phone; then the glow, on a picture that a screen could show
    int k = head[5], w = head[0], h = head[1];
    metal::Image pic(w, h);
    auto screen = [](vec3 x) { x *= 0.8f; return clamp((x * (2.51f * x + 0.03f)) / (x * (2.43f * x + 0.59f) + 0.14f), vec3(0), vec3(1)); };
    rows(h, [&](int y) { for (int x = 0; x < w; x++) { vec3 c(0); for (int j = 0; j < k; j++) for (int i = 0; i < k; i++) c += screen(vec3(big.px[size_t(y * k + j) * W + x * k + i])); pic.px[size_t(y) * w + x] = vec4(c / float(k * k), 1); } });
    auto blur = [&](metal::Image &im, float sigma) {
        int r = int(sigma * 3); std::vector<float> g(r + 1); float sum = 0;
        for (int i = 0; i <= r; i++) { g[i] = std::exp(-0.5f * i * i / (sigma * sigma)); sum += i ? 2 * g[i] : g[i]; }
        for (int dir = 0; dir < 2; dir++) {
            metal::Image o(im.w, im.h);
            rows(im.h, [&](int y) { for (int x = 0; x < im.w; x++) { vec4 c(0); for (int i = -r; i <= r; i++) {
                int X = clamp(dir ? x : x + i, 0, im.w - 1), Y = clamp(dir ? y + i : y, 0, im.h - 1); c += im.px[size_t(Y) * im.w + X] * g[abs(i)] / sum; } o.px[size_t(y) * im.w + x] = c; } });
            im = o;
        }
    };
    // PearlGlow.swift: a quarter of the size, two blurs
    metal::Image near((w + 3) / 4, (h + 3) / 4), wide((w + 15) / 16, (h + 15) / 16), out(w, h);
    rows(near.h, [&](int y) { for (int x = 0; x < near.w; x++) pearlGlowPick(uvec2(x, y), {&pic}, {&near}); });
    rows(wide.h, [&](int y) { for (int x = 0; x < wide.w; x++) wide.px[size_t(y) * wide.w + x] = metal::texture2d<float, metal::access::sample>{&near}.sample(pearlSampler, vec2((x + 0.5f) / wide.w, (y + 0.5f) / wide.h)); });
    blur(near, 3); blur(wide, 3);
    rows(h, [&](int y) { for (int x = 0; x < w; x++) pearlGlowAdd(uvec2(x, y), {&pic}, {&near}, {&wide}, {&out}); });
    FILE *g = fopen(argv[2], "wb");
    fprintf(g, "P6 %d %d 255\n", w, h);
    for (auto &c : out.px) for (int i = 0; i < 3; i++) { float x = clamp(c[i], 0.0f, 1.0f); x = x <= 0.0031308f ? x * 12.92f : 1.055f * std::pow(x, 1 / 2.4f) - 0.055f; fputc(int(x * 255 + 0.5f), g); }
    fclose(g);
}
