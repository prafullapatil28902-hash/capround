const path = require("path");

/** @type {import('tailwindcss').Config} */
// content globs use absolute paths pinned to this file's directory, because
// Next.js is launched with cwd = repo root (project dir passed as an arg), so
// relative globs would resolve against the wrong directory and Tailwind would
// emit no utility classes.
module.exports = {
  darkMode: "class",
  content: [
    path.join(__dirname, "app/**/*.{js,ts,jsx,tsx}"),
    path.join(__dirname, "components/**/*.{js,ts,jsx,tsx}"),
  ],
  theme: {
    extend: {
      colors: {
        brand: {
          50: "#eff6ff", 100: "#dbeafe", 500: "#3b82f6",
          600: "#2563eb", 700: "#1d4ed8", 900: "#1e3a8a",
        },
      },
      keyframes: {
        "fade-in": { from: { opacity: 0, transform: "translateY(6px)" }, to: { opacity: 1, transform: "translateY(0)" } },
      },
      animation: { "fade-in": "fade-in 0.35s ease-out" },
    },
  },
  plugins: [],
};
