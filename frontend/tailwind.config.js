/** @type {import('tailwindcss').Config} */
export default {
  darkMode: "class",
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        bg: "var(--background)",
        sidebar: "var(--sidebar)",
        surface: "var(--surface)",
        "surface-2": "var(--surface-secondary)",
        text: {
          DEFAULT: "var(--text-primary)",
          secondary: "var(--text-secondary)",
          muted: "var(--text-muted)",
        },
        line: "var(--border)",
        "nav-selected": "var(--nav-selected)",
        hover: "var(--hover)",
        accent: "var(--accent)",
        "accent-bg": "var(--accent-bg)",
        "accent-soft": "var(--accent-soft)",
        warn: "var(--warning)",
        "warn-bg": "var(--warning-bg)",
        "warn-soft": "var(--warn-soft)",
        ok: "var(--success)",
        "ok-bg": "var(--success-bg)",
        "ok-soft": "var(--ok-soft)",
        grid: "var(--grid)",
        // A-share convention: up = red, down = green. Used only for price moves.
        up: "var(--up)",
        down: "var(--down)",
      },
      fontFamily: {
        sans: [
          "-apple-system",
          "BlinkMacSystemFont",
          "SF Pro Text",
          "PingFang SC",
          "Hiragino Sans GB",
          "Microsoft YaHei",
          "Inter",
          "sans-serif",
        ],
        mono: ["SF Mono", "ui-monospace", "Menlo", "monospace"],
      },
      fontSize: {
        // Dense research-workspace scale, not marketing scale.
        "2xs": ["10px", { lineHeight: "14px" }],
        xs: ["11px", { lineHeight: "16px" }],
        sm: ["12px", { lineHeight: "18px" }],
        base: ["13px", { lineHeight: "20px" }],
        md: ["14px", { lineHeight: "21px" }],
        lg: ["16px", { lineHeight: "24px" }],
        xl: ["20px", { lineHeight: "28px" }],
        "2xl": ["26px", { lineHeight: "34px" }],
      },
      spacing: {
        sidebar: "236px",
        "sidebar-collapsed": "64px",
        topbar: "58px",
      },
      maxWidth: {
        content: "1280px",
      },
      borderRadius: {
        card: "10px",
        control: "7px",
      },
      // Bare `border` must resolve to the design-system line colour, not currentColor.
      borderColor: {
        DEFAULT: "var(--border)",
      },
      boxShadow: {
        card: "var(--shadow-card)",
        pop: "var(--shadow-pop)",
      },
      transitionDuration: {
        150: "150ms",
        180: "180ms",
      },
    },
  },
  plugins: [],
};
