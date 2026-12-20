import React, { useCallback, useMemo, useState } from 'react';
import { ChevronDown, ChevronRight, Lock, RotateCcw, Search, Star, Unlock } from 'lucide-react';
import type { CapabilitiesResponse, DesignRecipe, ParameterSpec } from '../types';
import { NumericControl } from './NumericControl';
import { sizeMeasures } from '../utils/size';
import { SearchableCombobox, type ComboboxOption } from './SearchableCombobox';

interface InspectorPanelProps {
  capabilities: CapabilitiesResponse;
  recipe: DesignRecipe;
  /** Settings the current drawing depends on; null until it is known. */
  usedParameters: string[] | null;
  /** Remarks of the engine on single settings of the current drawing. */
  parameterNotes?: Record<string, string>;
  displayUnit: 'mm' | 'in';
  onDisplayUnitChange: (u: 'mm' | 'in') => void;
  onDraftParam: (key: string, val: number | string) => void;
  onCommitParam: (key: string, val: number | string) => void;
  onToggleLock: (key: string) => void;
  onResetParam: (key: string) => void;
  onResetFamily: (family: string) => void;
  onResetAll: () => void;
  onEnvelopeOptionChange: (key: string, val: string) => void;
  onContourLinesChange: (on: boolean) => void;
}

// Controls that only shape the outer frame
const FRAME_ONLY = new Set([
  'frame.treatment',
  'frame.band_count',
  'frame.spacing_mm',
  'frame.border_ornament',
  'frame.corner_treatment',
  'interconnect.bridge_count',
]);

// Follows from width and height, so the drawing never reads it
const NOT_DRAWN = new Set(['global.aspect_ratio']);

const NEEDS: Record<string, string> = { 'motif.secondary': 'Choose a secondary construction first.' };

function getDisabledReason(spec: ParameterSpec, params: Record<string, number | string>, framed: boolean): string | null {
  if (!framed && FRAME_ONLY.has(spec.key)) return 'Not used without the outer shape.';
  for (const dep of spec.dependencies) {
    if (dep.includes('!=')) {
      const [k, unwanted] = dep.split('!=');
      if (String(params[k]) === unwanted) return NEEDS[k] ?? `Only active when ${k.split('.')[1].replace(/_/g, ' ')} is set.`;
    } else if (dep.includes('==')) {
      const [k, expected] = dep.split('==');
      if (String(params[k]) !== expected) {
        return `Only active when ${k.split('.')[1].replace(/_/g, ' ')} is "${expected}".`;
      }
    } else if (dep.includes('>')) {
      const [k, threshold] = dep.split('>');
      if (Number(params[k]) <= Number(threshold)) {
        return `Requires ${k.split('.')[1].replace(/_/g, ' ')} > ${threshold}.`;
      }
    }
  }
  return null;
}

