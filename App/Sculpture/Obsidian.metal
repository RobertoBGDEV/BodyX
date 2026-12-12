#include <metal_stdlib>
#include <RealityKit/RealityKit.h>
using namespace metal;

[[visible]]
void obsidianSurface(realitykit::surface_parameters params) {
    float2 uv = params.geometry().uv0();
    float4 config = params.uniforms().custom_parameter();
    float cell = uv.y * config.x;
    constexpr sampler palette(coord::normalized, address::clamp_to_edge, filter::nearest);
    half3 role = params.textures().custom().sample(palette,float2((floor(cell)+0.5)/config.x,0.5)).rgb;
    half active = half(any(role > half3(0.001h)));
    float distance = uv.x * config.y;
    float band = max(0.00015f,fwidth(distance));
    half line = half(saturate((0.001f-distance)/band+0.5f)*min(1.0f,0.0024f/band));
    float phase = fract(cell)*470.0f;
    float fibre = mix(0.5f+0.5f*cos(phase+0.32f*sin(phase*0.43f)),0.5f,smoothstep(0.6f,3.0f,fwidth(phase)));
    bool v2 = config.z >= 2.0f;
    half3 graphite = v2 ? half3(0.011h,0.013h,0.015h) : half3(0.0273h,0.0307h,0.0356h);
    half3 mineral = mix(graphite,role*half(0.84f+0.22f*fibre),active);
    auto surface = params.surface();
    surface.set_base_color(mix(mineral,v2 ? half3(0.45h,0.49h,0.49h) : half3(0.68h,0.72h,0.74h),line*(1.0h-0.55h*active)));
    surface.set_emissive_color(role*0.16h + line*half3(0.065h,0.07h,0.075h));
    surface.set_roughness(v2 ? 0.55h : 0.62h);
    surface.set_metallic(v2 ? 0.025h : 0.13h);
}
