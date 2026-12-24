// The Pearl look of the clay bodies (docs/looks.md): a matte black body that gives off its own light. The same light
// as the web viewer's (web/clay.js): a white outline that breathes on an eight second beat, fibre lines faint on the
// whole body and bright on the muscles that are lit, a thin line along every muscle's border.
//
// Numbers that change from muscle to muscle come in the material's custom value (PearlLight.swift):
//   x  the light's colour, 0xRRGGBB as a whole number
//   y  how strong the light is: 0 unlit, 1 full, a little more for the hardest work
//   z  the beat: 0 to 1, how far out the breath is; below 0, the shader's own clock
//   w  the kind of surface, a sum of: 1 chart colours (map, explore), 2 a deep muscle, 4 the body turned to glass,
//      8 bare skin (no fibres), 16 hold still (Reduce Motion), 32 equipment (the outline alone)
// Texture coordinates (SculptureController.makeEntity): x across the muscle's fibres, in tiles of 2.2 cm (below -900:
// no fibre direction known here), y the distance to the muscle's border in metres.
//
// tools/looks/metal_check compiles this file with clang on any machine and draws the app's body with it.
#include <metal_stdlib>
#include <RealityKit/RealityKit.h>
using namespace metal;

constant float pearlBeat = 8.0f;
constant float3 pearlRim = float3(0.855f, 0.888f, 0.956f);          // #eef2fa, linear

static float3 pearlLinear(float3 c) {                               // sRGB to linear
    return mix(c / 12.92f, pow((c + 0.055f) / 1.055f, float3(2.4f)), step(float3(0.04045f), c));
}

static float3 pearlUnpack(float packed) {
    // a float holds these whole numbers exactly; do not add 0.5 to round (above 2^23 that lands on the next number)
    float r = floor(packed / 65536.0f), g = floor((packed - r * 65536.0f) / 256.0f);
    return pearlLinear(float3(r, g, packed - r * 65536.0f - g * 256.0f) / 255.0f);
}

/// How far out the breath is.
static float pearlTravel(float given, float time) {
    return given >= 0.0f ? given : 0.5f - 0.5f * cos(2.0f * M_PI_F * fract(time / pearlBeat));
}

/// Lines one unit apart, `width` wide, smooth at any size; where they are too thin to draw, their average light.
static float pearlLines(float x, float width) {
    float d = abs(fract(x - 0.5f) - 0.5f), f = fwidth(x);
    return mix(1.0f - smoothstep(width * 0.5f - f * 0.5f, width * 0.5f + f * 0.75f, d), 0.9f * width, smoothstep(0.25f, 0.6f, f));
}

[[visible]]
void pearlSurface(realitykit::surface_parameters params) {
    float4 custom = params.uniforms().custom_parameter();
    float time = params.uniforms().time();
    int kind = int(custom.w + 0.5f);
    bool chart = (kind & 1) != 0, deep = (kind & 2) != 0, glass = (kind & 4) != 0, skin = (kind & 8) != 0, still = (kind & 16) != 0, kit = (kind & 32) != 0;
    float3 color = pearlUnpack(custom.x);
    float strength = custom.y;
    float on = saturate(strength);
    float k = pearlTravel(custom.z, time);

    float3 n = normalize(params.geometry().normal());
    float3 v = normalize(params.geometry().view_direction());
    float nv = saturate(dot(n, v));
    // the fragment's position holds 1 / depth: close up there is less glow, on a thinner outline, so the fibres stay clear
    float depth = 1.0f / max(params.geometry().screen_position().w, 1e-4f);
    float far = smoothstep(0.5f, 3.8f, depth);

    float2 uv = params.geometry().uv0();
    float drawn = pearlLines(uv.x * 8.0f, 0.22f);
    float fibre = skin || kit ? 0.0f : uv.x < -900.0f ? 0.2f : drawn;
    float border = min(uv.y, 1.0f - uv.y);                          // the same whichever way up the coordinates arrive
    float b = max(fwidth(border), 1e-5f);
    float edge = skin || deep || kit ? 0.0f : 1.0f - smoothstep(0.0007f - b, 0.0007f + b, border);
    // a slow run of light up the body, three to a beat
    float flow = 0.8f + 0.2f * sin(params.geometry().world_position().y * 50.0f - (still ? 0.0f : time * 2.356f));
    float gain = 0.95f + 1.25f * far;

    float3 light;
    if (deep) {
        light = strength * color * (fibre * gain * flow + 0.1f + 0.9f * (1.0f - nv) * (1.0f - nv));
    } else {
        light = float3(0.55f, 0.62f, 0.75f) * (fibre + edge) * (0.05f + 0.04f * k) * (0.7f + 0.3f * far) * (1.0f - on);
        light += chart ? strength * color * (fibre * 0.75f * (0.7f + 0.3f * flow) + 0.1f + 0.22f * nv * nv + edge * 0.9f)
                       : strength * color * (fibre * gain * flow + 0.03f + edge * 0.8f);
        // the outline, from the two sides behind the body
        float3 right = normalize(cross(float3(0.0f, 1.0f, 0.0f), v)), up = cross(v, right);
        float3 seen = float3(dot(n, right), dot(n, up), dot(n, v));
        float sides = smoothstep(-0.15f, 0.75f, dot(seen, normalize(float3(-1.0f, 0.35f, -0.5f))))
                    + smoothstep(-0.15f, 0.75f, dot(seen, normalize(float3(1.0f, 0.35f, -0.5f))));
        light += pearlRim * (0.4f + 0.75f * k) * (0.34f + 0.66f * far) * (chart ? 0.6f : 1.0f)
               * pow(1.0f - nv, 3.4f - 1.2f * far) * sides;
    }
    if (kit) light = light * 0.62f + pearlRim * 0.012f;
    // the glass body is drawn at a quarter of its strength (SculptureController.applyXray): keep its outline
    if (glass) light *= 2.2f;

    auto surface = params.surface();
    surface.set_base_color(half3(0.012f, 0.013f, 0.016f));
    surface.set_emissive_color(half3(min(light, float3(1.7f))));    // brighter than this, edges turn jagged
    surface.set_roughness(half(0.7f));
    surface.set_metallic(half(0.0f));
    surface.set_specular(half(0.35f));
}

