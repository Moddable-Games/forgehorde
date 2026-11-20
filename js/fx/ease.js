// Eases shared by the editors: the Video editor's effect keys (js/fx/keys.js) and the
// Sprite editor's layer motion (js/sprite/motion.js). Each maps 0..1 to 0..1.
export const EASES = [["linear", "Steady"], ["in", "Speed up"], ["out", "Slow down"], ["in-out", "Smooth"], ["hold", "Jump at the next key"]];

const CURVES = {
  linear: (k) => k,
  in: (k) => k * k,
  out: (k) => 1 - (1 - k) * (1 - k),
  "in-out": (k) => (k < 0.5 ? 2 * k * k : 1 - 2 * (1 - k) * (1 - k)),
  hold: () => 0,
};

export const ease = (name, k) => (CURVES[name] || CURVES.linear)(Math.min(1, Math.max(0, k)));
