import { Suspense } from "react";
import "../../account.css";
import { PasswordManagement } from "@/components/auth/PasswordManagement";

export default function ResetPasswordPage() {
  return <Suspense><PasswordManagement mode="reset" /></Suspense>;
}
