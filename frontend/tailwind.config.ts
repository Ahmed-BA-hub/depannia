import type { Config } from "tailwindcss";

const config: Config = {
  content: ["./app/**/*.tsx", "./components/**/*.tsx"], // the files where Tailwind looks for the classes we use
  theme: {
    extend: {
      keyframes: { "slide-in": { from: { transform: "translateX(100%)" } } }, // the SourceDrawer enters from the right
      animation: { "slide-in": "slide-in 250ms ease-out" },
    },
  },
};

export default config;
