export const MM_PER_INCH = 25.4;

export function parseNumericInput(
  raw: string,
  units: string,
  displayUnit: 'mm' | 'in'
): { value: number | null; error: string | null } {
  const trimmed = raw.trim().toLowerCase();
  if (!trimmed) {
    return { value: null, error: 'Enter a number.' };
  }

  // Only apply mm/inch unit parsing for length fields
  if (units === 'mm') {
    let unit: 'mm' | 'in' | 'cm' = displayUnit;
    let body = trimmed;
    if (body.endsWith('mm')) {
      unit = 'mm';
      body = body.slice(0, -2).trim();
    } else if (body.endsWith('cm')) {
      unit = 'cm';
      body = body.slice(0, -2).trim();
    } else if (/(inches|inch|in|")$/.test(body)) {
      unit = 'in';
      body = body.replace(/(inches|inch|in|")$/, '').trim();
    }

    let val: number;
    if (body.includes('/')) {
      const fraction = /^([+-]?)(?:(\d+)\s+)?(\d+)\s*\/\s*(\d+)$/.exec(body);
      if (!fraction || Number(fraction[4]) === 0) {
        return { value: null, error: `Invalid fraction "${raw}". Example: 1/8 or 1 1/4.` };
      }
      const [, sign, whole, numerator, denominator] = fraction;
      val = (sign === '-' ? -1 : 1) * (Number(whole ?? 0) + Number(numerator) / Number(denominator));
      // Bare fractions like "1/8" are treated as inches unless explicitly suffixed mm
      if (!trimmed.endsWith('mm') && !trimmed.endsWith('cm')) {
        unit = 'in';
      }
    } else {
      val = body ? Number(body) : NaN;
    }

    if (!Number.isFinite(val)) {
      return { value: null, error: `"${raw}" is not a valid finite number.` };
    }
    const mm = unit === 'in' ? val * MM_PER_INCH : unit === 'cm' ? val * 10 : val;
    return { value: Math.round(mm * 10000) / 10000, error: null };
  }

  const num = Number(trimmed);
  if (!Number.isFinite(num)) {
    return { value: null, error: `"${raw}" is not a valid finite number.` };
  }
  return { value: num, error: null };
}

export function formatValueForDisplay(
  value: number,
  units: string,
  displayUnit: 'mm' | 'in',
  isInt: boolean
): string {
  if (isInt) return String(Math.round(value));
  if (units === 'mm' && displayUnit === 'in') {
    return (value / MM_PER_INCH).toFixed(3);
  }
  return Number(value.toFixed(3)).toString();
}
