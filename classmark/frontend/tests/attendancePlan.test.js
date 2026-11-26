import assert from 'node:assert/strict';
import { test } from 'node:test';
import { attendancePlan } from '../src/attendancePlan.js';

test('rounds up and calculates classes that can be missed', () => {
  assert.deepEqual(attendancePlan(6, 8, 4), { required: 3, possible: true, canMiss: 1, best: 100 * 10 / 12 });
  assert.equal(attendancePlan(0, 0, 5).required, 4);
});

test('shows the best attainable percentage when the target is out of reach', () => {
  assert.deepEqual(attendancePlan(2, 8, 2), { required: 6, possible: false, canMiss: 0, best: 40 });
});

test('handles no counted sessions and no future sessions', () => {
  assert.equal(attendancePlan(0, 0, 0), null);
  assert.equal(attendancePlan(3, 4, 0).possible, true);
  assert.equal(attendancePlan(2, 4, 0).possible, false);
});
