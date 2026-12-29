/** 00:00 on the first day of the Dinh Mui lunar year: 6 February 2027, Vietnam time (UTC+7). */
export const DINH_MUI_NEW_YEAR_MS = Date.UTC(2027, 1, 5, 17, 0, 0);

export interface NewYearCountdown {
  arrived: boolean;
  days: number;
  hours: number;
  minutes: number;
  seconds: number;
}

/** Whole units left. Rounds up, so the last second still shows 1 and 0 means the year has begun. */
export function countdownToNewYear(nowMs: number): NewYearCountdown {
  const left = Math.max(0, Math.ceil((DINH_MUI_NEW_YEAR_MS - nowMs) / 1000));
  return {
    arrived: left === 0,
    days: Math.floor(left / 86_400),
    hours: Math.floor(left / 3600) % 24,
    minutes: Math.floor(left / 60) % 60,
    seconds: left % 60,
  };
}

export function twoDigits(value: number): string {
  return String(value).padStart(2, "0");
}
