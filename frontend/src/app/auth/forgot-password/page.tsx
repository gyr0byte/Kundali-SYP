import { Suspense } from "react";
import "../../account.css";
import { PasswordManagement } from "@/components/auth/PasswordManagement";

export default function ForgotPasswordPage() {
  return <Suspense><PasswordManagement mode="forgot" /></Suspense>;
}
