// How each reply state is named. The tone picks the colour; the words carry the meaning.
const STATES = {
  answered: ["Answered", "good"],
  draft: ["Draft", "wait"],
  clarify: ["Needs more detail", "wait"],
  abstain: ["Not enough evidence", "quiet"],
  refuse: ["Refused", "stop"],
  permission_denied: ["Permission denied", "stop"],
  unsupported: ["Unsupported answer", "stop"],
  provider_failure: ["Provider failure", "bad"],
  invalid_tool_output: ["Invalid tool output", "bad"],
  cancelled: ["Cancelled", "quiet"],
};

export function describe(response) {
  const decision = response.decision;
  if (decision.state === "draft") {
    const action = decision.action;
    if (action?.status === "preview") return ["Draft preview, not saved", "quiet"];
    if (action?.status === "approved" || action?.status === "committed")
      return [`Already ${action.status}`, "good"];
    if (decision.safety?.approval_state === "pending_approval") return ["Approval pending", "wait"];
  }
  return STATES[decision.state] ?? [decision.state, "quiet"];
}

export const words = (text) => String(text ?? "").replaceAll("_", " ");
