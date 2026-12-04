export const minutes = (seconds: number) => Math.max(1, Math.round(seconds / 60));

export const kilometres = (metres: number) =>
  metres < 950 ? `${Math.round(metres / 10) * 10} m` : `${(metres / 1000).toFixed(1)} km`;

/** "2022-09-04T18:25" as "18:25". */
export const clockTime = (clock: string) => clock.slice(11, 16);
