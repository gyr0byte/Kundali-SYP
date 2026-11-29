import type { Metadata } from "next";

export const metadata: Metadata = { robots: { index: false, follow: false } };

export default function AssistantPage() {
  return null; // The shared workspace renders this view with its authenticated chart context.
}
