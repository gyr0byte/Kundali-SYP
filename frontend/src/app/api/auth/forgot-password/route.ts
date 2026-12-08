import { handlePasswordManagement } from "@/lib/auth/bff";

export async function POST(request: Request): Promise<Response> {
  return handlePasswordManagement(request, "forgot-password");
}
