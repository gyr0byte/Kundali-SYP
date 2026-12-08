import { Suspense } from "react";
import "../account.css";
import { cookies } from "next/headers";
import { AccountDeletionReceipt } from "@/components/auth/AccountDeletionReceipt";
import { ERASURE_RECEIPT_COOKIE } from "@/lib/auth/bff";

async function Receipt({ searchParams }: Pick<PageProps<"/account-deleted">, "searchParams">) {
  const [params, jar] = await Promise.all([searchParams, cookies()]);
  return <AccountDeletionReceipt locale={params.lang === "ne" ? "ne" : "en"} confirmed={jar.get(ERASURE_RECEIPT_COOKIE)?.value === "1"} />;
}

export default function AccountDeletedPage({ searchParams }: PageProps<"/account-deleted">) {
  return <Suspense><Receipt searchParams={searchParams} /></Suspense>;
}
