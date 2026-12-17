/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        /* The design system from the SkillSync design archive. The landing
           page and the app screens now share one palette. */
        ink: { DEFAULT: "#14211c", soft: "#52605a", faint: "#67736d" },
        line: "#e3e8e1",
        paper: "#f5f7f2",              /* "mist" in the design */
        brand: { DEFAULT: "#24443a", dark: "#172f28", light: "#dfe9dc" },

        /* Status colours. The fills come from the design; the text tones are
           darker on purpose - the design's gold reaches only 2.3:1 on white,
           which is unreadable, so it is used as a fill and never as text. */
        good: { DEFAULT: "#1d6b3f", light: "#dfe9dc" },
        warn: { DEFAULT: "#8a5a00", light: "#faefd5" },
        bad: { DEFAULT: "#9b1c23", light: "#f7e5e3" },

        /* Design aliases, used by the landing page and the diff rows. */
        pine: { DEFAULT: "#24443a", dark: "#172f28" },
        mist: "#f5f7f2",
        sage: "#dfe9dc",
        secondary: "#e3e8e1",
        sidebar: "#172f28",
        added: "#dfe9dc",
        removed: "#f7e5e3",
        warning: "#d5a441",
        muted: "#52605a",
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
