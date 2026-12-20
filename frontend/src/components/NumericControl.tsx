import React, { useEffect, useRef, useState, type ReactNode } from 'react';
import { Lock, RotateCcw, Star, Unlock } from 'lucide-react';
import type { ParameterSpec } from '../types';
import { formatValueForDisplay, parseNumericInput } from '../utils/units';

interface NumericControlProps {
  spec: ParameterSpec;
  value: number;
  locked: boolean;
  pinned: boolean;
  disabledReason: string | null;
  /** Shown under the control, which stays usable. */
  note?: string | null;
  displayUnit: 'mm' | 'in';
  onDraftChange: (val: number) => void;
  onCommitChange: (val: number) => void;
  onToggleLock: () => void;
  onTogglePin: () => void;
  onReset: () => void;
  /** The lock only holds off automatic changes; editing by hand stays possible. */
  editableWhenLocked?: boolean;
  /** Replaces the plain label, for example with a choice of measures. */
  labelContent?: ReactNode;
  /** Optional prefix so pinned duplicates keep unique DOM ids. */
  idPrefix?: string;
}

export const NumericControl: React.FC<NumericControlProps> = ({
  spec,
  value,
  locked,
  pinned,
  disabledReason,
  note = null,
  displayUnit,
  onDraftChange,
  onCommitChange,
  onToggleLock,
  onTogglePin,
  onReset,
  editableWhenLocked = false,
  labelContent,
  idPrefix = '',
}) => {
  const inputId = `${idPrefix}input-${spec.key}`;
  const isInt = spec.type === 'int' || spec.type === 'uint32';
  const [text, setText] = useState(() => formatValueForDisplay(value, spec.units, displayUnit, isInt));
  const [error, setError] = useState<string | null>(null);
  const editingRef = useRef(false);
  const sliderDirty = useRef(false);
  const commitSlider = (event: React.SyntheticEvent<HTMLInputElement>) => {
    if (!sliderDirty.current) return;
    sliderDirty.current = false;
    onCommitChange(Number(event.currentTarget.value));
  };

  // Follow changes from elsewhere, but leave a rejected entry and its message in place until the value changes
  useEffect(() => {
    if (!editingRef.current) {
      setText(formatValueForDisplay(value, spec.units, displayUnit, isInt));
      setError(null);
    }
  }, [value, displayUnit, spec.key, spec.label, spec.units, isInt]);

  const disabled = Boolean(disabledReason) || (locked && !editableWhenLocked);
  const minV = spec.min ?? 0;
  const maxV = spec.max ?? 100;
  const stepV = spec.step ?? (isInt ? 1 : 0.1);

  const unitLabel = spec.units === 'mm' ? displayUnit : spec.units === 'none' ? '' : spec.units;

  const validateAndCommit = (rawStr: string) => {
    const parsed = parseNumericInput(rawStr, spec.units, displayUnit);
    if (parsed.error || parsed.value === null) {
      setError(parsed.error || 'Invalid value');
      return;
    }
    let nextVal = parsed.value;
    if (isInt) {
      if (!Number.isInteger(nextVal)) {
        setError(`Must be a whole integer for ${spec.label}.`);
        return;
      }
      nextVal = Math.round(nextVal);
    }
    if (nextVal < minV || nextVal > maxV) {
      const shown = (v: number) => formatValueForDisplay(v, spec.units, displayUnit, isInt);
      setError(`Must be between ${shown(minV)} and ${shown(maxV)}${unitLabel ? ` ${unitLabel}` : ''}.`);
      return;
    }
    setError(null);
    setText(formatValueForDisplay(nextVal, spec.units, displayUnit, isInt));
    onCommitChange(nextVal);
  };

  return (
    <div className={`space-y-1 rounded border px-2 py-1.5 ${disabled ? 'border-studio-border/40 bg-studio-bg/30 opacity-75' : 'border-studio-border/60 bg-studio-bg/50'}`}>
      <div className="flex items-center justify-between gap-1">
        {labelContent ?? (
          <label
            htmlFor={inputId}
            title={spec.help}
            className="truncate text-[11px] font-medium text-studio-ink"
          >
            {spec.label}
          </label>
        )}
        <div className="flex shrink-0 items-center gap-0.5">
          <button
            type="button"
            title={pinned ? 'Unpin favorite' : 'Pin to favorites'}
            onClick={onTogglePin}
            className={`rounded p-0.5 hover:bg-white/10 ${pinned ? 'text-studio-accent' : 'text-studio-muted/60'}`}
          >
            <Star className="h-3 w-3" fill={pinned ? 'currentColor' : 'none'} />
          </button>
          <button
            type="button"
            title={
              editableWhenLocked
                ? locked
                  ? 'Surprise Me and the AI keep this size. You can still edit it. Click to let them change it.'
                  : 'Surprise Me and the AI may change this size. Click to protect it.'
                : locked
                  ? 'Unlock parameter'
                  : 'Lock parameter'
            }
            onClick={onToggleLock}
            className={`rounded p-0.5 hover:bg-white/10 ${locked ? 'text-amber-400' : 'text-studio-muted/60'}`}
          >
            {locked ? <Lock className="h-3 w-3" /> : <Unlock className="h-3 w-3" />}
          </button>
          <button
            type="button"
            title={`Reset to ${spec.default}`}
            disabled={disabled}
            onClick={onReset}
            className="rounded p-0.5 text-studio-muted/60 hover:bg-white/10 hover:text-studio-ink disabled:opacity-30"
          >
            <RotateCcw className="h-3 w-3" />
          </button>
        </div>
      </div>

      <div className="flex items-center gap-2">
        {spec.type !== 'uint32' && (
          <input
            type="range"
            aria-label={`${spec.label} slider`}
            min={minV}
            max={maxV}
            step={stepV}
            value={Math.min(maxV, Math.max(minV, value))}
            disabled={disabled}
            onChange={(e) => {
              const v = Number(e.target.value);
              setError(null);
              sliderDirty.current = true;
              onDraftChange(v);
            }}
            onPointerUp={commitSlider}
            onPointerCancel={commitSlider}
            onBlur={commitSlider}
            onKeyUp={(event) => {
              if (['ArrowLeft', 'ArrowRight', 'ArrowUp', 'ArrowDown', 'Home', 'End', 'PageUp', 'PageDown'].includes(event.key)) {
                commitSlider(event);
              }
            }}
            className="h-1.5 flex-1 cursor-pointer accent-studio-accent disabled:cursor-not-allowed"
          />
        )}
        <div className="flex items-center gap-1">
          <input
            id={inputId}
            aria-label={spec.label}
            type="text"
            inputMode="decimal"
            value={text}
            disabled={disabled}
            onFocus={() => {
              editingRef.current = true;
            }}
            onChange={(e) => {
              setText(e.target.value);
              setError(null);
            }}
            onBlur={() => {
              editingRef.current = false;
              // Leaving the field without a change must not add an undo step
              if (text !== formatValueForDisplay(value, spec.units, displayUnit, isInt)) validateAndCommit(text);
            }}
            onKeyDown={(e) => {
              if (e.key === 'Enter') {
                (e.target as HTMLInputElement).blur(); // leaving the field commits it
              } else if ((e.key === 'ArrowUp' || e.key === 'ArrowDown') && !disabled) {
                e.preventDefault();
                const step = e.key === 'ArrowUp' ? stepV : -stepV;
                const next = Math.round(Math.min(maxV, Math.max(minV, value + step)) * 10000) / 10000;
                setError(null);
                setText(formatValueForDisplay(next, spec.units, displayUnit, isInt));
                onCommitChange(isInt ? Math.round(next) : next);
              }
            }}
            className={`rounded border bg-studio-bg px-1.5 py-0.5 text-right font-mono text-xs text-studio-ink focus:outline-none focus:ring-1 focus:ring-studio-accent ${
              spec.type === 'uint32' ? 'w-32' : 'w-20'
            } ${error ? 'border-red-500' : 'border-studio-border'}`}
          />
          {unitLabel && <span className="w-8 text-[10px] font-mono text-studio-muted">{unitLabel}</span>}
        </div>
      </div>

      {error && <div className="text-[10px] text-red-400">{error}</div>}
      {(disabledReason ?? note) && !locked && <div className="text-[10px] text-studio-muted italic">{disabledReason ?? note}</div>}
    </div>
  );
};
