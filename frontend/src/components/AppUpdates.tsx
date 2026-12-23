"use client";

import { useEffect, useState } from "react";

export function AppUpdates() {
  const [waiting, setWaiting] = useState(false);
  useEffect(() => {
    if (!window.isSecureContext || !("serviceWorker" in navigator)) return;
    const controller = new AbortController();
    const options = { signal: controller.signal };
    navigator.serviceWorker.register("/sw.js", { updateViaCache: "none" }).then(reg => {
      const check = () => {
        if (reg.waiting && navigator.serviceWorker.controller) setWaiting(true);
      };
      const watch = () => reg.installing?.addEventListener("statechange", check, options);
      reg.addEventListener("updatefound", watch, options);
      window.addEventListener("online", () => void reg.update().catch(() => {}), options);
      watch();
      check();
    }).catch(() => {});
    return () => controller.abort();
  }, []);
  return waiting ? (
    <p role="status" className="bg-[#111219] text-[#edbd7e] p-3 text-center">
      Update ready. Close all Kundali windows and reopen.{" "}
      <span lang="ne">अद्यावधिक तयार छ। कुण्डलीका सबै विन्डो बन्द गरेर फेरि खोल्नुहोस्।</span>
    </p>
  ) : null;
}
