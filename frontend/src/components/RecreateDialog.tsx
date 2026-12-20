import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { AlertTriangle, CheckCircle2, ImageUp, Loader2, X } from 'lucide-react';
import { api } from '../api';
import type { StudioSettings } from '../settings';
import { parseNumericInput } from '../utils/units';
import type {
  CapabilitiesResponse,
  ContourPath,
  DesignMatch,
  DesignNames,
  DesignRecipe,
  ReverseEngineerJob,
  ReverseEngineerReadAs,
} from '../types';

interface RecreateDialogProps {
  open: boolean;
  capabilities: CapabilitiesResponse;
  recipe: DesignRecipe;
  displayUnit: 'mm' | 'in';
  settings: StudioSettings;
  onUse: (recipe: DesignRecipe) => void;
  onClose: () => void;
}

const ACCEPT = '.png,.jpg,.jpeg,.webp,.bmp,.gif,.tif,.tiff,.svg,.dxf,.json,.zip,image/*';
const POLL_MS = 600;

const QUALITY: Record<DesignMatch['quality'], { label: string; className: string }> = {
  exact: { label: 'Original parameters', className: 'text-emerald-500' },
  close: { label: 'Close match', className: 'text-emerald-500' },
  similar: { label: 'Similar, not the same', className: 'text-amber-500' },
  copy: { label: 'Copy of your motif', className: 'text-emerald-500' },
  evened: { label: 'Your motif, evened out', className: 'text-emerald-500' },
  loose: { label: 'Loose match', className: 'text-red-400' },
};

function ContourArt({ match, className }: { match: DesignMatch; className?: string }) {
  const [minx, miny, maxx, maxy] = match.preview.envelope.bounding_box_mm;
  const d = useMemo(
    () =>
      match.preview.contours
        .map((c: ContourPath) => `M${c.points.map(([x, y]) => `${x.toFixed(2)},${y.toFixed(2)}`).join(' ')}Z`)
        .join(''),
    [match]
  );
  return (
    <svg viewBox={`${minx} ${miny} ${maxx - minx} ${maxy - miny}`} className={className} role="img" aria-label="Recreated design">
      <path d={d} fillRule="evenodd" fill="#111" />
    </svg>
  );
}

