"use client";

import { useLayoutEffect } from "react";

export function useDocumentLanguage(locale: "en" | "ne") {
  useLayoutEffect(() => {
    const root = document.documentElement;
    const previousLanguage = root.lang;
    root.lang = locale;
    return () => {
      root.lang = previousLanguage;
    };
  }, [locale]);
}

export function DocumentLanguage({ locale }: { locale: "en" | "ne" }) {
  useDocumentLanguage(locale);
  return null;
}
