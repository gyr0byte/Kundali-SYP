import type { Metadata } from "next";

export const metadata: Metadata = { robots: { index: false, follow: false } };

export default function UserReviewsPage() {
  return null; // The shared workspace renders My Reviews inside UserLayout with the active session context.
}
