import assert from 'node:assert/strict';
import test from 'node:test';
import { parseNumericInput } from '../src/utils/units.ts';

test('rejects malformed measurements instead of dropping parts', () => {
  for (const text of ['4/2/3 in', '2 1/2/4', '/2', '4/', '1/0', 'mm']) {
    const result = parseNumericInput(text, 'mm', 'mm');
    assert.equal(result.value, null, text);
    assert.ok(result.error, text);
  }
});

test('handles fractional inches and explicit metric units', () => {
  for (const [text, mm] of [['1/8', 3.175], ['1 1/4"', 31.75], ['-0 1/2 in', -12.7], ['1 / 2 cm', 5], ['3/4 mm', 0.75]]) {
    assert.equal(parseNumericInput(text, 'mm', 'mm').value, mm, text);
  }
});
