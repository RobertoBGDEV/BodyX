import * as THREE from 'three';

export const OBSIDIAN_ROLES = {primary: 0xff620f, secondary: 0xd97d36, stabilizer: 0x986a36};

// One shared lookup for all surface patches. UV.x is distance to an anatomical
// boundary; UV.y identifies the underlying belly and its transverse fibre coordinate.
export function sculptureSurface(spec) {
  const bytes = new Uint8Array(spec.rows * 4);
  const palette = new THREE.DataTexture(bytes, 1, spec.rows);
  palette.magFilter = palette.minFilter = THREE.NearestFilter;
  palette.needsUpdate = true;
  const v2 = spec.version >= 2;
  const contours = {value:1};
  const shell = new THREE.MeshStandardMaterial({color: 0xffffff, metalness: v2 ? .025 : .13, roughness: v2 ? .55 : .62, side: THREE.DoubleSide});
  shell.defines = {USE_UV: ''};
  shell.onBeforeCompile = shader => {
    shader.uniforms.showContours = contours;
    shader.uniforms.activationPalette = {value: palette};
    shader.vertexShader = 'varying vec2 vAtlas;\n' + shader.vertexShader.replace('#include <uv_vertex>', '#include <uv_vertex>\nvAtlas=uv;');
    shader.fragmentShader = 'uniform float showContours;\nuniform sampler2D activationPalette;\nvarying vec2 vAtlas;\n' + shader.fragmentShader
      .replace('#include <color_fragment>', `#include <color_fragment>
        vec4 role = texture2D(activationPalette, vec2(.5, vAtlas.y));
        float across = vAtlas.x * ${spec.distanceScale.toFixed(4)};
        float band = max(.00015, fwidth(across));
        float line = showContours * clamp((.00100 - across) / band + .5, 0., 1.) * min(1., .0024/band);
        float fiberPhase = fract(vAtlas.y * ${spec.rows.toFixed(1)}) * 470.;
        float fibre = .5 + .5*cos(fiberPhase + .32*sin(fiberPhase*.43));
        fibre = mix(fibre, .5, smoothstep(.6,3.,fwidth(fiberPhase)));
        vec3 graphite = ${v2 ? 'vec3(.011,.013,.015)' : 'vec3(.0273,.0307,.0356)'} * (1.-.18*exp(-pow((across-.002)/.0013,2.)));
        vec3 mineral = mix(graphite, role.rgb * (.84+.22*fibre), role.a);
        diffuseColor.rgb = mix(mineral, ${v2 ? 'vec3(.45,.49,.49)' : 'vec3(.68,.72,.74)'}, line*(1.-.55*role.a));
      `)
      .replace('#include <emissivemap_fragment>', '#include <emissivemap_fragment>\ntotalEmissiveRadiance += role.rgb * role.a * .16 + line * vec3(.065,.07,.075);');
  };
  const color = new THREE.Color();
  return {
    shell,
    setContours(enabled) { contours.value = enabled ? 1 : 0; },
    contains(id) { return spec.regions.some(r => r.id === id); },
    update(selected, mirror, roles, targetRoles) {
      bytes.fill(0);
      spec.regions.forEach(({id, target}, i) => {
        if (!id) return;
        const role = id === selected ? 'primary' : id === mirror ? 'secondary' : roles[id] || targetRoles[target];
        if (!role) return;
        color.setHex(OBSIDIAN_ROLES[role]);
        bytes.set([Math.round(color.r*255),Math.round(color.g*255),Math.round(color.b*255),255], i*4);
      });
      palette.needsUpdate = true;
    }
  };
}

export function mineral(kind, tint, normal, version) {
  const swatches = {graphite:0x33373c, basalt:0x22252a, smoky_quartz:0x47494b, bone:0x777d81,
    muscle:0x383c40, tendon:0x555a5c, connective:0x494e50, eye:0x505458};
  const cast = version >= 2 && ['graphite','smoky_quartz'].includes(kind);
  if (cast) { swatches.graphite=0x1b1e21; swatches.smoky_quartz=0x202427; }
  const active = tint != null;
  return new THREE.MeshStandardMaterial({
    color: tint ?? swatches[kind] ?? swatches.graphite, roughness: kind === 'smoky_quartz' ? .42 : cast ? .55 : .61,
    metalness: cast ? .025 : .13, normalMap: active && kind === 'muscle' ? normal : null,
    normalScale: new THREE.Vector2(.38,.38), emissive: active ? tint : 0x000000,
    emissiveIntensity:.12, side:THREE.DoubleSide
  });
}

export function lightSculpture(scene, camera, key, fill, rim) {
  scene.background = null;
  scene.environmentIntensity = .57;
  const target = new THREE.Object3D(); camera.add(target);
  key.target = fill.target = rim.target = target;
  key.position.set(-2.3,3.5,3.1); key.color.setHex(0xfff1dc); key.intensity=2.65;
  fill.position.set(2.6,.7,2.2); fill.color.setHex(0xc3d2db); fill.intensity=.84;
  rim.position.set(1.8,2.5,-1.4); rim.color.setHex(0xe9ebea); rim.intensity=2.5;
}
