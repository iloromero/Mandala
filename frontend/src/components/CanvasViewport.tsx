import React, { useCallback, useEffect, useRef, useState } from 'react';
import { Maximize2, Minimize2, Ruler, Grid, Columns, SplitSquareHorizontal, Crosshair, ZoomIn, ZoomOut } from 'lucide-react';
import type { MultilayerStackData, PreviewData, PreviewMode, WorkSurface } from '../types';
import { cutBounds } from '../utils/cutBounds';

export interface CameraState {
  cx: number; // world mm center X
  cy: number; // world mm center Y
  zoom: number; // px per mm
}

interface CanvasViewportProps {
  preview: PreviewData | null;
  previousPreview: PreviewData | null;
  multilayerStack: MultilayerStackData | null;
  mode: PreviewMode;
  workSurface: WorkSurface;
  materialColor: string;
  contourLines: boolean;
  framed: boolean;
  camera: CameraState;
  onCameraChange: (cam: CameraState) => void;
  showGrid: boolean;
  showRulers: boolean;
  showDimensions: boolean;
  compareMode: 'none' | 'split' | 'side_by_side';
  onToggleGrid: () => void;
  onToggleRulers: () => void;
  onToggleDimensions: () => void;
  onCompareModeChange: (m: 'none' | 'split' | 'side_by_side') => void;
  onFitView: () => void;
  pxPerMmCalibrated: number | null;
  onSetRealScale: () => void;
}

function drawContoursPath(ctx: CanvasRenderingContext2D, contours: PreviewData['contours']) {
  ctx.beginPath();
  for (const c of contours) {
    const pts = c.points;
    if (pts.length < 3) continue;
    ctx.moveTo(pts[0][0], pts[0][1]);
    for (let i = 1; i < pts.length; i++) {
      ctx.lineTo(pts[i][0], pts[i][1]);
    }
    ctx.closePath();
  }
}

/** Outlines of the design, with the crossings of woven bands when asked for. */
function strokeOutlines(ctx: CanvasRenderingContext2D, data: PreviewData, color: string, width: number, withCrossings: boolean) {
  drawContoursPath(ctx, data.contours);
  for (const line of withCrossings ? data.weave_lines : []) {
    line.forEach(([x, y], i) => (i === 0 ? ctx.moveTo(x, y) : ctx.lineTo(x, y)));
  }
  ctx.strokeStyle = color;
  ctx.lineWidth = width;
  ctx.lineJoin = 'round';
  ctx.lineCap = 'round';
  ctx.stroke();
}

