import type { Metadata } from "next";

export const metadata: Metadata = { robots: { index: false, follow: false } };

export default function TransitsPage() {
  return null; // The user layout supplies the current saved chart and session context.
}
