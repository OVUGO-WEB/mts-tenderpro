/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{js,ts,jsx,tsx}"],
  theme: {
    extend: {
      colors: {
        brand: { 50: "#eff6ff", 500: "#0d2a54", 600: "#0a2042", 700: "#081830" },
        success: "#16a34a",
        warn: "#d97706",
        danger: "#dc2626",
        info: "#2563eb",
        muted: "#64748b",
      },
      fontFamily: { sans: ["Inter", "system-ui", "sans-serif"] },
    },
  },
  plugins: [],
}
