import React, { useEffect, useMemo, useRef, useState } from "react";
import * as THREE from "three";
import { GLTFLoader } from "three/examples/jsm/loaders/GLTFLoader.js";
import { continueRender, delayRender, staticFile } from "remotion";
import { getCachedGlbPromise } from "../cache.ts";
import { computeGlbNormalizationTransform, sanitizeGlbFileName } from "./catalogRegistry.ts";

const SHARED_GLTF_LOADER = new GLTFLoader();

function loadGlbSceneCached(file: string): Promise<THREE.Group> {
  const url = staticFile(`assets/glb/${file}`);
  return getCachedGlbPromise(url, () =>
    SHARED_GLTF_LOADER.loadAsync(url).then((gltf) => gltf.scene)
  );
}

export interface GlbAssetProps {
  file: string;
  targetHeightM: number;
  position?: [number, number, number];
  rotationY?: number;
  scale?: number;
  fallback?: React.ReactNode;
}

export const GlbAsset: React.FC<GlbAssetProps> = ({
  file,
  targetHeightM,
  position = [0, 0, 0],
  rotationY = 0,
  scale = 1,
  fallback = null,
}) => {
  const safeFile = sanitizeGlbFileName(file);
  const [scene, setScene] = useState<THREE.Group | null>(null);
  const [failed, setFailed] = useState(!safeFile);
  const handleRef = useRef<number | null>(null);

  useEffect(() => {
    if (!safeFile) {
      setFailed(true);
      return;
    }
    let cancelled = false;
    setFailed(false);
    const handle = delayRender(`Loading GLB ${safeFile}`);
    handleRef.current = handle;

    loadGlbSceneCached(safeFile)
      .then((template) => {
        if (cancelled) return;
        const cloned = template.clone(true);
        cloned.traverse((obj) => {
          if ((obj as THREE.Mesh).isMesh) {
            obj.castShadow = true;
            obj.receiveShadow = true;
          }
        });
        setScene(cloned);
        if (handleRef.current !== null) {
          continueRender(handleRef.current);
          handleRef.current = null;
        }
      })
      .catch((err) => {
        console.warn(`[GlbAsset] Failed to load "${safeFile}", using fallback:`, err);
        if (!cancelled) setFailed(true);
        if (handleRef.current !== null) {
          continueRender(handleRef.current);
          handleRef.current = null;
        }
      });

    return () => {
      cancelled = true;
      if (handleRef.current !== null) {
        continueRender(handleRef.current);
        handleRef.current = null;
      }
    };
  }, [safeFile]);

  const norm = useMemo(() => {
    if (!scene) return { scale: 1, offset: [0, 0, 0] as [number, number, number] };
    const box = new THREE.Box3().setFromObject(scene);
    return computeGlbNormalizationTransform(
      [box.min.x, box.min.y, box.min.z],
      [box.max.x, box.max.y, box.max.z],
      targetHeightM
    );
  }, [scene, targetHeightM]);

  if (failed) {
    return <>{fallback}</>;
  }
  if (!scene) {
    return null;
  }

  return (
    <group position={position} rotation={[0, rotationY, 0]} scale={scale}>
      <group position={norm.offset} scale={norm.scale}>
        <primitive object={scene} />
      </group>
    </group>
  );
};
