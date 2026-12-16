import {Easing, interpolate} from 'remotion';

export const EXPO = Easing.bezier(0.16, 1, 0.3, 1);
export const IN = Easing.bezier(0.7, 0, 0.84, 0);
export const INOUT = Easing.bezier(0.65, 0, 0.35, 1);

// Tramo [a, b] → [from, to] con recorte en ambos extremos.
export const tw = (
  frame: number,
  a: number,
  b: number,
  from: number,
  to: number,
  easing: (t: number) => number = EXPO,
) =>
  interpolate(frame, [a, b], [from, to], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
    easing,
  });
