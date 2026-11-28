/** @type {import('next').NextConfig} */
const nextConfig = {
  reactStrictMode: true,
  // Local/standalone hosting uses .next/standalone. Vercel uses its native
  // Next.js builder, so skip standalone output there.
  output: process.env.VERCEL ? undefined : "standalone",
};

module.exports = nextConfig;
