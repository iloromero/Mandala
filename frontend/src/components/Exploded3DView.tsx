import React, { useEffect, useRef } from 'react';
import { Minus, Plus, RotateCcw } from 'lucide-react';
import * as THREE from 'three';
import type { ContourPath, MultilayerStackData, WorkSurface } from '../types';
import { contains, thinned } from '../utils/outline3d';

interface Exploded3DViewProps {
  stack: MultilayerStackData | null;
  spacingMm: number;
  onSpacingChange: (mm: number) => void;
  workSurface: WorkSurface;
}

const START = { rx: -0.62, ry: 0.5, zoom: 1 };
const FOV = 35;

/** One layer as a solid sheet with every opening cut out. */
function sheetGeometry(contours: ContourPath[], thickness: number): THREE.ExtrudeGeometry | null {
  const outers = contours
    .filter((c) => c.is_exterior && c.points.length > 2)
    .map((c) => ({ points: thinned(c.points), holes: [] as [number, number][][] }));
  for (const c of contours) {
    if (c.is_exterior || c.points.length < 3) continue;
    const owner = outers.length === 1 ? outers[0] : outers.find((o) => contains(o.points, c.points[0]));
    const hole = thinned(c.points);
    if (owner && hole.length > 2) owner.holes.push(hole);
  }
  const toVectors = (pts: [number, number][]) => pts.map(([x, y]) => new THREE.Vector2(x, -y)); // the screen is Y-up
  const shapes = outers
    .filter((o) => o.points.length > 2)
    .map((o) => {
      const shape = new THREE.Shape(toVectors(o.points));
      shape.holes = o.holes.map((h) => new THREE.Path(toVectors(h)));
      return shape;
    });
  return shapes.length ? new THREE.ExtrudeGeometry(shapes, { depth: thickness, bevelEnabled: false }) : null;
}

