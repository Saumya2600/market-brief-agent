// Types for elastic-mesh.engine.js (the engine itself is plain JavaScript).
export interface ElasticMeshConfig {
  /** Image URL for the surface; an empty string draws the colour gradient. */
  image: string;
  borderRadius: number;
  color1: string;
  color2: string;
  highlight: string;
  showGrid: boolean;
  gridDensity: number;
  gridOpacity: number;
  gridColor: string;
  stiffness: number;
  damping: number;
  grabRadius: number;
  pull: number;
  wobble: number;
  tilt: number;
  shading: number;
  resolution: number;
  interaction: 'hover' | 'drag';
  enabled: boolean;
}

export interface ElasticMeshHandle {
  ready: Promise<void>;
  update(next: ElasticMeshConfig): void;
  destroy(): void;
}

export function createElasticMesh(container: HTMLElement, initial: ElasticMeshConfig): ElasticMeshHandle;
export function createElasticField(size: number, width: number, height: number): unknown;
