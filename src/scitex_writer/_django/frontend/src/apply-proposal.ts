import { apiPost } from "./api";
import { pageWord } from "./page-word";

export function applyProposal(id: string, version?: string): Promise<{
  id: string;
  state: string;
  applied_to_draft?: boolean;
}> {
  const body = { id, decision: "apply", holder: pageWord(), version };
  return apiPost("api/proposals", body, AbortSignal.timeout(20000), { method: "PATCH" });
}
