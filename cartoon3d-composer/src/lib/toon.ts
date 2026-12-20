import * as THREE from "three";

/**
 * Creates a discrete 1D DataTexture gradient map for MeshToonMaterial.
 * Deterministic and lightweight; no external texture files required.
 */
export function createToonGradientTexture(steps = 4): THREE.DataTexture {
  const count = Math.max(2, Math.min(8, Math.floor(steps)));
  const data = new Uint8Array(count * 4);

  for (let i = 0; i < count; i++) {
    const t = i / (count - 1);
    const shade = Math.round(70 + t * 185);
    const idx = i * 4;
    data[idx] = shade;
    data[idx + 1] = shade;
    data[idx + 2] = shade;
    data[idx + 3] = 255;
  }

  const texture = new THREE.DataTexture(data, count, 1, THREE.RGBAFormat);
  texture.minFilter = THREE.NearestFilter;
  texture.magFilter = THREE.NearestFilter;
  texture.generateMipmaps = false;
  texture.needsUpdate = true;
  return texture;
}

/**
 * Creates a crisp paper-cutout outline shader material using inverted-hull
 * vertex extrusion along smoothed normals.
 */
export function createPaperEdgeMaterial(
  edgeColor = "#ffffff",
  thickness = 0.045
): THREE.ShaderMaterial {
  return new THREE.ShaderMaterial({
    uniforms: {
      uColor: { value: new THREE.Color(edgeColor) },
      uThickness: { value: thickness },
    },
    vertexShader: `
      uniform float uThickness;
      void main() {
        vec3 extruded = position + normalize(normal) * uThickness;
        gl_Position = projectionMatrix * modelViewMatrix * vec4(extruded, 1.0);
      }
    `,
    fragmentShader: `
      uniform vec3 uColor;
      void main() {
        gl_FragColor = vec4(uColor, 1.0);
      }
    `,
    side: THREE.BackSide,
    depthWrite: true,
  });
}