export const RecreateDialog: React.FC<RecreateDialogProps> = ({
  open,
  capabilities,
  recipe,
  displayUnit,
  settings: studioSettings,
  onUse,
  onClose,
}) => {
  const [file, setFile] = useState<File | null>(null);
  const [widthText, setWidthText] = useState('');
  const [readAs, setReadAs] = useState<ReverseEngineerReadAs>('auto');
  const [job, setJob] = useState<ReverseEngineerJob | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [picked, setPicked] = useState(0);
  const [dragging, setDragging] = useState(false);
  const [showAsRead, setShowAsRead] = useState(false);
  // The browser can show most pictures itself; DXF and a few others only exist as the engine read them
  const [picture, setPicture] = useState<{ file: File; url: string; failed?: boolean } | null>(null);
  useEffect(() => {
    if (!file) return;
    const url = URL.createObjectURL(file);
    setPicture({ file, url });
    return () => URL.revokeObjectURL(url);
  }, [file]);
  // Names by version; `typed` holds what the user chose or wrote and always wins
  const [names, setNames] = useState<Record<number, DesignNames | 'loading' | 'failed'>>({});
  const [typed, setTyped] = useState<Record<number, string>>({});
  const inputRef = useRef<HTMLInputElement>(null);
  const closeRef = useRef<HTMLButtonElement>(null);
  const runRef = useRef(0);
  const jobIdRef = useRef<string | null>(null);

  const stop = useCallback(() => {
    runRef.current += 1;
    if (jobIdRef.current) api.cancelReverseEngineer(jobIdRef.current).catch(() => {});
    jobIdRef.current = null;
    setBusy(false);
  }, []);

  const start = async (upload: File) => {
    stop();
    const run = runRef.current;
    let widthMm: number | null = null;
    if (widthText.trim()) {
      widthMm = parseNumericInput(widthText, 'mm', displayUnit).value;
      if (widthMm === null || widthMm < 50 || widthMm > 1200) {
        setFile(upload);
        setJob(null);
        setError('Enter a finished width between 50 and 1200 mm, or leave it empty.');
        return;
      }
    }
    setFile(upload);
    setError(null);
    setJob(null);
    setPicked(0);
    setShowAsRead(false);
    setNames({});
    setTyped({});
    setBusy(true);
    try {
      let current = await api.startReverseEngineer(upload, recipe, widthMm, readAs, studioSettings);
      if (run !== runRef.current) {
        api.cancelReverseEngineer(current.job_id).catch(() => {});
        return;
      }
      jobIdRef.current = current.job_id;
      setJob(current);
      let misses = 0;
      while (current.state === 'queued' || current.state === 'running') {
        await new Promise((resolve) => setTimeout(resolve, POLL_MS));
        if (run !== runRef.current) return;
        try {
          current = await api.getReverseEngineer(current.job_id);
          misses = 0;
        } catch (err) {
          // A phone that slept or a short network gap must not lose a running search
          misses += 1;
          if (misses > 10) throw err;
          continue;
        }
        if (run !== runRef.current) return;
        setJob(current);
      }
      jobIdRef.current = null;
      if (current.state === 'failed') setError(current.error ?? 'The design could not be recreated.');
    } catch (err) {
      if (run === runRef.current) setError(err instanceof Error ? err.message : String(err));
    } finally {
      if (run === runRef.current) setBusy(false);
    }
  };

  const close = useCallback(() => {
    stop();
    onClose();
  }, [stop, onClose]);

  useEffect(() => {
    if (!open) return;
    closeRef.current?.focus();
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') close();
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [open, close]);

  const result = job?.state === 'completed' ? job.result : null;
  const match = result?.matches[picked] ?? null;

  // Every version is named when it is first shown. A Mandala Studio file keeps its own name.
  useEffect(() => {
    if (!match || match.quality === 'exact' || names[picked]) return;
    const run = runRef.current;
    setNames((all) => ({ ...all, [picked]: 'loading' }));
    const store = (found: DesignNames | 'failed') => {
      if (run === runRef.current) setNames((all) => ({ ...all, [picked]: found }));
    };
    api.nameDesign(match.recipe, studioSettings).then(store, () => store('failed'));
  }, [match, picked, names, studioSettings]);

  const original = picture && !picture.failed && !showAsRead ? picture.url : null;
  const found = names[picked];
  const suggestion = typeof found === 'object' ? found : null;
  const name = typed[picked] ?? suggestion?.name ?? match?.recipe.name ?? '';

  const settings = useMemo(() => {
    if (!match) return [];
    return capabilities.registry.parameters
      .filter((spec) => {
        const value = match.recipe.parameters[spec.key];
        if (spec.key.startsWith('mfg.') || spec.key === 'variation.seed' || value === undefined) return false;
        return value !== spec.default || spec.key === 'motif.primary' || spec.key === 'global.base_shape';
      })
      .map((spec) => {
        const value = match.recipe.parameters[spec.key];
        const named =
          spec.key === 'motif.primary' || spec.key === 'motif.secondary'
            ? (capabilities.constructions.find((c) => c.id === value)?.name ?? String(value))
            : String(value).replace(/_/g, ' ');
        const unit = ['mm', 'deg', '%'].includes(spec.units) ? ` ${spec.units}` : '';
        return { key: spec.key, label: spec.label, value: `${named}${typeof value === 'number' ? unit : ''}` };
      });
  }, [match, capabilities]);

  if (!open) return null;

  const measured = match?.measured;
  const copies = result?.matches.filter((m) => m.quality === 'copy').length ?? 0;
  const alerts = match?.preview.validation.findings.filter((f) => f.code !== 'UNCALIBRATED_KERF') ?? [];
  const blocked = match ? !match.preview.validation.export_allowed : false;

  const choose = (files: FileList | null) => {
    if (files && files.length > 0) start(files[0]);
  };

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 p-2 sm:p-4 backdrop-blur-sm"
      role="dialog"
      aria-modal="true"
      aria-label="Recreate an uploaded design"
    >
      <div className="flex max-h-[94vh] w-full max-w-4xl flex-col overflow-hidden rounded-lg border border-studio-border bg-studio-panel text-studio-ink shadow-2xl">
        <div className="flex items-center justify-between border-b border-studio-border px-4 py-3">
          <h2 className="font-display text-base font-semibold">Recreate a design</h2>
          <button
            ref={closeRef}
            type="button"
            onClick={close}
            aria-label="Close"
            className="rounded p-1.5 text-studio-muted hover:bg-white/10 hover:text-studio-ink"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

          <input
            ref={inputRef}
            type="file"
            accept={ACCEPT}
            className="hidden"
            data-testid="recreate-file"
            onChange={(e) => {
              choose(e.target.files);
              e.target.value = '';
            }}
          />
        <div className="flex-1 space-y-4 overflow-y-auto p-4 text-xs">
          {!result && (
            <button
              type="button"
              onClick={() => inputRef.current?.click()}
              onDragOver={(e) => {
                e.preventDefault();
                setDragging(true);
              }}
              onDragLeave={() => setDragging(false)}
              onDrop={(e) => {
                e.preventDefault();
                setDragging(false);
                choose(e.dataTransfer.files);
              }}
              className={`flex w-full flex-col items-center gap-2 rounded-lg border-2 border-dashed px-4 py-8 text-center transition-colors ${
                dragging ? 'border-studio-accent bg-studio-accent/10' : 'border-studio-border bg-studio-bg hover:border-studio-accent'
              }`}
            >
              <ImageUp className="h-7 w-7 text-studio-accent" />
              <span className="text-sm font-medium">{file ? file.name : 'Choose a file or drop it here'}</span>
              <span className="text-studio-muted">PNG, JPG, WebP, SVG, DXF, or a Mandala Studio recipe or ZIP</span>
              {!file && <span className="text-studio-muted">The design is found by itself, also on a wall or a page. A photo taken from a slight angle is straightened.</span>}
            </button>
          )}

          <div className="flex flex-wrap items-end gap-3">
            <label className="flex flex-col gap-1">
              <span className="text-studio-muted">Finished width ({displayUnit})</span>
              <input
                type="text"
                inputMode="decimal"
                value={widthText}
                disabled={busy}
                onChange={(e) => setWidthText(e.target.value)}
                placeholder="Fits laser bed"
                title={`Empty: a picture becomes as large as your laser bed allows (${studioSettings.bedWidthMm} × ${studioSettings.bedHeightMm} mm). An SVG or DXF keeps its own size when it fits.`}
                className="h-8 w-36 rounded border border-studio-border bg-studio-bg px-2 focus:border-studio-accent focus:outline-none disabled:opacity-50"
              />
            </label>
            <label className="flex flex-col gap-1">
              <span className="text-studio-muted">Read as</span>
              <select
                value={readAs}
                disabled={busy}
                onChange={(e) => setReadAs(e.target.value as ReverseEngineerReadAs)}
                className="h-8 rounded border border-studio-border bg-studio-bg px-2 focus:border-studio-accent focus:outline-none disabled:opacity-50"
              >
                <option value="auto">Automatic</option>
                <option value="dark">Dark areas are material</option>
                <option value="light">Light areas are material</option>
                <option value="lines">Thin lines are cuts</option>
              </select>
            </label>
            {file && !busy && (
              <button
                type="button"
                onClick={() => start(file)}
                className="rounded border border-studio-border bg-studio-bg px-3 py-1.5 font-medium hover:border-studio-accent"
              >
                Run again
              </button>
            )}
            {result && (
              <button
                type="button"
                onClick={() => inputRef.current?.click()}
                className="rounded border border-studio-border bg-studio-bg px-3 py-1.5 font-medium hover:border-studio-accent"
              >
                Choose another file
              </button>
            )}
          </div>

          {busy && (
            <div className="space-y-2 rounded border border-studio-border bg-studio-bg p-3" role="status" aria-live="polite">
              <div className="flex items-center justify-between gap-3">
                <span className="flex items-center gap-2">
                  <Loader2 className="h-4 w-4 animate-spin text-studio-accent" />
                  {job ? job.stage : 'Reading the file'}
                </span>
                <button type="button" onClick={stop} className="rounded border border-studio-border px-2 py-1 hover:border-studio-accent">
                  Cancel
                </button>
              </div>
              <div className="h-1.5 overflow-hidden rounded bg-studio-elevated">
                <div
                  className="h-full bg-studio-accent transition-all duration-500"
                  style={{ width: `${Math.round((job?.progress ?? 0.02) * 100)}%` }}
                />
              </div>
              <p className="text-studio-muted">This usually takes 20 to 75 seconds.</p>
            </div>
          )}

          {error && (
            <div className="flex items-start gap-2 rounded border border-red-800 bg-red-950/90 p-3 text-red-200" role="alert">
              <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" />
              <span>{error}</span>
            </div>
          )}

          {result && match && (
            <>
              <div className="flex flex-wrap items-baseline gap-x-3 gap-y-1" data-testid="recreate-quality">
                <span className={`text-sm font-semibold ${QUALITY[match.quality].className}`}>{QUALITY[match.quality].label}</span>
                {match.quality !== 'exact' && match.quality !== 'evened' && (
                  <span title="Agreement of material and openings inside the frame: 0% is chance, 100% is identical.">
                    {Math.round(match.score * 100)}% agreement
                  </span>
                )}
                {match.quality !== 'copy' && match.quality !== 'evened' && (
                  <span className="text-studio-muted">
                    {capabilities.constructions.find((c) => c.id === match.construction)?.name ?? match.construction}
                  </span>
                )}
              </div>

              <div className={`grid gap-3 ${match.cleaned_image ? 'grid-cols-2' : 'grid-cols-1'}`}>
                {match.cleaned_image && (
                  <figure className="space-y-1">
                    <div className="flex aspect-square items-center justify-center rounded border border-studio-border bg-white p-2">
                      {original ? (
                        <img
                          src={original}
                          alt="The picture you uploaded"
                          className="max-h-full max-w-full"
                          onError={() => setPicture((p) => p && { ...p, failed: true })}
                        />
                      ) : (
                        <img src={match.cleaned_image} alt="Uploaded design as it was read" className="max-h-full max-w-full" />
                      )}
                    </div>
                    <figcaption className="text-center text-studio-muted">
                      {original ? 'Your picture' : 'Your picture, as read'}
                      {picture && !picture.failed && (
                        <button
                          type="button"
                          onClick={() => setShowAsRead((v) => !v)}
                          className="ml-2 underline hover:text-studio-ink"
                        >
                          {original ? 'Show as read' : 'Show original'}
                        </button>
                      )}
                    </figcaption>
                  </figure>
                )}
                <figure className="space-y-1">
                  <div
                    className={`flex items-center justify-center rounded border border-studio-border bg-white p-2 ${
                      match.cleaned_image ? 'aspect-square' : 'mx-auto h-80 w-80 max-w-full'
                    }`}
                  >
                    <ContourArt match={match} className="h-full w-full" />
                  </div>
                  <figcaption className="text-center text-studio-muted">Recreated</figcaption>
                </figure>
              </div>

              <div className="space-y-2 rounded border border-studio-border bg-studio-bg p-3">
                <label className="flex flex-col gap-1">
                  <span className="flex items-center gap-1.5 text-studio-muted">
                    Name
                    {found === 'loading' && (
                      <span className="flex items-center gap-1" role="status">
                        <Loader2 className="h-3 w-3 animate-spin text-studio-accent" /> Looking at the geometry
                      </span>
                    )}
                  </span>
                  <input
                    type="text"
                    value={name}
                    maxLength={80}
                    data-testid="recreate-name"
                    onChange={(e) => setTyped((all) => ({ ...all, [picked]: e.target.value }))}
                    className="h-8 w-full rounded border border-studio-border bg-studio-panel px-2 text-sm font-medium focus:border-studio-accent focus:outline-none"
                  />
                </label>
                {suggestion && (
                  <>
                    <div className="flex flex-wrap gap-1.5">
                      {[suggestion.name, ...suggestion.alternatives].map((option) => (
                        <button
                          key={option}
                          type="button"
                          aria-pressed={option === name}
                          onClick={() => setTyped((all) => ({ ...all, [picked]: option }))}
                          className="rounded border border-studio-border bg-studio-panel px-2 py-1 hover:border-studio-accent aria-pressed:border-studio-accent aria-pressed:bg-studio-accent/15"
                        >
                          {option}
                        </button>
                      ))}
                    </div>
                    {suggestion.rationale && name === suggestion.name && <p>{suggestion.rationale}</p>}
                    {suggestion.classification && <p className="text-studio-muted">{suggestion.classification}</p>}
                    <p className="text-studio-muted">
                      {suggestion.source === 'model'
                        ? `Suggested by ${suggestion.model_name}.`
                        : `Built from the measured geometry. ${suggestion.note ?? ''}`}
                    </p>
                  </>
                )}
              </div>

              {result.matches.length > 1 && (
                <div className="space-y-1.5">
                  <div className="text-studio-muted">Choose a version</div>
                  <div className="flex flex-wrap gap-2">
                    {result.matches.map((m, i) => (
                      <button
                        key={`${m.construction}-${i}`}
                        type="button"
                        aria-pressed={i === picked}
                        onClick={() => setPicked(i)}
                        className={`w-28 rounded border p-1.5 text-left ${
                          i === picked ? 'border-studio-accent bg-studio-accent/15' : 'border-studio-border bg-studio-bg hover:border-studio-accent'
                        }`}
                      >
                        <div className="rounded bg-white p-1">
                          <ContourArt match={m} className="aspect-square w-full" />
                        </div>
                        <div className="mt-1 text-center font-medium">{m.quality === 'evened' ? 'Regular' : `${Math.round(m.score * 100)}%`}</div>
                        <div className="truncate text-center text-[10px] text-studio-muted">
                          {m.quality === 'evened'
                            ? 'Evened out'
                            : m.quality === 'copy'
                            ? copies > 1
                              ? m.measured?.read_as === 'lines'
                                ? 'Filled ribbons'
                                : 'Lines as drawn'
                              : 'Your motif'
                            : (capabilities.constructions.find((c) => c.id === m.construction)?.name ?? m.construction)}
                        </div>
                      </button>
                    ))}
                  </div>
                </div>
              )}

              {(match.notes.length > 0 || alerts.length > 0) && (
                <ul className="list-disc space-y-1 pl-4">
                  {match.notes.map((note) => (
                    <li key={note}>{note}</li>
                  ))}
                  {alerts.length > 0 && (
                    <li>
                      {blocked
                        ? 'This design cannot be exported yet because of cutting problems.'
                        : `This design has ${alerts.length} cutting alert${alerts.length === 1 ? '' : 's'}.`}{' '}
                      Use AI Fix Alerts after opening it.
                    </li>
                  )}
                </ul>
              )}

              {measured && (
                <dl className="grid grid-cols-2 gap-x-4 gap-y-1 rounded border border-studio-border bg-studio-bg p-3 sm:grid-cols-4">
                  {(
                    [
                      ['Panel', measured.base_shape],
                      ['Size', measured.base_shape === 'circle' ? `Ø ${measured.width_mm} mm` : `${measured.width_mm} × ${measured.height_mm} mm`],
                      ['Repeats', measured.symmetry_order > 1 ? `${measured.symmetry_order} around the centre` : 'None found'],
                      ['Rib width', `${measured.rib_width_mm} mm`],
                    ] as [string, string][]
                  ).map(([label, value]) => (
                    <div key={label}>
                      <dt className="text-studio-muted">{label}</dt>
                      <dd className="font-medium first-letter:uppercase">{value}</dd>
                    </div>
                  ))}
                </dl>
              )}

              <details className="rounded border border-studio-border bg-studio-bg p-3">
                <summary className="cursor-pointer font-medium">Parameters that were set ({settings.length})</summary>
                <dl className="mt-2 grid gap-x-6 gap-y-1 sm:grid-cols-2">
                  {settings.map((row) => (
                    <div key={row.key} className="flex justify-between gap-3 border-b border-studio-border/50 py-0.5">
                      <dt className="text-studio-muted">{row.label}</dt>
                      <dd className="text-right font-mono text-[11px]">{row.value}</dd>
                    </div>
                  ))}
                </dl>
              </details>
            </>
          )}
        </div>

        {match && (
          <div className="flex items-center justify-end gap-2 border-t border-studio-border px-4 py-3 text-xs">
            <button type="button" onClick={close} className="rounded border border-studio-border bg-studio-bg px-3 py-1.5 hover:border-studio-accent">
              Cancel
            </button>
            <button
              type="button"
              onClick={() => {
                onUse({ ...match.recipe, name: name.trim() || match.recipe.name });
                onClose();
              }}
              className="flex items-center gap-1.5 rounded bg-studio-accent px-3 py-1.5 font-semibold text-white hover:bg-studio-accentHover"
            >
              <CheckCircle2 className="h-3.5 w-3.5" /> Use this design
            </button>
          </div>
        )}
      </div>
    </div>
  );
};
