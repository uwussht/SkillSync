/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        /* The design system from the SkillSync design archive. The landing
           page and the app screens now share one palette. */
        ink: { DEFAULT: "#26352e", soft: "#59665e", faint: "#7d8b82" },
        line: "#e7ebdd",
        paper: "#f8f8f2",              /* "mist" in the design */
        brand: { DEFAULT: "#315c4c", dark: "#263f3a", light: "#dce8df" },

        /* Status colours. The fills come from the design; the text tones are
           darker on purpose - the design's gold reaches only 2.3:1 on white,
           which is unreadable, so it is used as a fill and never as text. */
        good: { DEFAULT: "#1d6b3f", light: "#dce8df" },
        warn: { DEFAULT: "#8a5a00", light: "#faefd5" },
        bad: { DEFAULT: "#9b1c23", light: "#f7e5e3" },

        /* Design aliases, used by the landing page and the diff rows. */
        pine: { DEFAULT: "#315c4c", dark: "#263f3a" },
        mist: "#f8f8f2",
        sage: "#dce8df",
        secondary: "#e7ebdd",
        sidebar: "#263f3a",
        added: "#dce8df",
        removed: "#f7e5e3",
        warning: "#d5a441",
        muted: "#59665e",
      },
      fontFamily: {
        sans: ["Inter Variable", "Inter", "Segoe UI", "system-ui", "sans-serif"],
      },
      borderRadius: {
        card: "1rem",
      },
    },
  },
  plugins: [],
};
