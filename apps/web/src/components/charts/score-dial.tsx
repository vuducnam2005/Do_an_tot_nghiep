import type { Tone } from "@/components/shared/figure-card";
import { formatNumberVi } from "@/lib/formatters/retail";

/** A score out of 100 as a half circle, with what it means in words underneath. */
export function ScoreDial({ score, word, tone }: { score: number; word: string; tone: Tone }) {
  const rounded = Math.round(score);
  const arc = "M 16 100 A 84 84 0 0 1 184 100";
  return (
    <div
      role="img"
      aria-label={`${rounded} trên 100 điểm, ${word}`}
      className={`tone-${tone} mx-auto w-full max-w-64`}
    >
      <svg viewBox="0 0 200 122" className="block w-full" aria-hidden="true">
        <path
          d={arc}
          fill="none"
          stroke="var(--color-border)"
          strokeWidth="14"
          strokeLinecap="round"
        />
        {rounded > 0 ? (
          <path
            d={arc}
            fill="none"
            stroke="var(--tone)"
            strokeWidth="14"
            strokeLinecap="round"
            pathLength="100"
            strokeDasharray={`${rounded} 100`}
          />
        ) : null}
        <text
          x="100"
          y="86"
          textAnchor="middle"
          fontSize="46"
          fontWeight="800"
          fill="var(--color-on-surface)"
        >
          {formatNumberVi(rounded)}
        </text>
        <text
          x="100"
          y="112"
          textAnchor="middle"
          fontSize="15"
          fontWeight="700"
          fill="var(--tone-text)"
        >
          {word}
        </text>
      </svg>
    </div>
  );
}
