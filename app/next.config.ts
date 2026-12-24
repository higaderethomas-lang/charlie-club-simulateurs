import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  // `next dev` écrirait sinon un AGENTS.md dans le dépôt.
  agentRules: false,
  experimental: { agentUpgrade: false },
  poweredByHeader: false,
  turbopack: { root: __dirname },
};

export default nextConfig;
