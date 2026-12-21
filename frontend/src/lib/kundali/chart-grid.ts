interface HousePoint {
  house: number;
  x: number;
  y: number;
  signX: number;
  signY: number;
}

/** Coordinates for the 12 fixed houses in a North Indian diamond chart (360x360 viewBox). */
export const NORTH_HOUSE_POINTS: readonly HousePoint[] = [
  { house: 1, x: 180, y: 92, signX: 180, signY: 56 },
  { house: 2, x: 96, y: 44, signX: 96, signY: 25 },
  { house: 3, x: 46, y: 96, signX: 28, signY: 66 },
  { house: 4, x: 92, y: 180, signX: 54, signY: 180 },
  { house: 5, x: 46, y: 266, signX: 28, signY: 298 },
  { house: 6, x: 96, y: 316, signX: 96, signY: 342 },
  { house: 7, x: 180, y: 268, signX: 180, signY: 308 },
  { house: 8, x: 264, y: 316, signX: 264, signY: 342 },
  { house: 9, x: 314, y: 266, signX: 332, signY: 298 },
  { house: 10, x: 268, y: 180, signX: 306, signY: 180 },
  { house: 11, x: 314, y: 96, signX: 332, signY: 66 },
  { house: 12, x: 264, y: 44, signX: 264, signY: 25 },
];

/** Fixed sign cells (0=Aries..11=Pisces) in a 4x4 South Indian Rashi grid. */
export const SOUTH_SIGN_CELLS: ReadonlyArray<{ signIndex: number; col: number; row: number }> = [
  { signIndex: 11, col: 0, row: 0 },
  { signIndex: 0, col: 1, row: 0 },
  { signIndex: 1, col: 2, row: 0 },
  { signIndex: 2, col: 3, row: 0 },
  { signIndex: 3, col: 3, row: 1 },
  { signIndex: 4, col: 3, row: 2 },
  { signIndex: 5, col: 3, row: 3 },
  { signIndex: 6, col: 2, row: 3 },
  { signIndex: 7, col: 1, row: 3 },
  { signIndex: 8, col: 0, row: 3 },
  { signIndex: 9, col: 0, row: 2 },
  { signIndex: 10, col: 0, row: 1 },
];
