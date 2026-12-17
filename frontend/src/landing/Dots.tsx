/** Soft blurred dots drifting behind the hero. Decorative only, and they stop
 *  moving when the visitor has asked for reduced motion (see index.css). */
import type * as React from "react";

// [left %, top %, size px, colour, duration s, dx px, dy px]
const dots: [number, number, number, string, number, number, number][] = [
  [6, 14, 130, "#8fbfa3", 14, 70, 50],
  [18, 68, 70, "#7b93c4", 11, 55, -60],
  [30, 24, 26, "#4f8f76", 9, -40, 45],
  [12, 42, 18, "#24443a", 8, 45, 35],
  [44, 80, 110, "#b5d3a9", 16, -80, -40],
  [58, 8, 60, "#9cc3a8", 12, 50, 55],
  [70, 72, 22, "#4f8f76", 9, 40, -55],
  [78, 20, 150, "#a9c4e0", 17, -70, 60],
  [90, 60, 90, "#7fb59a", 13, -60, -55],
  [86, 40, 16, "#24443a", 8, -35, -40],
  [64, 46, 14, "#7b93c4", 10, -50, 40],
  [36, 56, 12, "#4f8f76", 7, 35, -35],
];

export default function Dots() {
  return (
    <div aria-hidden="true" className="pointer-events-none absolute inset-0 overflow-hidden">
      {dots.map(([x, y, s, color, dur, dx, dy], i) => (
        <span
          key={i}
          className="dot"
          style={
            {
              left: `${x}%`,
              top: `${y}%`,
              width: s,
              height: s,
              background: color,
              filter: `blur(${Math.max(4, s / 6)}px)`,
              animationDuration: `${dur}s`,
              animationDelay: `${-i}s`,
              "--dx": `${dx}px`,
              "--dy": `${dy}px`,
            } as React.CSSProperties
          }
        />
      ))}
    </div>
  );
}
