// The only setting the website needs: where the ClaimJit API lives. It is public
// (shipped to the browser), so it must never hold a secret. next.config.ts stops
// a production build that's missing it, so the live site can't silently point at
// a developer's laptop.
export const API_URL = (process.env.NEXT_PUBLIC_API_URL || "http://127.0.0.1:8000").replace(/\/$/, "");

// Pull the API's plain-language error message out of a failed response.
export async function errorMessage(res: Response): Promise<string> {
  try {
    const body = await res.json();
    if (typeof body?.detail === "string") return body.detail;
  } catch {
    // not JSON
  }
  return `The server returned an error (${res.status}).`;
}

export const UNREACHABLE =
  "Couldn't reach the Prevo server. If it has been idle it can take about 30 seconds to wake up, so try again shortly.";
