// This whole section is an authenticated, client-fetched view (token
// check + API call after mount) — it can't produce an instant static
// shell, and that's expected, not a bug. See Next.js's `instant` route
// segment docs (node_modules/next/dist/docs/.../instant.md): `instant`
// can't be set in a Client Component, so it lives here instead of in
// the page files themselves.
export const instant = false;

export default function DashboardLayout({ children }: { children: React.ReactNode }) {
  return children;
}
