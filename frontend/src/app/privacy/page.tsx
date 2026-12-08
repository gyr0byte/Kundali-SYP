import { Suspense } from "react";
import "../account.css";
import { PrivacyWorkspace } from "@/components/auth/PrivacyWorkspace";

export default function PrivacyPage() {
  return <Suspense><PrivacyWorkspace /></Suspense>;
}
