import type { NextConfig } from "next";

const apiOrigin = new URL(process.env.TODO_API_ORIGIN ?? "http://127.0.0.1:8000").origin;

const config: NextConfig = {
  async rewrites() {
    return [
      {
        source: "/api/event/:path*",
        destination: `${apiOrigin}/api/event/:path*`,
      },
      {
        source: "/api/todos/:path*",
        destination: `${apiOrigin}/api/todos/:path*`,
      },
    ];
  },
};

export default config;
