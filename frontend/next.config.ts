import type { NextConfig } from "next";

// In production the browser only talks to this site: /api/* is forwarded to the
// backend (Railway). Same origin means the login cookie is first-party, so it
// works in every browser, and no CORS is needed.
// Locally you can skip this and call the backend directly (NEXT_PUBLIC_API_URL).
const backend = process.env.BACKEND_ORIGIN?.replace(/\/$/, "");

const nextConfig: NextConfig = {
  reactStrictMode: true,
  async rewrites() {
    return backend ? [{ source: "/api/:path*", destination: `${backend}/:path*` }] : [];
  },
};

export default nextConfig;
