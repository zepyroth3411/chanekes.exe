import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  async rewrites() {
    return [
      { source: "/api/roads", destination: "http://127.0.0.1:8000/roads" },
      { source: "/api/roads/:path*", destination: "http://127.0.0.1:8000/roads/:path*" },
      { source: "/api/events", destination: "http://127.0.0.1:8000/events" },
      { source: "/api/events/:path*", destination: "http://127.0.0.1:8000/events/:path*" },
      { source: "/api/health", destination: "http://127.0.0.1:8000/health" },
    ];
  },
};
export default nextConfig;
