/** Abstract section illustrations, drawn as SVG so there are no image files. */
const lines = Array.from({ length: 22 }, (_, i) => i);

export default function Art({ kind }: { kind: number }) {
  return (
    <svg
      viewBox="0 0 320 180"
      aria-hidden="true"
      className="h-40 w-full rounded-xl bg-gradient-to-b from-mist to-sage/60"
    >
      <g fill="none" strokeWidth="1.3" opacity="0.8">
        {lines.map((i) => {
          const stroke = i % 3 === 0 ? "#7b86b5" : i % 3 === 1 ? "#4f8f76" : "#9cc3a8";
          if (kind === 0)
            return (
              <ellipse
                key={i}
                cx={110 + i * 4.8}
                cy={90 + Math.sin(i / 3.4) * 16}
                rx={20 + i}
                ry={46 - i}
                transform={`rotate(${i * 7 - 30} ${110 + i * 4.8} 90)`}
                stroke={stroke}
              />
            );
          if (kind === 1)
            return (
              <path
                key={i}
                d={`M40 ${70 + i * 3} C 100 ${20 + i * 6}, 160 ${170 - i * 5}, 280 ${55 + i * 3.5}`}
                stroke={stroke}
              />
            );
          return (
            <path
              key={i}
              d={`M45 ${135 - i} C 110 ${150 - i * 3}, 150 ${20 + i * 2}, 205 ${65 + i * 2.5} S 260 ${120 - i}, 280 ${62 + i}`}
              stroke={stroke}
            />
          );
        })}
      </g>
    </svg>
  );
}
