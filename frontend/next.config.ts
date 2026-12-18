import type { NextConfig } from "next";

// Fail a production deploy early if the API address isn't configured, instead of
// shipping a site whose demo calls http://127.0.0.1:8000.
if (process.env.VERCEL_ENV === "production" && !process.env.NEXT_PUBLIC_API_URL) {
  throw new Error(
    "NEXT_PUBLIC_API_URL is not set. Add it in Vercel → Project → Settings → Environment Variables " +
      "(e.g. https://claimwise-e9zc.onrender.com) and redeploy."
  );
}

const nextConfig: NextConfig = {};

export default nextConfig;
