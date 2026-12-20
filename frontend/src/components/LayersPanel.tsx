import React, { useEffect, useState } from 'react';
import { Download, Eye, EyeOff, Loader2 } from 'lucide-react';
import type { DesignRecipe, MultilayerStackData } from '../types';
import { SearchableCombobox } from './SearchableCombobox';

interface LayersPanelProps {
  recipe: DesignRecipe;
  stack: MultilayerStackData | null;
  busy: boolean;
  onChange: (key: string, val: number | string) => void;
  onToggleLayer: (index: number) => void;
  onShowOnly: (index: number | null) => void;
  onExport: () => void;
}

/** Slider that reports its value when it is released; a stack takes a second or two to rebuild. */
function LayerSlider({
  label,
  hint,
  value,
  min,
  max,
  step,
  format,
  onCommit,
}: {
  label: string;
  hint: string;
  value: number;
  min: number;
  max: number;
  step: number;
  format: (v: number) => string;
  onCommit: (v: number) => void;
}) {
  const [shown, setShown] = useState(value);
  useEffect(() => setShown(value), [value]);
  const commit = () => {
    if (shown !== value) onCommit(shown);
  };
  return (
    <label className="block space-y-0.5" title={hint}>
      <span className="flex justify-between text-[11px]">
        <span className="text-studio-ink">{label}</span>
        <span className="font-mono text-studio-ink">{format(shown)}</span>
      </span>
      <input
        type="range"
        min={min}
        max={max}
        step={step}
        value={shown}
        onChange={(e) => setShown(Number(e.target.value))}
        onPointerUp={commit}
        onKeyUp={commit}
        onBlur={commit}
        className="w-full accent-studio-accent"
      />
      <span className="block text-[10px] text-studio-muted">{hint}</span>
    </label>
  );
}

const PALETTES = [
  { value: 'walnut_gradient', label: 'Walnut' },
  { value: 'birch_natural', label: 'Birch' },
  { value: 'slate_indigo', label: 'Slate blue' },
  { value: 'terracotta_warm', label: 'Terracotta' },
  { value: 'forest_teal', label: 'Forest teal' },
];

const HOLES = [
  { value: 'off', label: 'None' },
  { value: 'two_corners', label: 'Two, in opposite corners' },
  { value: 'four_corners', label: 'Four, one per corner' },
  { value: 'frame_tabs', label: 'Two, top and bottom' },
];