export const Exploded3DView: React.FC<Exploded3DViewProps> = ({ stack, spacingMm, onSpacingChange, workSurface }) => {
  const mountRef = useRef<HTMLDivElement>(null);
  const viewRef = useRef({ ...START });
  const dragRef = useRef<{ x: number; y: number; rx: number; ry: number } | null>(null);
  const sceneRef = useRef<{ scene: THREE.Scene; group: THREE.Group; redraw: () => void } | null>(null);
  const stackRef = useRef(stack);
  const spacingRef = useRef(spacingMm);
  stackRef.current = stack;
  spacingRef.current = spacingMm;

  // Scene, camera, and lights live as long as the view is open
  useEffect(() => {
    const el = mountRef.current;
    if (!el) return;
    const scene = new THREE.Scene();
    const camera = new THREE.PerspectiveCamera(FOV, 1, 1, 20000);
    const renderer = new THREE.WebGLRenderer({ antialias: true });
    renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
    el.appendChild(renderer.domElement);
    scene.add(new THREE.HemisphereLight(0xffffff, 0xb9a58c, 1.7));
    const key = new THREE.DirectionalLight(0xfff3e0, 2.6);
    key.position.set(-300, 420, 520);
    scene.add(key);
    const group = new THREE.Group();
    scene.add(group);

    let frame = 0;
    const draw = () => {
      frame = 0;
      const { rx, ry, zoom } = viewRef.current;
      group.rotation.set(rx, ry, 0);
      // Move the camera back until the whole stack fits, whatever the panel size
      const [minx, miny, maxx, maxy] = stackRef.current?.envelope_bounds_mm ?? [-150, -150, 150, 150];
      const depth = (stackRef.current?.total_thickness_mm ?? 3) + spacingRef.current * Math.max(0, (stackRef.current?.layer_count ?? 1) - 1);
      const radius = Math.hypot(maxx - minx, maxy - miny, depth) / 2;
      const half = THREE.MathUtils.degToRad(FOV / 2);
      const tightest = Math.min(half, Math.atan(Math.tan(half) * camera.aspect));
      camera.position.set(0, 0, (radius / Math.sin(tightest)) * 0.92 / zoom);
      renderer.render(scene, camera);
    };
    const redraw = () => {
      if (!frame) frame = requestAnimationFrame(draw);
    };
    sceneRef.current = { scene, group, redraw };

    const fit = () => {
      const w = Math.max(1, el.clientWidth);
      const h = Math.max(1, el.clientHeight);
      camera.aspect = w / h;
      camera.updateProjectionMatrix();
      renderer.setSize(w, h);
      redraw();
    };
    fit();
    const obs = new ResizeObserver(fit);
    obs.observe(el);
    const onWheel = (e: WheelEvent) => {
      e.preventDefault();
      viewRef.current.zoom = Math.max(0.4, Math.min(8, viewRef.current.zoom * (e.deltaY > 0 ? 0.92 : 1.08)));
      redraw();
    };
    el.addEventListener('wheel', onWheel, { passive: false });

    return () => {
      if (frame) cancelAnimationFrame(frame);
      el.removeEventListener('wheel', onWheel);
      obs.disconnect();
      renderer.dispose();
      renderer.domElement.remove();
      sceneRef.current = null;
    };
  }, []);

  // Sheets are rebuilt only when the layers themselves change
  useEffect(() => {
    const view = sceneRef.current;
    if (!view || !stack) return;
    const made: THREE.Mesh<THREE.ExtrudeGeometry, THREE.MeshStandardMaterial>[] = [];
    for (const layer of stack.layers) {
      const geometry = sheetGeometry(layer.contours, layer.thickness_mm);
      if (!geometry) continue;
      const mesh = new THREE.Mesh(geometry, new THREE.MeshStandardMaterial({ color: layer.color, roughness: 0.75 }));
      mesh.userData.index = layer.index;
      view.group.add(mesh);
      made.push(mesh);
    }
    return () => {
      for (const mesh of made) {
        view.group.remove(mesh);
        mesh.geometry.dispose();
        mesh.material.dispose();
      }
    };
    // `visible` is handled below, so hiding a layer does not rebuild anything
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [stack?.layers.map((l) => l.geometry_hash + l.color + l.thickness_mm).join()]);

  useEffect(() => {
    const view = sceneRef.current;
    if (!view) return;
    const count = stack?.layers.length ?? 0;
    for (const mesh of view.group.children) {
      const layer = stack?.layers.find((l) => l.index === mesh.userData.index);
      if (!layer) continue;
      mesh.visible = layer.visible;
      mesh.position.z = ((count + 1) / 2 - layer.index) * (layer.thickness_mm + spacingMm) - layer.thickness_mm / 2;
    }
    view.scene.background = new THREE.Color(workSurface === 'dark' ? '#16171b' : '#cfd3d6');
    view.redraw();
  }, [stack, spacingMm, workSurface]);

  const zoomBy = (factor: number) => {
    viewRef.current.zoom = Math.max(0.4, Math.min(8, viewRef.current.zoom * factor));
    sceneRef.current?.redraw();
  };

  const button = 'rounded p-1 text-studio-muted hover:bg-white/10 hover:text-studio-ink';
  return (
    <div className="relative h-full w-full">
      <div
        ref={mountRef}
        className="h-full w-full cursor-grab touch-none overflow-hidden active:cursor-grabbing"
        role="img"
        aria-label="3D view of the layers. Drag to turn, scroll to zoom."
        onPointerDown={(e) => {
          e.currentTarget.setPointerCapture(e.pointerId);
          dragRef.current = { x: e.clientX, y: e.clientY, rx: viewRef.current.rx, ry: viewRef.current.ry };
        }}
        onPointerMove={(e) => {
          const drag = dragRef.current;
          if (!drag) return;
          viewRef.current.ry = drag.ry + (e.clientX - drag.x) * 0.008;
          viewRef.current.rx = Math.max(-1.5, Math.min(1.5, drag.rx + (e.clientY - drag.y) * 0.008));
          sceneRef.current?.redraw();
        }}
        onPointerUp={() => {
          dragRef.current = null;
        }}
        onPointerCancel={() => {
          dragRef.current = null;
        }}
      />
      <div className="absolute bottom-3 left-1/2 flex w-max max-w-[95%] -translate-x-1/2 flex-wrap items-center justify-center gap-x-3 gap-y-1 rounded-md border border-studio-border bg-studio-panel px-3 py-1.5 text-xs shadow-xl">
        {(stack?.layer_count ?? 1) > 1 && (
          <label className="flex items-center gap-2 text-studio-muted">
            Gap between layers
            <input
              type="range"
              min={0}
              max={60}
              step={1}
              value={spacingMm}
              onChange={(e) => onSpacingChange(Number(e.target.value))}
              className="w-28 accent-studio-accent"
            />
            <span className="w-16 font-mono text-studio-ink">{spacingMm === 0 ? 'glued' : `${spacingMm} mm`}</span>
          </label>
        )}
        <div className="flex items-center gap-1">
          <button type="button" className={button} onClick={() => zoomBy(1 / 1.2)} title="Zoom out" aria-label="Zoom out">
            <Minus className="h-3.5 w-3.5" />
          </button>
          <button type="button" className={button} onClick={() => zoomBy(1.2)} title="Zoom in" aria-label="Zoom in">
            <Plus className="h-3.5 w-3.5" />
          </button>
          <button
            type="button"
            className={button}
            onClick={() => {
              viewRef.current = { ...START };
              sceneRef.current?.redraw();
            }}
            title="Back to the first view"
            aria-label="Reset view"
          >
            <RotateCcw className="h-3.5 w-3.5" />
          </button>
        </div>
        <span className="hidden text-studio-muted sm:inline">Drag to turn</span>
      </div>
    </div>
  );
};
