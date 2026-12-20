import React, { useEffect, useMemo } from "react";
import * as THREE from "three";
import type { LightingPreset } from "../lib/schema.ts";
import { getSkyPalette } from "./skyMath.ts";

export interface SkyDomeProps {
  preset: LightingPreset;
  frame: number;
  fps: number;
}

const HORIZON_PEAKS = Array.from({ length: 28 }, (_, i) => {
  const angle = (i / 28) * Math.PI * 2;
  const h = 8 + Math.abs(Math.sin(i * 2.17)) * 12;
  const w = 14 + Math.abs(Math.cos(i * 1.43)) * 8;
  return {
    x: Math.cos(angle) * 62,
    z: Math.sin(angle) * 62,
    rotY: -angle + Math.PI / 2,
    h,
    w,
  };
});

export const SkyDome: React.FC<SkyDomeProps> = ({ preset, frame, fps }) => {
  const pal = getSkyPalette(preset);
  const t = frame / Math.max(1, fps);

  const skyMat = useMemo(() => {
    return new THREE.ShaderMaterial({
      uniforms: {
        uZenith: { value: new THREE.Color(pal.zenith) },
        uMid: { value: new THREE.Color(pal.mid) },
        uHorizon: { value: new THREE.Color(pal.horizon) },
        uTime: { value: 0 },
      },
      vertexShader: `
        varying vec3 vWorldPos;
        void main() {
          vec4 wp = modelMatrix * vec4(position, 1.0);
          vWorldPos = wp.xyz;
          gl_Position = projectionMatrix * viewMatrix * wp;
        }
      `,
      fragmentShader: `
        uniform vec3 uZenith;
        uniform vec3 uMid;
        uniform vec3 uHorizon;
        uniform float uTime;
        varying vec3 vWorldPos;
        void main() {
          vec3 dir = normalize(vWorldPos);
          float h = clamp(dir.y, 0.0, 1.0);
          vec3 col = mix(uHorizon, uMid, smoothstep(0.0, 0.28, h));
          col = mix(col, uZenith, smoothstep(0.28, 0.85, h));
          float wisp = sin(dir.x * 9.0 + uTime * 0.15) * cos(dir.z * 7.0 - uTime * 0.1);
          col += vec3(0.035) * smoothstep(0.1, 0.7, h) * max(0.0, wisp);
          gl_FragColor = vec4(col, 1.0);
        }
      `,
      side: THREE.BackSide,
      depthWrite: false,
    });
  }, [pal.zenith, pal.mid, pal.horizon]);

  skyMat.uniforms.uTime.value = t;

  useEffect(() => {
    return () => {
      skyMat.dispose();
    };
  }, [skyMat]);

  return (
    <group>
      <mesh material={skyMat}>
        <sphereGeometry args={[88, 24, 16]} />
      </mesh>
      {pal.showMoon && (
        <mesh position={[-28, 34, -52]}>
          <sphereGeometry args={[2.6, 16, 16]} />
          <meshBasicMaterial color="#e2e8f0" fog={false} />
        </mesh>
      )}
      {HORIZON_PEAKS.map((p, idx) => (
        <mesh
          key={idx}
          position={[p.x, p.h * 0.35 - 1, p.z]}
          rotation={[0, p.rotY, 0]}
        >
          <coneGeometry args={[p.w * 0.65, p.h, 5]} />
          <meshBasicMaterial color={pal.silhouette} />
        </mesh>
      ))}
    </group>
  );
};
