import type { Metadata } from "next";
import { Suspense } from "react";
import "../operational.css";
import { AstrologerWorkspace } from "@/components/astrologer/AstrologerWorkspace";

export const metadata: Metadata = {
  title: "Astrologer Workspace | Kundali",
  robots: { index: false, follow: false },
};

export default function AstrologerDashboard(props: PageProps<"/astrologer">) {
  return <Suspense><AstrologerEntry {...props} /></Suspense>;
}

async function AstrologerEntry({ searchParams }: PageProps<"/astrologer">) {
  const { lang, view } = await searchParams;
  const locale = lang === "ne" ? "ne" : "en";
  const showApplication = view === "application";
  return <AstrologerWorkspace key={`${locale}:${showApplication}`} initialLocale={locale}
    showApplication={showApplication} />;
}
