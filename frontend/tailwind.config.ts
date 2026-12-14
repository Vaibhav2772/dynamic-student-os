import type { Config } from "tailwindcss";

const config: Config = {
  darkMode: "class",
  content: [
    "./src/pages/**/*.{js,ts,jsx,tsx,mdx}",
    "./src/components/**/*.{js,ts,jsx,tsx,mdx}",
    "./src/app/**/*.{js,ts,jsx,tsx,mdx}",
  ],
  theme: {
    extend: {
      colors: {
        canvas: "var(--bg-canvas)",
        paper: "var(--bg-paper)",
        subtle: "var(--bg-subtle)",
        ink: "var(--text-ink)",
        muted: "var(--text-muted)",
        line: "var(--border-line)",
        accent: {
          DEFAULT: "var(--accent-primary)",
          hover: "var(--accent-hover)",
          soft: "var(--accent-soft)",
        },
        sage: {
          text: "var(--sage-text)",
          bg: "var(--sage-bg)",
        },
        amber: {
          text: "var(--amber-text)",
          bg: "var(--amber-bg)",
        },
        crimson: {
          text: "var(--crimson-text)",
          bg: "var(--crimson-bg)",
        },
      },
      fontFamily: {
        serif: ["Georgia", "Cambria", "'Times New Roman'", "Times", "serif"],
        sans: ["system-ui", "-apple-system", "BlinkMacSystemFont", "'Segoe UI'", "Roboto", "sans-serif"],
        mono: ["ui-monospace", "SFMono-Regular", "Consolas", "'Liberation Mono'", "Menlo", "monospace"],
      },
    },
  },
  plugins: [],
};

export default config;
