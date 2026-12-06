import { handleAccountErasure } from "@/lib/auth/bff";

export async function DELETE(request: Request): Promise<Response> {
  return handleAccountErasure(request);
}
