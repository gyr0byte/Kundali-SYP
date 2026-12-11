import type { Metadata } from "next";
import { Suspense } from "react";
import "../operational.css";
import { AdminWorkspace } from "@/components/admin/AdminWorkspace";

export const metadata: Metadata = {
  title: "Admin console | Kundali",
  robots: { index: false, follow: false },
};

export default function AdminDashboard(props: PageProps<"/admin">) {
  return <Suspense><AdminEntry {...props} /></Suspense>;
}

async function AdminEntry({ searchParams }: PageProps<"/admin">) {
  const { lang } = await searchParams;
  const locale = lang === "ne" ? "ne" : "en";
  return <AdminWorkspace key={locale} initialLocale={locale} />;
}
