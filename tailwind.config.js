/** Tailwind build config — compiles to nrq/static/css/app.css (see package.json scripts). */
module.exports = {
  content: [
    "./nrq/templates/**/*.html",
    "./nrq/templatetags/*.py",
    "./nrq/forms.py",
  ],
  theme: {
    extend: {
      fontFamily: { sans: ["Inter", "ui-sans-serif", "system-ui", "sans-serif"] },
      colors: {
        brand: {
          50: "#eff6ff", 100: "#dbeafe", 200: "#bfdbfe", 300: "#93c5fd", 400: "#60a5fa",
          500: "#3b82f6", 600: "#2563eb", 700: "#1d4ed8", 800: "#1e40af", 900: "#1e3a8a",
        },
      },
      boxShadow: {
        card: "0 1px 2px 0 rgba(16,24,40,.04), 0 1px 3px 0 rgba(16,24,40,.06)",
        soft: "0 4px 16px -2px rgba(16,24,40,.08)",
      },
    },
  },
  // Risk badge classes are assembled in Python (templatetags) — keep them regardless of scan.
  safelist: ["badge-low", "badge-medium", "badge-high", "badge-neutral", "badge-overdue"],
  plugins: [],
};
