import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  distDir: process.env.KUNDALI_INTEGRATED_NEXT === "true" ? ".next-academic" : ".next",
  /* config options here */
  cacheComponents: true,
  partialPrefetching: true,
  async headers() {
    const passwordHeaders = [
      { key: "Cache-Control", value: "private, no-store" },
      { key: "Referrer-Policy", value: "no-referrer" },
    ];
    return ["/auth/forgot-password", "/auth/reset-password", "/privacy/password", "/sw.js"].map((source) => ({
      source,
      headers: passwordHeaders,
    }));
  },
  turbopack: {
    rules: {
      "*.css": {
        loaders: ["@tailwindcss/turbopack"],
        as: "*.css",
      },
    },
  },
};

export default nextConfig;
