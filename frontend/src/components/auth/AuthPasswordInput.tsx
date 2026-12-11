"use client";

import { useState, type ComponentPropsWithoutRef } from "react";
import type { AuthMessages } from "@/lib/auth/ui-helpers";

export function AuthPasswordInput({ messages, fieldLabel, ...input }: Omit<ComponentPropsWithoutRef<"input">, "type"> & {
  messages: AuthMessages;
  fieldLabel: string;
}) {
  const [visible, setVisible] = useState(false);
  const action = visible ? messages.hidePassword : messages.showPassword;

  return (
    <div className="auth-password-input">
      <input {...input} type={visible ? "text" : "password"} spellCheck={false} autoCapitalize="none" />
      <button type="button" aria-controls={input.id} aria-label={`${action} (${fieldLabel})`}
        disabled={input.disabled} onClick={() => setVisible(!visible)}>
        {visible ? messages.hide : messages.show}
      </button>
    </div>
  );
}
