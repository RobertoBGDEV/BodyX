// The parts of RealityKit's surface shader interface that Pearl.metal uses, with the names and types of Apple's
// "Metal RealityKit APIs" reference.
#pragma once
#include <metal_stdlib>
namespace realitykit {
struct surface_parameters {
    struct Uniforms { float t; metal::float4 c; float time() const { return t; } metal::float4 custom_parameter() const { return c; } } u;
    struct Geometry {
        metal::float3 n, v, w, m; metal::float2 uv; metal::float4 s;
        metal::float3 normal() const { return n; }
        metal::float3 view_direction() const { return v; }
        metal::float3 world_position() const { return w; }
        metal::float3 model_position() const { return m; }
        metal::float2 uv0() const { return uv; }
        metal::float4 screen_position() const { return s; }
    } g;
    struct Surface {
        metal::half3 *emission;
        void set_base_color(metal::half3) {}
        void set_emissive_color(metal::half3 c) { *emission = c; }
        void set_roughness(metal::half) {}
        void set_metallic(metal::half) {}
        void set_specular(metal::half) {}
    } out;
    Uniforms uniforms() const { return u; }
    Geometry geometry() const { return g; }
    Surface surface() const { return out; }
};
}