/// The air behind the body: a faint light round its chest that breathes with it. Custom value: x the height of the
/// view on the backdrop's plane, in metres; z the beat, as above.
[[visible]]
void pearlBackdrop(realitykit::surface_parameters params) {
    float4 custom = params.uniforms().custom_parameter();
    float k = pearlTravel(custom.z, params.uniforms().time());
    float3 at = params.geometry().model_position();
    float2 p = float2(at.x, at.y) / max(custom.x, 0.001f) - float2(0.0f, 0.14f);
    float3 c = mix(float3(0.082f, 0.098f, 0.133f), float3(0.016f, 0.020f, 0.024f), saturate(length(p) / 0.7f));   // #151922, #040506
    params.surface().set_emissive_color(half3(pearlLinear(c) * (0.8f + 0.4f * k)));
}

// ---- the glow round everything bright: PearlGlow.swift runs these after each frame ---------------------------------

constexpr sampler pearlSampler(coord::normalized, address::clamp_to_edge, filter::linear);

/// The bright parts of the picture, four times smaller.
[[kernel]]
void pearlGlowPick(uint2 gid [[thread_position_in_grid]],
                   texture2d<half, access::sample> picture [[texture(0)]],
                   texture2d<half, access::write> bright [[texture(1)]]) {
    if (gid.x >= bright.get_width() || gid.y >= bright.get_height()) { return; }
    float2 size = float2(bright.get_width(), bright.get_height());
    float2 at = (float2(gid) + 0.5f) / size, q = 0.25f / size;
    half3 c = (picture.sample(pearlSampler, at + float2(-q.x, -q.y)).rgb + picture.sample(pearlSampler, at + float2(q.x, -q.y)).rgb
             + picture.sample(pearlSampler, at + float2(-q.x, q.y)).rgb + picture.sample(pearlSampler, at + float2(q.x, q.y)).rgb) * half(0.25f);
    half luma = dot(c, half3(0.2126f, 0.7152f, 0.0722f));
    bright.write(half4(c * smoothstep(half(0.42f), half(0.62f), luma), half(1.0f)), gid);
}

/// The picture with its glow on top, near and wide, and a grain finer than one step of the screen so that the dark
/// backdrop shows no bands.
[[kernel]]
void pearlGlowAdd(uint2 gid [[thread_position_in_grid]],
                  texture2d<half, access::read> picture [[texture(0)]],
                  texture2d<half, access::sample> near [[texture(1)]],
                  texture2d<half, access::sample> wide [[texture(2)]],
                  texture2d<half, access::write> out [[texture(3)]]) {
    if (gid.x >= out.get_width() || gid.y >= out.get_height()) { return; }
    float2 at = (float2(gid) + 0.5f) / float2(out.get_width(), out.get_height());
    half4 c = picture.read(gid);
    half3 sum = c.rgb + near.sample(pearlSampler, at).rgb * half(0.4f) + wide.sample(pearlSampler, at).rgb * half(0.5f);
    float grain = fract(sin(dot(float2(gid), float2(12.9898f, 78.233f))) * 43758.5453f) - 0.5f;
    float luma = dot(float3(sum), float3(0.2126f, 0.7152f, 0.0722f));
    float step8 = 0.0003f + 0.0085f * pow(max(luma, 0.0f), 0.58f);
    out.write(half4(max(sum + half3(half(grain * step8)), half3(0.0f)), c.a), gid);
}
