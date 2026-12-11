"use client";

import { useRouter, useSearchParams } from "next/navigation";
import React, { useCallback } from "react";
import { LoginForm } from "@/components/auth/LoginForm";
import { RegisterForm } from "@/components/auth/RegisterForm";
import type { AuthLocale, AuthMessages } from "@/lib/auth/ui-helpers";

interface RouteViewProps {
  messagesByLocale: Record<AuthLocale, AuthMessages>;
}

export function LoginRouteView({ messagesByLocale }: RouteViewProps) {
  const router = useRouter();
  const searchParams = useSearchParams();
  const locale = searchParams.get("lang") === "ne" ? "ne" : "en";
  const redirectParam = searchParams.get("redirect") ?? searchParams.get("next");
  const registeredParam = searchParams.get("registered");
  const workspace = searchParams.get("workspace");
  const intent = workspace === "professional" || workspace === "personal" ? workspace : null;

  const handleNavigate = useCallback(
    (href: string) => {
      router.replace(href);
    },
    [router]
  );

  return (
    <LoginForm
      key={`${locale}:${intent}`}
      initialLocale={locale}
      initialIntent={intent}
      messagesByLocale={messagesByLocale}
      redirectParam={redirectParam}
      registeredParam={registeredParam}
      onNavigate={handleNavigate}
    />
  );
}

export function RegisterRouteView({ messagesByLocale }: RouteViewProps) {
  const router = useRouter();
  const searchParams = useSearchParams();
  const locale = searchParams.get("lang") === "ne" ? "ne" : "en";
  const intent = searchParams.get("workspace") === "professional" ? "professional" : "personal";
  const handleNavigate = useCallback(
    (href: string) => {
      router.replace(href);
    },
    [router]
  );

  return <RegisterForm key={`${locale}:${intent}`} initialLocale={locale} initialIntent={intent}
    messagesByLocale={messagesByLocale} onNavigate={handleNavigate} />;
}
