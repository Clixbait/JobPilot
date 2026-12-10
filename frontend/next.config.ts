import type { NextConfig } from "next";

// In production the browser only talks to this site: /api/* is forwarded to the
// backend (Railway). Same origin means the login cookie is first-party, so it
// works in every browser, and no CORS is needed.
// Locally you can skip this and call the backend directly (NEXT_PUBLIC_API_URL).
const backend = process.env.BACKEND_ORIGIN?.replace(/\/$/, "");

// If the API is called directly (not through /api), the page must be allowed to reach it.
const apiUrl = process.env.NEXT_PUBLIC_API_URL ?? "";
const apiOrigin = /^https?:\/\//.test(apiUrl) ? new URL(apiUrl).origin : "";

// Content Security Policy: only this site's own scripts, styles, images and API.
// Next.js injects small inline scripts to boot the page, hence 'unsafe-inline' for
// scripts (a nonce would make every page server-rendered); everything else is locked down.
const csp = [
  "default-src 'self'",
  "script-src 'self' 'unsafe-inline'",
  "style-src 'self' 'unsafe-inline'",
  "img-src 'self' data: blob:",
  "font-src 'self' data:",
  `connect-src 'self'${apiOrigin ? ` ${apiOrigin}` : ""}`,
  "frame-ancestors 'none'",
  "base-uri 'self'",
  "form-action 'self'",
  "object-src 'none'",
  "upgrade-insecure-requests",
].join("; ");

const securityHeaders = [
  { key: "Content-Security-Policy", value: csp },
  { key: "X-Frame-Options", value: "DENY" },
  { key: "X-Content-Type-Options", value: "nosniff" },
  { key: "Referrer-Policy", value: "strict-origin-when-cross-origin" },
  { key: "Permissions-Policy", value: "camera=(), microphone=(), geolocation=(), payment=(), usb=()" },
  { key: "Cross-Origin-Opener-Policy", value: "same-origin" },
  { key: "Strict-Transport-Security", value: "max-age=63072000; includeSubDomains" },
];

const nextConfig: NextConfig = {
  reactStrictMode: true,
  poweredByHeader: false,
  async rewrites() {
    return backend ? [{ source: "/api/:path*", destination: `${backend}/:path*` }] : [];
  },
  async headers() {
    // Dev mode needs eval for hot reload, so the strict headers are production-only.
    return process.env.NODE_ENV === "production" ? [{ source: "/:path*", headers: securityHeaders }] : [];
  },
};

export default nextConfig;
