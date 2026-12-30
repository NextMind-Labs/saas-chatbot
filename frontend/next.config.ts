import type { NextConfig } from "next";

const dev = process.env.NODE_ENV === "development";
const api = process.env.API_URL ?? "http://127.0.0.1:8000";

const config: NextConfig = {
  // The site is exported as plain files and served by FastAPI: one origin, and no Node
  // process taking memory from the language model on the server.
  output: dev ? undefined : "export",
  trailingSlash: true,
  skipTrailingSlashRedirect: true,
  compress: false, // `next dev` would otherwise hold back streamed answers
  poweredByHeader: false,
  experimental: { globalNotFound: true },
  ...(dev && {
    rewrites: async () => [{ source: "/api/:path*", destination: `${api}/api/:path*` }],
  }),
};

export default config;
