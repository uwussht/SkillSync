/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        ink: { DEFAULT: "#13202b", soft: "#415767", faint: "#7d8f9b" },
        line: "#dde5ea",
        paper: "#f7f9fa",
        brand: { DEFAULT: "#15607a", dark: "#0e4557", light: "#e7f1f5" },
        good: { DEFAULT: "#1d6b3f", light: "#e6f4ec" },
        warn: { DEFAULT: "#8a5a00", light: "#fdf1dc" },
        bad: { DEFAULT: "#9b1c23", light: "#fbe9e9" },

        /* Landing-page palette (src/landing). The brand green of the logo.
           The app screens keep the blue `brand` tokens above. */
        pine: { DEFAULT: "#24443a", dark: "#172f28" },
        mist: "#f5f7f2",
        sage: "#dfe9dc",
        muted: "#52605a",
      },
      fontFamily: {
        sans: ["Inter", "Segoe UI", "system-ui", "sans-serif"],
      },
    },
  },
  plugins: [],
};