export const LayersPanel: React.FC<LayersPanelProps> = ({ recipe, stack, busy, onChange, onToggleLayer, onShowOnly, onExport }) => {
  const ml = recipe.multilayer;
  const count = Number(ml.layer_count) || 1;
  const thickness = Number(ml.thickness_per_layer_mm) || 3.175;
  const layers = stack && stack.layer_count === count ? stack.layers : [];
  const visible = layers.filter((l) => l.visible);
  // Everything behind the first sheet without openings is hidden
  const closed = layers.find((l) => l.validation.opening_count === 0 && l.index < count);
  const solo = layers.length > 1 && visible.length === 1 ? visible[0].index : null;

  return (
    <div className="space-y-4 text-xs">
      <p className="text-[11px] leading-relaxed text-studio-muted">
        Cut the design from several sheets and stack them for depth. Layer 1 is the front. Each layer behind it has
        smaller openings, so you look down into steps.
      </p>

      <div className="space-y-1.5">
        <div className="flex items-baseline justify-between">
          <span className="font-semibold">Number of layers</span>
          {count > 1 && <span className="font-mono text-[11px] text-studio-muted">{(count * thickness).toFixed(1)} mm thick</span>}
        </div>
        <div className="grid grid-cols-6 gap-1" role="group" aria-label="Number of layers">
          {Array.from({ length: 12 }, (_, i) => i + 1).map((n) => (
            <button
              key={n}
              type="button"
              aria-pressed={n === count}
              onClick={() => n !== count && onChange('layer_count', n)}
              className={`rounded border py-1 font-mono ${
                n === count
                  ? 'border-studio-accent bg-studio-accent text-white'
                  : 'border-studio-border bg-studio-bg hover:border-studio-accent'
              }`}
            >
              {n}
            </button>
          ))}
        </div>
      </div>

      {count > 1 && (
        <>
          <LayerSlider
            label="Step width"
            hint="How far each layer shows past the one in front of it."
            value={Number(ml.material_expansion_mm)}
            min={0}
            max={6}
            step={0.1}
            format={(v) => `${v.toFixed(1)} mm`}
            onCommit={(v) => onChange('material_expansion_mm', v)}
          />
          <LayerSlider
            label="Turn each layer"
            hint="Rotates every layer a little more than the one in front."
            value={Number(ml.rotation_increment_deg)}
            min={-45}
            max={45}
            step={0.5}
            format={(v) => `${v}°`}
            onCommit={(v) => onChange('rotation_increment_deg', v)}
          />
          <LayerSlider
            label="Sheet thickness"
            hint="Thickness of the material you cut from."
            value={thickness}
            min={0.5}
            max={12}
            step={0.125}
            format={(v) => `${v.toFixed(3).replace(/\.?0+$/, '')} mm`}
            onCommit={(v) => onChange('thickness_per_layer_mm', v)}
          />

          <label className="flex items-start gap-2">
            <input
              type="checkbox"
              checked={ml.backing_style === 'solid_silhouette'}
              onChange={(e) => onChange('backing_style', e.target.checked ? 'solid_silhouette' : 'open_frame')}
              className="mt-0.5 h-3.5 w-3.5 accent-studio-accent"
            />
            <span>
              Solid back
              <span className="block text-[10px] text-studio-muted">The last layer is a full sheet without openings.</span>
            </span>
          </label>
          <label className={`flex items-start gap-2 ${count < 4 ? 'opacity-50' : ''}`}>
            <input
              type="checkbox"
              disabled={count < 4}
              checked={ml.motif_visibility === 'layer3_circles'}
              onChange={(e) => onChange('motif_visibility', e.target.checked ? 'layer3_circles' : 'progressive')}
              className="mt-0.5 h-3.5 w-3.5 accent-studio-accent"
            />
            <span>
              Accent rings
              <span className="block text-[10px] text-studio-muted">
                Adds two rings on layer 3{count < 4 ? ' (needs 4 layers or more)' : ''}.
              </span>
            </span>
          </label>

          <div className="space-y-1">
            <span className="text-[11px]">Alignment holes (3.2 mm diameter)</span>
            <SearchableCombobox
              id="layers-holes"
              label="Alignment holes"
              value={String(ml.registration_placement)}
              compact
              options={HOLES}
              onChange={(v) => onChange('registration_placement', v)}
            />
            <span className="block text-[10px] text-studio-muted">For 3 mm or 1/8 inch pins that line the sheets up when gluing. Same position on every layer, with solid material around each hole.</span>
          </div>
          <div className="space-y-1">
            <span className="text-[11px]">Preview colours</span>
            <SearchableCombobox
              id="layers-palette"
              label="Preview colours"
              value={String(ml.material_palette)}
              compact
              options={PALETTES}
              onChange={(v) => onChange('material_palette', v)}
            />
          </div>

          <div className="space-y-1.5 border-t border-studio-border pt-3">
            <div className="flex items-center justify-between">
              <span className="font-semibold">Layers, front to back</span>
              {busy ? (
                <span className="flex items-center gap-1 text-[10px] text-studio-muted" role="status">
                  <Loader2 className="h-3 w-3 animate-spin" /> Updating
                </span>
              ) : (
                visible.length < layers.length && (
                  <button type="button" onClick={() => onShowOnly(null)} className="text-[10px] text-studio-accent hover:underline">
                    Show all
                  </button>
                )
              )}
            </div>
            {layers.map((layer) => (
              <div
                key={layer.index}
                className={`flex items-center gap-2 rounded border bg-studio-bg px-2 py-1.5 ${
                  solo === layer.index ? 'border-studio-accent' : 'border-studio-border'
                } ${layer.visible ? '' : 'opacity-50'}`}
              >
                <button
                  type="button"
                  onClick={() => onShowOnly(solo === layer.index ? null : layer.index)}
                  title={solo === layer.index ? 'Show all layers' : 'Show only this layer'}
                  className="flex min-w-0 flex-1 items-center gap-2 text-left"
                >
                  <span className="h-4 w-4 shrink-0 rounded-sm border border-black/30" style={{ backgroundColor: layer.color }} />
                  <span className="min-w-0">
                    <span className="block truncate font-medium">
                      {layer.index === 1 ? '1 · Front' : layer.index === count ? `${layer.index} · Back` : `${layer.index}`}
                    </span>
                    <span className="block font-mono text-[10px] text-studio-muted">
                      {layer.validation.opening_count === 0 ? 'solid sheet' : `${layer.validation.opening_count} openings`}
                      {layer.validation.hard_error_count > 0 && <span className="text-red-400"> · cannot be cut</span>}
                    </span>
                  </span>
                </button>
                <button
                  type="button"
                  onClick={() => onToggleLayer(layer.index)}
                  aria-label={layer.visible ? `Hide layer ${layer.index}` : `Show layer ${layer.index}`}
                  className="rounded p-1 text-studio-muted hover:bg-white/10 hover:text-studio-ink"
                >
                  {layer.visible ? <Eye className="h-3.5 w-3.5" /> : <EyeOff className="h-3.5 w-3.5" />}
                </button>
              </div>
            ))}
            {!busy && closed && (
              <p className="text-[11px] text-amber-500">
                Layer {closed.index} has no openings left, so the layers behind it cannot be seen. Use a smaller step
                width or {closed.index} layers.
              </p>
            )}
            {stack?.stack_warnings.map((w) => (
              <p key={w} className="text-[10px] text-amber-500">
                {w}
              </p>
            ))}
            <button
              type="button"
              onClick={onExport}
              className="flex w-full items-center justify-center gap-1.5 rounded border border-studio-accent bg-studio-accent/15 py-1.5 font-medium text-studio-accent hover:bg-studio-accent hover:text-white"
            >
              <Download className="h-3.5 w-3.5" /> Export all layers (ZIP)
            </button>
            <p className="text-[10px] text-studio-muted">One SVG and one DXF per layer, all in the same position.</p>
          </div>
        </>
      )}
    </div>
  );
};
