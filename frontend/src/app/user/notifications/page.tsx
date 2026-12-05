import type { Metadata } from "next";

export const metadata: Metadata = { robots: { index: false, follow: false } };

export default function NotificationsPage() {
  return null; // The user layout supplies the authenticated inbox and language switcher.
}
