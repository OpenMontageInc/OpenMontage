import * as THREE from "three";

const GEOMETRY_CACHE = new Map<string, THREE.BufferGeometry>();
const MATERIAL_CACHE = new Map<string, THREE.Material>();
const TEXTURE_CACHE = new Map<string, THREE.Texture>();
const GLB_PROMISE_CACHE = new Map<string, Promise<THREE.Group>>();

export function getCachedGeometry<T extends THREE.BufferGeometry>(
  key: string,
  factory: () => T
): T {
  const existing = GEOMETRY_CACHE.get(key);
  if (existing) return existing as T;
  const created = factory();
  GEOMETRY_CACHE.set(key, created);
  return created;
}

export function getCachedMaterial<T extends THREE.Material>(
  key: string,
  factory: () => T
): T {
  const existing = MATERIAL_CACHE.get(key);
  if (existing) return existing as T;
  const created = factory();
  MATERIAL_CACHE.set(key, created);
  return created;
}

export function getCachedTexture<T extends THREE.Texture>(
  key: string,
  factory: () => T
): T {
  const existing = TEXTURE_CACHE.get(key);
  if (existing) return existing as T;
  const created = factory();
  TEXTURE_CACHE.set(key, created);
  return created;
}

export function getCachedGlbPromise(
  url: string,
  loader: () => Promise<THREE.Group>
): Promise<THREE.Group> {
  const existing = GLB_PROMISE_CACHE.get(url);
  if (existing) return existing;
  const created = loader().catch((err) => {
    GLB_PROMISE_CACHE.delete(url);
    throw err;
  });
  GLB_PROMISE_CACHE.set(url, created);
  return created;
}

export function getEngineCacheStats(): {
  geometries: number;
  materials: number;
  textures: number;
  glbs: number;
} {
  return {
    geometries: GEOMETRY_CACHE.size,
    materials: MATERIAL_CACHE.size,
    textures: TEXTURE_CACHE.size,
    glbs: GLB_PROMISE_CACHE.size,
  };
}

export function clearEngineCaches(): void {
  GEOMETRY_CACHE.clear();
  MATERIAL_CACHE.clear();
  TEXTURE_CACHE.clear();
  GLB_PROMISE_CACHE.clear();
}
