import type { NextConfig } from "next";
import path from "node:path";

const backend = process.env.RAITHUVOICE_API_URL ?? "http://127.0.0.1:8000";

const config: NextConfig = {
  turbopack: { root: path.resolve(__dirname, "..") },
  poweredByHeader: false,
  agentRules: false,
  devIndicators: false,
  experimental: {
    agentUpgrade: false,
    proxyTimeout: 120_000,
    proxyClientMaxBodySize: "33mb",
  },
  async rewrites() {
    return [
      { source: "/api/:path*", destination: `${backend}/api/:path*` },
    ];
  },
};

export default config;