export const CanvasViewport: React.FC<CanvasViewportProps> = ({
  preview,
  previousPreview,
  multilayerStack,
  mode,
  workSurface,
  materialColor,
  contourLines,
  framed,
  camera,
  onCameraChange,
  showGrid,
  showRulers,
  showDimensions,
  compareMode,
  onToggleGrid,
  onToggleRulers,
  onToggleDimensions,
  onCompareModeChange,
  onFitView,
  pxPerMmCalibrated,
  onSetRealScale,
}) => {
  const containerRef = useRef<HTMLDivElement>(null);
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const [dragging, setDragging] = useState(false);
  const dragStartRef = useRef<{ x: number; y: number; cx: number; cy: number } | null>(null);
  const [splitRatio, setSplitRatio] = useState(0.5);
  const [isFullscreen, setIsFullscreen] = useState(false);

  const renderScene = useCallback(() => {
    const canvas = canvasRef.current;
    const container = containerRef.current;
    if (!canvas || !container) return;

    const rect = container.getBoundingClientRect();
    const dpr = window.devicePixelRatio || 1;
    const w = Math.max(100, Math.floor(rect.width));
    const h = Math.max(100, Math.floor(rect.height));
    if (canvas.width !== Math.floor(w * dpr) || canvas.height !== Math.floor(h * dpr)) {
      canvas.width = Math.floor(w * dpr);
      canvas.height = Math.floor(h * dpr);
    }

    const ctx = canvas.getContext('2d');
    if (!ctx) return;
    ctx.save();
    ctx.scale(dpr, dpr);
    ctx.clearRect(0, 0, w, h);

    // Work surface background
    if (workSurface === 'parchment') {
      ctx.fillStyle = '#f5f0e6';
      ctx.fillRect(0, 0, w, h);
    } else if (workSurface === 'dark') {
      ctx.fillStyle = '#141519';
      ctx.fillRect(0, 0, w, h);
    }

    const drawSingle = (
      data: PreviewData,
      vpX: number,
      vpW: number,
      cam: CameraState,
      clipRegion?: { x: number; y: number; w: number; h: number }
    ) => {
      ctx.save();
      if (clipRegion) {
        ctx.beginPath();
        ctx.rect(clipRegion.x, clipRegion.y, clipRegion.w, clipRegion.h);
        ctx.clip();
      }

      const originX = vpX + vpW / 2 - cam.cx * cam.zoom;
      const originY = h / 2 - cam.cy * cam.zoom;

      // Optional 10mm / 50mm grid
      if (showGrid) {
        const stepMm = cam.zoom < 1.2 ? 50 : 10;
        const startX = Math.floor((-originX) / (stepMm * cam.zoom)) * stepMm;
        const endX = Math.ceil((vpW - originX) / (stepMm * cam.zoom)) * stepMm;
        const startY = Math.floor((-originY) / (stepMm * cam.zoom)) * stepMm;
        const endY = Math.ceil((h - originY) / (stepMm * cam.zoom)) * stepMm;

        ctx.strokeStyle = workSurface === 'dark' ? 'rgba(255,255,255,0.06)' : 'rgba(24,25,29,0.08)';
        ctx.lineWidth = 1;
        ctx.beginPath();
        for (let x = startX; x <= endX; x += stepMm) {
          const sx = originX + x * cam.zoom;
          ctx.moveTo(sx, 0);
          ctx.lineTo(sx, h);
        }
        for (let y = startY; y <= endY; y += stepMm) {
          const sy = originY + y * cam.zoom;
          ctx.moveTo(vpX, sy);
          ctx.lineTo(vpX + vpW, sy);
        }
        ctx.stroke();
      }

      ctx.save();
      ctx.translate(originX, originY);
      ctx.scale(cam.zoom, cam.zoom);

      if (mode === 'layers' && multilayerStack && multilayerStack.layers.length > 0) {
        // Draw bottom-to-top with subtle shadow depth
        const layersBottomUp = [...multilayerStack.layers].reverse();
        for (const layer of layersBottomUp) {
          if (!layer.visible) continue;
          ctx.save();
          ctx.shadowColor = 'rgba(0,0,0,0.32)';
          ctx.shadowBlur = 4 / cam.zoom;
          ctx.shadowOffsetX = 1.2 / cam.zoom;
          ctx.shadowOffsetY = 1.6 / cam.zoom;
          drawContoursPath(ctx, layer.contours);
          ctx.fillStyle = layer.color;
          ctx.fill('evenodd');
          // A fine edge keeps pale sheets visible on a pale background
          ctx.shadowColor = 'transparent';
          ctx.strokeStyle = 'rgba(40, 25, 12, 0.35)';
          ctx.lineWidth = 0.7 / cam.zoom;
          ctx.stroke();
          ctx.restore();
        }
      } else if (mode === 'contours') {
        // Black hairlines on transparent/clean surface
        strokeOutlines(ctx, data, workSurface === 'dark' ? '#f5f0e6' : '#000000', Math.max(0.6 / cam.zoom, 0.25), contourLines);
      } else if (mode === 'material' && contourLines) {
        strokeOutlines(ctx, data, workSurface === 'dark' ? '#f5f0e6' : '#000000', Math.max(1.4 / cam.zoom, 0.6), true);
      } else if (mode === 'construction') {
        // Material faint + construction centerlines + cut lines
        drawContoursPath(ctx, data.contours);
        ctx.fillStyle = workSurface === 'dark' ? 'rgba(196,122,61,0.18)' : 'rgba(47,36,51,0.14)';
        ctx.fill('evenodd');
        ctx.strokeStyle = workSurface === 'dark' ? 'rgba(255,255,255,0.4)' : 'rgba(0,0,0,0.5)';
        ctx.lineWidth = 0.8 / cam.zoom;
        ctx.stroke();

        // Construction guides
        ctx.strokeStyle = '#c47a3d';
        ctx.lineWidth = 1.1 / cam.zoom;
        ctx.setLineDash([4 / cam.zoom, 3 / cam.zoom]);
        ctx.beginPath();
        for (const line of data.construction_lines) {
          if (line.length < 2) continue;
          ctx.moveTo(line[0][0], line[0][1]);
          for (let i = 1; i < line.length; i++) ctx.lineTo(line[i][0], line[i][1]);
        }
        ctx.stroke();
        ctx.setLineDash([]);
      } else {
        // Material or Structural Checks
        drawContoursPath(ctx, data.contours);
        ctx.fillStyle = materialColor;
        ctx.fill('evenodd');
        if (mode === 'structural') {
          ctx.strokeStyle = 'rgba(255,255,255,0.22)';
          ctx.lineWidth = 0.6 / cam.zoom;
          ctx.stroke();
          // Non-color-only warning markers (diamond/triangle glyphs + labels)
          for (const f of data.validation.findings) {
            if (!f.location_mm) continue;
            const [fx, fy] = f.location_mm;
            const r = 10 / cam.zoom;
            ctx.save();
            ctx.fillStyle = f.severity === 'hard_error' ? '#dc2626' : '#d97706';
            ctx.strokeStyle = '#ffffff';
            ctx.lineWidth = 1.5 / cam.zoom;
            ctx.beginPath();
            ctx.moveTo(fx, fy - r);
            ctx.lineTo(fx + r, fy + r * 0.8);
            ctx.lineTo(fx - r, fy + r * 0.8);
            ctx.closePath();
            ctx.fill();
            ctx.stroke();
            ctx.fillStyle = '#ffffff';
            ctx.font = `bold ${10 / cam.zoom}px monospace`;
            ctx.textAlign = 'center';
            ctx.textBaseline = 'middle';
            ctx.fillText('!', fx, fy + r * 0.15);
            ctx.restore();
          }
        }
      }

      // Dimension annotations overlay (never included in export)
      if (showDimensions && data.envelope.bounding_box_mm) {
        const [minx, miny, maxx, maxy] = cutBounds(data, framed);
        const pad = 14 / cam.zoom;
        ctx.strokeStyle = '#c47a3d';
        ctx.fillStyle = '#c47a3d';
        ctx.lineWidth = 1 / cam.zoom;
        ctx.font = `${11 / cam.zoom}px monospace`;
        ctx.textAlign = 'center';
        // Top width dim line
        ctx.beginPath();
        ctx.moveTo(minx, miny - pad);
        ctx.lineTo(maxx, miny - pad);
        ctx.stroke();
        ctx.fillText(
          `${framed && data.envelope.base_shape === 'circle' ? 'Ø ' : ''}${(maxx - minx).toFixed(1)} mm (${((maxx - minx) / 25.4).toFixed(2)} in)`,
          (minx + maxx) / 2,
          miny - pad - 5 / cam.zoom
        );
        // Right height dim line; a circle or square has one size only
        const oneSize = framed && ['circle', 'square'].includes(data.envelope.base_shape);
        if (!oneSize) {
          ctx.beginPath();
          ctx.moveTo(maxx + pad, miny);
          ctx.lineTo(maxx + pad, maxy);
          ctx.stroke();
          ctx.save();
          ctx.translate(maxx + pad + 12 / cam.zoom, (miny + maxy) / 2);
          ctx.rotate(Math.PI / 2);
          ctx.fillText(
            `${(maxy - miny).toFixed(1)} mm (${((maxy - miny) / 25.4).toFixed(2)} in)`,
            0,
            0
          );
          ctx.restore();
        }
      }

      ctx.restore();
      ctx.restore();
    };

    if (preview) {
      if (compareMode === 'side_by_side' && previousPreview) {
        const halfW = w / 2;
        drawSingle(previousPreview, 0, halfW, camera, { x: 0, y: 0, w: halfW, h });
        drawSingle(preview, halfW, halfW, camera, { x: halfW, y: 0, w: halfW, h });
        ctx.strokeStyle = '#c47a3d';
        ctx.lineWidth = 2;
        ctx.beginPath();
        ctx.moveTo(halfW, 0);
        ctx.lineTo(halfW, h);
        ctx.stroke();
      } else if (compareMode === 'split' && previousPreview) {
        const sx = Math.floor(w * splitRatio);
        drawSingle(previousPreview, 0, w, camera, { x: 0, y: 0, w: sx, h });
        drawSingle(preview, 0, w, camera, { x: sx, y: 0, w: w - sx, h });
        ctx.strokeStyle = '#c47a3d';
        ctx.lineWidth = 2;
        ctx.beginPath();
        ctx.moveTo(sx, 0);
        ctx.lineTo(sx, h);
        ctx.stroke();
      } else {
        drawSingle(preview, 0, w, camera);
      }
    }

    // Rulers overlay
    if (showRulers) {
      const originX = w / 2 - camera.cx * camera.zoom;
      const originY = h / 2 - camera.cy * camera.zoom;
      ctx.fillStyle = 'rgba(22, 23, 27, 0.85)';
      ctx.fillRect(0, 0, w, 20);
      ctx.fillRect(0, 20, 22, h - 20);
      ctx.strokeStyle = '#525766';
      ctx.fillStyle = '#9a968e';
      ctx.font = '9px monospace';
      const step = camera.zoom < 1.0 ? 50 : 25;
      const xStart = Math.floor((-originX) / (step * camera.zoom)) * step;
      const xEnd = Math.ceil((w - originX) / (step * camera.zoom)) * step;
      for (let x = xStart; x <= xEnd; x += step) {
        const sx = originX + x * camera.zoom;
        if (sx < 22) continue;
        ctx.beginPath();
        ctx.moveTo(sx, 14);
        ctx.lineTo(sx, 20);
        ctx.stroke();
        ctx.fillText(String(x), sx + 2, 11);
      }
      const yStart = Math.floor((-originY) / (step * camera.zoom)) * step;
      const yEnd = Math.ceil((h - originY) / (step * camera.zoom)) * step;
      for (let y = yStart; y <= yEnd; y += step) {
        const sy = originY + y * camera.zoom;
        if (sy < 22) continue;
        ctx.beginPath();
        ctx.moveTo(16, sy);
        ctx.lineTo(22, sy);
        ctx.stroke();
        ctx.fillText(String(y), 2, sy + 3);
      }
    }

    ctx.restore();
  }, [preview, previousPreview, multilayerStack, mode, workSurface, materialColor, contourLines, framed, camera, showGrid, showRulers, showDimensions, compareMode, splitRatio]);

  useEffect(() => {
    renderScene();
  }, [renderScene]);

  useEffect(() => {
    const obs = new ResizeObserver(() => renderScene());
    if (containerRef.current) obs.observe(containerRef.current);
    return () => obs.disconnect();
  }, [renderScene]);

  const handleWheel = (e: React.WheelEvent) => {
    e.preventDefault();
    const rect = containerRef.current?.getBoundingClientRect();
    if (!rect) return;
    const mx = e.clientX - rect.left;
    const my = e.clientY - rect.top;
    const factor = e.deltaY < 0 ? 1.12 : 1 / 1.12;
    const nextZoom = Math.min(25, Math.max(0.15, camera.zoom * factor));
    // Cursor-centered zoom: keep world point under cursor fixed
    const wx = (mx - rect.width / 2) / camera.zoom + camera.cx;
    const wy = (my - rect.height / 2) / camera.zoom + camera.cy;
    const nextCx = wx - (mx - rect.width / 2) / nextZoom;
    const nextCy = wy - (my - rect.height / 2) / nextZoom;
    onCameraChange({ cx: nextCx, cy: nextCy, zoom: nextZoom });
  };

  const handleMouseDown = (e: React.MouseEvent) => {
    if (e.button !== 0) return;
    setDragging(true);
    dragStartRef.current = { x: e.clientX, y: e.clientY, cx: camera.cx, cy: camera.cy };
  };

  const handleMouseMove = (e: React.MouseEvent) => {
    if (!dragging || !dragStartRef.current) return;
    const dx = (e.clientX - dragStartRef.current.x) / camera.zoom;
    const dy = (e.clientY - dragStartRef.current.y) / camera.zoom;
    onCameraChange({
      cx: dragStartRef.current.cx - dx,
      cy: dragStartRef.current.cy - dy,
      zoom: camera.zoom,
    });
  };

  const handleMouseUp = () => {
    setDragging(false);
    dragStartRef.current = null;
  };

  const toggleFullscreen = () => {
    if (!document.fullscreenElement) {
      containerRef.current?.requestFullscreen?.().catch(() => {});
      setIsFullscreen(true);
    } else {
      document.exitFullscreen?.().catch(() => {});
      setIsFullscreen(false);
    }
  };

  return (
    <div
      ref={containerRef}
      className={`relative h-full w-full overflow-hidden select-none ${
        workSurface === 'checkerboard' ? 'bg-checkerboard' : ''
      } ${dragging ? 'cursor-grabbing' : 'cursor-grab'}`}
      onWheel={handleWheel}
      onMouseDown={handleMouseDown}
      onMouseMove={handleMouseMove}
      onMouseUp={handleMouseUp}
      onMouseLeave={handleMouseUp}
    >
      <canvas ref={canvasRef} className="block h-full w-full" aria-label="Mandala design canvas" />

      {/* Floating canvas toolbar */}
      <div className="pointer-events-auto absolute bottom-3 right-3 flex items-center gap-1 rounded-md border border-studio-border bg-studio-panel/90 px-1.5 py-1 shadow-lg backdrop-blur">
        <button type="button" onClick={() => onCameraChange({ ...camera, zoom: Math.min(25, camera.zoom * 1.2) })} title="Zoom in (+)" className="rounded p-1 text-studio-muted hover:bg-white/10 hover:text-studio-ink">
          <ZoomIn className="h-3.5 w-3.5" />
        </button>
        <button type="button" onClick={() => onCameraChange({ ...camera, zoom: Math.max(0.15, camera.zoom / 1.2) })} title="Zoom out (-)" className="rounded p-1 text-studio-muted hover:bg-white/10 hover:text-studio-ink">
          <ZoomOut className="h-3.5 w-3.5" />
        </button>
        <button type="button" onClick={onFitView} title="Fit to viewport (F)" className="rounded p-1 text-studio-muted hover:bg-white/10 hover:text-studio-ink">
          <Crosshair className="h-3.5 w-3.5" />
        </button>
        <button
          type="button"
          onClick={onSetRealScale}
          title={pxPerMmCalibrated ? '1:1 Real physical scale' : 'Calibrate 1:1 physical screen scale'}
          className="rounded px-1.5 py-0.5 font-mono text-[10px] text-studio-muted hover:bg-white/10 hover:text-studio-ink"
        >
          1:1
        </button>
        <div className="mx-0.5 h-3.5 w-px bg-studio-border" />
        <button type="button" onClick={onToggleGrid} title="Toggle grid" className={`rounded p-1 ${showGrid ? 'bg-studio-accent/25 text-studio-accent' : 'text-studio-muted hover:bg-white/10'}`}>
          <Grid className="h-3.5 w-3.5" />
        </button>
        <button type="button" onClick={onToggleRulers} title="Toggle rulers" className={`rounded p-1 ${showRulers ? 'bg-studio-accent/25 text-studio-accent' : 'text-studio-muted hover:bg-white/10'}`}>
          <Ruler className="h-3.5 w-3.5" />
        </button>
        <button type="button" onClick={onToggleDimensions} title="Toggle physical dimensions" className={`rounded px-1.5 py-0.5 font-mono text-[10px] ${showDimensions ? 'bg-studio-accent/25 text-studio-accent' : 'text-studio-muted hover:bg-white/10'}`}>
          DIM
        </button>
        <div className="mx-0.5 h-3.5 w-px bg-studio-border" />
        <button
          type="button"
          onClick={() => onCompareModeChange(compareMode === 'split' ? 'none' : 'split')}
          title="Before / After split comparison"
          className={`rounded p-1 ${compareMode === 'split' ? 'bg-studio-accent/25 text-studio-accent' : 'text-studio-muted hover:bg-white/10'}`}
        >
          <SplitSquareHorizontal className="h-3.5 w-3.5" />
        </button>
        <button
          type="button"
          onClick={() => onCompareModeChange(compareMode === 'side_by_side' ? 'none' : 'side_by_side')}
          title="Side-by-side comparison"
          className={`rounded p-1 ${compareMode === 'side_by_side' ? 'bg-studio-accent/25 text-studio-accent' : 'text-studio-muted hover:bg-white/10'}`}
        >
          <Columns className="h-3.5 w-3.5" />
        </button>
        <button type="button" onClick={toggleFullscreen} title="Toggle fullscreen" className="rounded p-1 text-studio-muted hover:bg-white/10 hover:text-studio-ink">
          {isFullscreen ? <Minimize2 className="h-3.5 w-3.5" /> : <Maximize2 className="h-3.5 w-3.5" />}
        </button>
      </div>

      {/* Split comparison slider */}
      {compareMode === 'split' && previousPreview && (
        <div className="pointer-events-auto absolute bottom-3 left-1/2 -translate-x-1/2 flex items-center gap-2 rounded border border-studio-border bg-studio-panel/90 px-3 py-1 text-xs shadow-lg">
          <span className="text-studio-muted">Before</span>
          <input
            type="range"
            min={0.05}
            max={0.95}
            step={0.01}
            value={splitRatio}
            onChange={(e) => setSplitRatio(Number(e.target.value))}
            className="w-36 accent-studio-accent"
          />
          <span className="text-studio-ink">After</span>
        </div>
      )}
    </div>
  );
};
