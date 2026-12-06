import { apiRequest, type ApiClientConfig } from "./client";

const exportFilename = "kundali-account-export.json";

export function requestAccountExport(config: ApiClientConfig, signal: AbortSignal): Promise<Blob> {
  return apiRequest("/me/export", {
    config,
    signal,
    async readSuccess(response) {
      const mimeType = response.headers.get("Content-Type")?.split(";")[0].trim().toLowerCase();
      if (response.status !== 200 || mimeType !== "application/json") throw new Error("Invalid export response");
      return response.blob();
    },
  });
}

export function downloadAccountExport(blob: Blob): void {
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  try {
    link.href = url;
    link.download = exportFilename;
    document.body.append(link);
    link.click();
  } finally {
    link.remove();
    // Yield to the browser's download handling before releasing the attachment.
    window.setTimeout(() => URL.revokeObjectURL(url), 1000);
  }
}
