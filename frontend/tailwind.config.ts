import type { Config } from "tailwindcss";

const config: Config = {
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        ink: "#0e1116",
        mist: "#f6f8fb",
        signal: "#ff6b35",
        slate: "#1f2937"
      }
    }
  },
  plugins: []
};

export default config;
