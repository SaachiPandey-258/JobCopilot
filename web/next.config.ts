import type { NextConfig } from "next";
import { PHASE_DEVELOPMENT_SERVER } from "next/constants";

const apiInternalUrl = process.env.API_INTERNAL_URL ?? "http://localhost:8000";

export default function nextConfig(phase: string): NextConfig {
  return {
    distDir: phase === PHASE_DEVELOPMENT_SERVER ? ".next-dev" : ".next",
    devIndicators: false,
    output: "standalone",
    async rewrites() {
      return [
        {
          source: "/api/:path*",
          destination: `${apiInternalUrl}/:path*`,
        },
      ];
    },
  };
}
