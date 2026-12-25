import type { NextConfig } from "next";

const backend = process.env.RAITHUVOICE_API_URL ?? "http://127.0.0.1:8000";

const config: NextConfig = {
  devIndicators: false,
  experimental: {
    proxyTimeout: 120_000,
    proxyClientMaxBodySize: "33mb",
  },
  async rewrites() {
    return [
      { source: "/api/voice-chat", destination: `${backend}/api/voice-chat` },
      { source: "/api/farm/:path*", destination: `${backend}/api/farm/:path*` },
      { source: "/api/profitability/:path*", destination: `${backend}/api/profitability/:path*` },
    ];
  },
};

export default config;
