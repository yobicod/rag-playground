import type { NextConfig } from "next";

const config: NextConfig = {
  poweredByHeader: false,
  async rewrites() {
    const origin = process.env.API_INTERNAL_ORIGIN ?? "http://api:8000";
    return [{ source: "/api/:path*", destination: `${origin}/api/:path*` }];
  },
};
export default config;
