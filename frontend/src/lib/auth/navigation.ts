const DEFAULT_POST_LOGIN_PATH = "/user";

const PERMITTED_POST_LOGIN_EXACT_PATHS = new Set([
  "/", "/user", "/user/assistant", "/user/reviews", "/user/transits", "/user/notifications",
  "/user/history", "/user/milan", "/user/panchang", "/admin", "/astrologer", "/privacy",
  "/privacy/password",
]);

const EMAIL_PATTERN = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

export const PASSWORD_MIN_LENGTH = 10;
export const PASSWORD_MAX_LENGTH = 128;

/**
 * Validates and normalizes post-login redirect destinations strictly to permitted
 * internal application paths, rejecting external, protocol-relative, backslash,
 * control-character, or encoded-bypass inputs.
 */
function validatePostLoginRedirect(rawRedirect?: string | null): string | null {
  if (typeof rawRedirect !== "string") {
    return null;
  }
  const trimmed = rawRedirect.trim();
  if (!trimmed) {
    return null;
  }

  // Reject ASCII control characters, backslashes, or non-leading-slash / protocol-relative paths early.
  if (
    /[\u0000-\u001f\u007f]/.test(trimmed) ||
    trimmed.includes("\\") ||
    !trimmed.startsWith("/") ||
    trimmed.startsWith("//")
  ) {
    return null;
  }

  // Reject malformed or obfuscated encodings (e.g. %5c backslash, %2f%2f, scheme colons, control chars).
  let current = trimmed;
  for (let pass = 0; pass < 2; pass += 1) {
    let decoded: string;
    try {
      decoded = decodeURIComponent(current);
    } catch {
      return null;
    }
    if (/[\u0000-\u001f\u007f]/.test(decoded) || decoded.includes("\\") || decoded.startsWith("//")) {
      return null;
    }
    if (decoded === current) {
      break;
    }
    current = decoded;
  }

  // Disallow literal %2f / %5c tricks in the raw pathname segment before query/hash.
  const rawPathSegment = trimmed.split(/[?#]/, 1)[0] ?? "";
  if (/%2f|%5c/i.test(rawPathSegment) || rawPathSegment.includes(":")) {
    return null;
  }

  let parsed: URL;
  try {
    parsed = new URL(trimmed, "https://kundali.local");
  } catch {
    return null;
  }

  if (parsed.origin !== "https://kundali.local" || parsed.username || parsed.password) {
    return null;
  }

  const normalizedPath = parsed.pathname;
  if (!PERMITTED_POST_LOGIN_EXACT_PATHS.has(normalizedPath)) {
    return null;
  }

  return `${normalizedPath}${parsed.search}${parsed.hash}`;
}

export function resolveSafePostLoginRedirect(rawRedirect?: string | null): string {
  return validatePostLoginRedirect(rawRedirect) ?? DEFAULT_POST_LOGIN_PATH;
}

export const workspacePaths = { personal: "/user", professional: "/astrologer", admin: "/admin" } as const;
export type Workspace = keyof typeof workspacePaths;
export type WorkspaceIntent = Exclude<Workspace, "admin">;

export function canOpenProfessionalWorkspace(role: string, approved: boolean): boolean {
  return role === "admin" || (role === "astrologer" && approved);
}

export function needsProfessionalStanding(
  role: string,
  intent: WorkspaceIntent | null,
  rawRedirect: string | null,
): boolean {
  const destination = validatePostLoginRedirect(rawRedirect);
  return role === "astrologer" && (destination
    ? destination.split(/[?#]/, 1)[0] === workspacePaths.professional
    : intent !== "personal");
}

export function resolveWorkspaceDestination({
  role, approved, intent, rawRedirect, locale,
}: {
  role: string;
  approved: boolean;
  intent: WorkspaceIntent | null;
  rawRedirect: string | null;
  locale: "en" | "ne";
}): string {
  const destination = validatePostLoginRedirect(rawRedirect);
  const path = destination?.split(/[?#]/, 1)[0];
  const canOpenProfessional = canOpenProfessionalWorkspace(role, approved);
  const professional = canOpenProfessional ? workspacePaths.professional : "/astrologer?view=application";
  const home = role === "admin" ? workspacePaths.admin
    : canOpenProfessional ? workspacePaths.professional : workspacePaths.personal;
  let href: string;
  if (path === workspacePaths.admin && role !== "admin") {
    href = "/user?workspace=restricted";
  } else if (destination && path === workspacePaths.professional) {
    href = canOpenProfessional ? destination : professional;
  } else {
    href = destination ?? (intent === "professional" ? professional
      : intent === "personal" ? workspacePaths.personal : home);
  }
  if (locale === "en") return href;
  const url = new URL(href, "https://kundali.local");
  if (!url.searchParams.has("lang")) url.searchParams.set("lang", locale);
  return `${url.pathname}${url.search}${url.hash}`;
}

export function authIntentHref(
  path: "/login" | "/register",
  intent: WorkspaceIntent | null,
  locale: "en" | "ne",
  registered = false,
): string {
  const params = new URLSearchParams();
  if (registered) params.set("registered", "1");
  if (intent === "professional" || (registered && intent === "personal")) params.set("workspace", intent);
  if (locale === "ne") params.set("lang", locale);
  return params.size ? `${path}?${params}` : path;
}

export type LoginValidationErrorKey = "emailInvalid" | "passwordRequired";
export type RegisterValidationErrorKey =
  | "emailInvalid"
  | "passwordTooShort"
  | "passwordTooLong"
  | "passwordMismatch";

export function validateRecoveryEmail(email: string): boolean {
  return EMAIL_PATTERN.test(email.trim());
}

export function validateNewPassword(
  password: string,
  confirmation: string,
): Exclude<RegisterValidationErrorKey, "emailInvalid"> | null {
  const length = [...password].length;
  if (length < PASSWORD_MIN_LENGTH) return "passwordTooShort";
  if (length > PASSWORD_MAX_LENGTH) return "passwordTooLong";
  return password === confirmation ? null : "passwordMismatch";
}

export function validateLoginInputs(email: string, password: string): {
  email: string;
  errorKey: LoginValidationErrorKey | null;
} {
  const normalizedEmail = email.trim();
  if (!EMAIL_PATTERN.test(normalizedEmail)) {
    return { email: normalizedEmail, errorKey: "emailInvalid" };
  }
  if (password.length === 0) {
    return { email: normalizedEmail, errorKey: "passwordRequired" };
  }
  return { email: normalizedEmail, errorKey: null };
}

export function validateRegistrationInputs(
  email: string,
  password: string,
  confirmPassword: string
): {
  email: string;
  errorKey: RegisterValidationErrorKey | null;
} {
  const normalizedEmail = email.trim();
  if (!EMAIL_PATTERN.test(normalizedEmail)) {
    return { email: normalizedEmail, errorKey: "emailInvalid" };
  }
  if (password.length < PASSWORD_MIN_LENGTH) {
    return { email: normalizedEmail, errorKey: "passwordTooShort" };
  }
  if (password.length > PASSWORD_MAX_LENGTH) {
    return { email: normalizedEmail, errorKey: "passwordTooLong" };
  }
  if (password !== confirmPassword) {
    return { email: normalizedEmail, errorKey: "passwordMismatch" };
  }
  return { email: normalizedEmail, errorKey: null };
}
