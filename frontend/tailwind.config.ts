import type { Config } from "tailwindcss";

const config: Config = {
  content: [
    "./src/pages/**/*.{js,ts,jsx,tsx,mdx}",
    "./src/components/**/*.{js,ts,jsx,tsx,mdx}",
    "./src/app/**/*.{js,ts,jsx,tsx,mdx}",
  ],
  theme: {
    extend: {
      colors: {
        axa: {
          navy: "#00008F",
          dark: "#0B1120",
          red: "#FF1721",
          slate: "#1E293B",
        },
      },
    },
  },
  plugins: [],
};

export default config;
