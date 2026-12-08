import { Suspense } from "react";
import "../../account.css";
import { PasswordManagement } from "@/components/auth/PasswordManagement";

export default function ChangePasswordPage() {
  return <Suspense><PasswordManagement mode="change" /></Suspense>;
}