export const InspectorPanel: React.FC<InspectorPanelProps> = ({
  capabilities,
  recipe,
  usedParameters,
  parameterNotes,
  displayUnit,
  onDisplayUnitChange,
  onDraftParam,
  onCommitParam,
  onToggleLock,
  onResetParam,
  onResetFamily,
  onResetAll,
  onEnvelopeOptionChange,
  onContourLinesChange,
}) => {
  const [viewMode, setViewMode] = useState<'essentials' | 'advanced'>('essentials');
  const [query, setQuery] = useState('');
  const [pinnedKeys, setPinnedKeys] = useState<string[]>([
    'global.base_shape',
    'global.width_mm',
    'global.height_mm',
    'motif.primary',
    'symmetry.order',
    'recursion.max_depth',
    'frame.material_width_mm',
  ]);
  const [openFamilies, setOpenFamilies] = useState<Record<string, boolean>>({
    global_geometry: true,
    symmetry: true,
    motif_geometry: true,
    fractal_recursion: true,
    borders_framing: true,
  });

  const constructionMap = useMemo(() => {
    const m: Record<string, { name: string; tier: string; group: string }> = {};
    for (const c of capabilities.constructions) {
      m[c.id] = { name: c.name, tier: c.tier, group: c.group };
    }
    return m;
  }, [capabilities.constructions]);

  const togglePin = (key: string) => {
    setPinnedKeys((prev) => (prev.includes(key) ? prev.filter((k) => k !== key) : [...prev, key]));
  };

  const shape = String(recipe.parameters['global.base_shape']);
  const measures = useMemo(
    () => sizeMeasures(shape, String(recipe.envelope_options.polygon_orientation ?? 'flat_top')),
    [shape, recipe.envelope_options.polygon_orientation]
  );
  const [measureId, setMeasureId] = useState('');
  const measure = measures.find((m) => m.id === measureId) ?? measures[0];

  // Only a rectangle has a height and a ratio of its own
  const isShown = useCallback(
    (key: string) => shape === 'rectangle' || (key !== 'global.height_mm' && key !== 'global.aspect_ratio'),
    [shape]
  );

  const filteredParams = useMemo(() => {
    const q = query.trim().toLowerCase();
    return capabilities.registry.parameters.filter((spec) => {
      if (!isShown(spec.key)) return false;
      if (q) {
        return (
          (spec.key === 'global.width_mm' && ['size', ...measures.map((m) => m.label.toLowerCase())].some((l) => l.includes(q))) ||
          spec.label.toLowerCase().includes(q) ||
          spec.key.toLowerCase().includes(q) ||
          spec.help.toLowerCase().includes(q)
        );
      }
      if (viewMode === 'essentials') return spec.essential;
      return true;
    });
  }, [capabilities.registry.parameters, query, viewMode, isShown, measures]);

  const grouped = useMemo(() => {
    const map: Record<string, ParameterSpec[]> = {};
    for (const fam of capabilities.registry.family_order) map[fam] = [];
    for (const p of filteredParams) {
      if (!map[p.family]) map[p.family] = [];
      map[p.family].push(p);
    }
    return map;
  }, [filteredParams, capabilities.registry.family_order]);

  const framed = recipe.envelope_options.outer_shape !== 'off';

  const renderControl = (spec: ParameterSpec, inPinned = false) => {
    const idPrefix = inPinned ? 'pinned-' : '';
    const comboId = `${idPrefix}combo-${spec.key}`;
    const val = recipe.parameters[spec.key] ?? spec.default;
    const locked = Boolean(recipe.locks[spec.key]);
    const pinned = pinnedKeys.includes(spec.key);
    const disabledReason = getDisabledReason(spec, recipe.parameters, framed);
    const note =
      parameterNotes?.[spec.key] ??
      (usedParameters && !usedParameters.includes(spec.key) && !NOT_DRAWN.has(spec.key) ? 'No effect on this design.' : null);

    if (spec.type === 'enum') {
      // The uploaded motif can only be drawn by a design that carries one
      const choices = spec.options.filter((opt) => opt !== 'uploaded_motif' || Boolean(recipe.algorithm_coefficients?.uploaded));
      const options: ComboboxOption[] = choices.map((opt) => {
        if (spec.key === 'motif.primary' || spec.key === 'motif.secondary') {
          const info = constructionMap[opt];
          return {
            value: opt,
            label: info ? info.name : opt.replace(/_/g, ' '),
            sublabel: info ? info.group.replace(/_/g, ' ') : undefined,
            badge: info ? info.tier : undefined,
          };
        }
        return { value: opt, label: opt.replace(/_/g, ' ') };
      });

      return (
        <div
          key={`${idPrefix}${spec.key}`}
          className={`space-y-1 rounded border px-2 py-1.5 ${
            disabledReason || locked ? 'border-studio-border/40 bg-studio-bg/30 opacity-75' : 'border-studio-border/60 bg-studio-bg/50'
          }`}
        >
          <div className="flex items-center justify-between gap-1">
            <label htmlFor={comboId} title={spec.help} className="truncate text-[11px] font-medium text-studio-ink">
              {spec.label}
            </label>
            <div className="flex shrink-0 items-center gap-0.5">
              <button type="button" onClick={() => togglePin(spec.key)} title={pinned ? 'Unpin' : 'Pin'} className={`rounded p-0.5 hover:bg-white/10 ${pinned ? 'text-studio-accent' : 'text-studio-muted/60'}`}>
                <Star className="h-3 w-3" fill={pinned ? 'currentColor' : 'none'} />
              </button>
              <button type="button" onClick={() => onToggleLock(spec.key)} title={locked ? 'Unlock' : 'Lock'} className={`rounded p-0.5 hover:bg-white/10 ${locked ? 'text-amber-400' : 'text-studio-muted/60'}`}>
                {locked ? <Lock className="h-3 w-3" /> : <Unlock className="h-3 w-3" />}
              </button>
              <button type="button" disabled={locked || Boolean(disabledReason)} onClick={() => onResetParam(spec.key)} title="Reset" className="rounded p-0.5 text-studio-muted/60 hover:bg-white/10 disabled:opacity-30">
                <RotateCcw className="h-3 w-3" />
              </button>
            </div>
          </div>
          <SearchableCombobox
            id={comboId}
            label={spec.label}
            value={String(val)}
            options={options}
            disabled={locked || Boolean(disabledReason)}
            onChange={(next) => onCommitParam(spec.key, next)}
          />
          {(disabledReason ?? note) && !locked && <div className="text-[10px] text-studio-muted italic">{disabledReason ?? note}</div>}
        </div>
      );
    }

    if (spec.key === 'global.width_mm') {
      const { factor, label } = measure;
      const toWidth = (v: number) => Math.round((v / factor) * 10000) / 10000;
      return (
        <NumericControl
          key={`${idPrefix}${spec.key}`}
          idPrefix={idPrefix}
          spec={{
            ...spec,
            label,
            help: `${label} of the outer shape.`,
            min: Math.ceil((spec.min ?? 0) * factor),
            max: Math.floor((spec.max ?? 0) * factor),
            default: Math.round(Number(spec.default) * factor * 100) / 100,
          }}
          value={Number(val) * factor}
          locked={locked}
          editableWhenLocked
          labelContent={
            measures.length > 1 ? (
              <div className="flex min-w-0 gap-0.5" role="group" aria-label="Measure">
                {measures.map((m) => (
                  <button
                    key={m.id}
                    type="button"
                    aria-pressed={m.id === measure.id}
                    onClick={() => setMeasureId(m.id)}
                    className={`rounded px-1 py-0.5 text-[10px] font-medium ${
                      m.id === measure.id ? 'bg-studio-accent/20 text-studio-ink' : 'text-studio-muted hover:text-studio-ink'
                    }`}
                  >
                    {m.label}
                  </button>
                ))}
              </div>
            ) : undefined
          }
          pinned={pinned}
          disabledReason={null}
          displayUnit={displayUnit}
          onDraftChange={(v) => onDraftParam(spec.key, toWidth(v))}
          onCommitChange={(v) => onCommitParam(spec.key, toWidth(v))}
          onToggleLock={() => onToggleLock(spec.key)}
          onTogglePin={() => togglePin(spec.key)}
          onReset={() => onResetParam(spec.key)}
        />
      );
    }

    return (
      <NumericControl
        key={`${idPrefix}${spec.key}`}
        idPrefix={idPrefix}
        editableWhenLocked={spec.key === 'global.height_mm'}
        spec={spec}
        value={Number(val)}
        locked={locked}
        pinned={pinned}
        disabledReason={disabledReason}
        note={note}
        displayUnit={displayUnit}
        onDraftChange={(v) => onDraftParam(spec.key, v)}
        onCommitChange={(v) => onCommitParam(spec.key, v)}
        onToggleLock={() => onToggleLock(spec.key)}
        onTogglePin={() => togglePin(spec.key)}
        onReset={() => onResetParam(spec.key)}
      />
    );
  };

  return (
    <aside className="flex h-full w-full flex-col border-r border-studio-border bg-studio-panel">
      {/* Header controls: Essentials / Advanced + Unit toggle + Reset all */}
      <div className="space-y-2 border-b border-studio-border p-2.5">
        <div className="flex items-center justify-between gap-1.5">
          <div className="flex rounded border border-studio-border bg-studio-bg p-0.5 text-[11px]">
            <button
              type="button"
              onClick={() => setViewMode('essentials')}
              className={`rounded px-2 py-0.5 font-medium transition-colors ${
                viewMode === 'essentials' ? 'bg-studio-accent text-white' : 'text-studio-muted hover:text-studio-ink'
              }`}
            >
              Essentials
            </button>
            <button
              type="button"
              onClick={() => setViewMode('advanced')}
              className={`rounded px-2 py-0.5 font-medium transition-colors ${
                viewMode === 'advanced' ? 'bg-studio-accent text-white' : 'text-studio-muted hover:text-studio-ink'
              }`}
            >
              All 80
            </button>
          </div>

          <div className="flex items-center gap-1">
            <div className="w-20">
              <SearchableCombobox
                id="unit-selector"
                label="Display units"
                value={displayUnit}
                compact
                options={[
                  { value: 'mm', label: 'mm' },
                  { value: 'in', label: 'inches' },
                ]}
                onChange={(v) => onDisplayUnitChange(v as 'mm' | 'in')}
              />
            </div>
            <button
              type="button"
              onClick={onResetAll}
              title="Reset entire design to defaults"
              className="rounded border border-studio-border bg-studio-bg p-1 text-studio-muted hover:border-studio-accent hover:text-studio-ink"
            >
              <RotateCcw className="h-3.5 w-3.5" />
            </button>
          </div>
        </div>

        <div className="relative">
          <Search className="pointer-events-none absolute left-2 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-studio-muted" />
          <input
            type="text"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Search 80 parameters..."
            aria-label="Search parameters"
            className="w-full rounded border border-studio-border bg-studio-bg py-1 pl-7 pr-2 text-xs text-studio-ink placeholder-studio-muted focus:border-studio-accent focus:outline-none"
          />
        </div>

        <div className="space-y-1 pt-0.5 text-xs">
          <label className="flex cursor-pointer items-center gap-2" title="Cut the design along its own edge, without the circle, square, or other shape around it. Nothing else changes.">
            <input
              type="checkbox"
              checked={!framed}
              onChange={(e) => onEnvelopeOptionChange('outer_shape', e.target.checked ? 'off' : 'on')}
              className="h-3.5 w-3.5 accent-studio-accent"
            />
            No outer shape
          </label>
          <label className="flex cursor-pointer items-center gap-2" title="Show outlines instead of filled material. For uploaded bands, the over and under crossings are drawn too and exported as a separate layer to engrave.">
            <input
              type="checkbox"
              checked={recipe.export_profile?.contour_lines === true}
              onChange={(e) => onContourLinesChange(e.target.checked)}
              className="h-3.5 w-3.5 accent-studio-accent"
            />
            Contour lines only
          </label>
        </div>
      </div>

      {/* Scrollable parameter list */}
      <div className="flex-1 overflow-y-auto p-2 space-y-2">
        {/* Pinned favorites */}
        {!query && pinnedKeys.length > 0 && (
          <div className="rounded-md border border-studio-accent/30 bg-studio-accent/5 p-2 space-y-1.5">
            <div className="flex items-center gap-1 text-[10px] font-semibold uppercase tracking-wider text-studio-accent">
              <Star className="h-3 w-3" fill="currentColor" /> Pinned Favorites
            </div>
            {pinnedKeys.map((k) => {
              const spec = capabilities.registry.parameters.find((p) => p.key === k);
              return spec && isShown(k) ? renderControl(spec, true) : null;
            })}
          </div>
        )}

        {/* Ten collapsible families */}
        {capabilities.registry.family_order.map((fam) => {
          const items = grouped[fam] ?? [];
          if (items.length === 0) return null;
          const isOpen = query.length > 0 || Boolean(openFamilies[fam]);
          return (
            <div key={fam} className="rounded-md border border-studio-border/80 bg-studio-bg/20">
              <div className="flex items-center justify-between px-2 py-1.5">
                <button
                  type="button"
                  onClick={() => setOpenFamilies((prev) => ({ ...prev, [fam]: !prev[fam] }))}
                  className="flex flex-1 items-center gap-1.5 text-left text-xs font-semibold text-studio-ink hover:text-studio-accent"
                >
                  {isOpen ? <ChevronDown className="h-3.5 w-3.5 text-studio-muted" /> : <ChevronRight className="h-3.5 w-3.5 text-studio-muted" />}
                  <span>{capabilities.registry.family_labels[fam]}</span>
                  <span className="ml-auto font-mono text-[10px] text-studio-muted">{items.length}</span>
                </button>
                <button
                  type="button"
                  onClick={() => onResetFamily(fam)}
                  title={`Reset ${capabilities.registry.family_labels[fam]}`}
                  className="ml-1.5 rounded p-0.5 text-studio-muted/60 hover:bg-white/10 hover:text-studio-ink"
                >
                  <RotateCcw className="h-3 w-3" />
                </button>
              </div>
              {isOpen && <div className="space-y-1.5 px-2 pb-2">{items.map((spec) => renderControl(spec, false))}</div>}
            </div>
          );
        })}

        {/* Supplemental envelope options (outside the 80 first-class controls) */}
        <div className="rounded-md border border-studio-border/60 bg-studio-bg/20 p-2 space-y-1.5">
          <div className="text-[10px] font-semibold uppercase tracking-wider text-studio-muted">
            Envelope & Layout Options (Supplemental)
          </div>
          {capabilities.registry.supplemental_registries.envelope_options.filter((opt) => opt.key !== 'outer_shape' && !opt.unused).map((opt) => (
            <div key={opt.key} className="space-y-1">
              <label className="text-[11px] text-studio-muted">{opt.label}</label>
              <SearchableCombobox
                id={`env-${opt.key}`}
                label={opt.label}
                value={String(recipe.envelope_options[opt.key] ?? opt.default)}
                compact
                options={(opt.options ?? []).map((v) => ({ value: v, label: v.replace(/_/g, ' ') }))}
                onChange={(v) => onEnvelopeOptionChange(opt.key, v)}
              />
            </div>
          ))}
        </div>
      </div>
    </aside>
  );
};
