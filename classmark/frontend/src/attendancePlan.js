export const TARGET = 75;

export function attendancePlan(attended, completed, remaining) {
  const total = completed + remaining;
  if (!total) return null;
  const required = Math.max(0, Math.ceil(TARGET * total / 100) - attended);
  return {
    required,
    possible: required <= remaining,
    canMiss: Math.max(0, remaining - required),
    best: (attended + remaining) * 100 / total,
  };
}
