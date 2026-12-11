"use client";

import { useId } from "react";
import type { WorkspaceIntent } from "@/lib/auth/navigation";
import type { AuthMessages } from "@/lib/auth/ui-helpers";

export function AuthWorkspaceChoice({ intent, onChange, messages, registering, disabled }: {
  intent: WorkspaceIntent | null;
  onChange: (intent: WorkspaceIntent) => void;
  messages: AuthMessages;
  registering?: boolean;
  disabled: boolean;
}) {
  const id = useId();
  const choices = [
    {
      value: "personal" as const,
      label: registering ? messages.personalRegistration : messages.personalChoice,
      description: messages.personalDescription,
    },
    {
      value: "professional" as const,
      label: registering ? messages.professionalRegistration : messages.professionalChoice,
      description: registering ? messages.professionalRegistrationDescription : messages.professionalDescription,
    },
  ];
  return (
    <fieldset className="auth-workspace-choice" disabled={disabled}>
      <legend>{registering ? messages.registrationIntentLabel : messages.loginIntentLabel}</legend>
      <div className="auth-workspace-options">
        {choices.map(({ value, label, description }) => (
          <label key={value} className="auth-workspace-option">
            <input type="radio" name="workspace" value={value} checked={intent === value}
              aria-labelledby={`${id}-label-${value}`} aria-describedby={`${id}-description-${value}`}
              onChange={() => onChange(value)} />
            <span>
              <span className="auth-workspace-option-title" id={`${id}-label-${value}`}>{label}</span>
              <span className="auth-workspace-option-description" id={`${id}-description-${value}`}>{description}</span>
            </span>
          </label>
        ))}
      </div>
    </fieldset>
  );
}
