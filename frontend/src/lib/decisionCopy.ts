import type { Decision, GraphNode, ReviewDetail } from "@/lib/schemas";

export function decisionCopy(decision: Decision, incoming?: GraphNode | null, previous?: GraphNode | null) {
  const claim = incoming ?? previous;
  const field = claim?.predicate.replaceAll("_", " ");
  const topic = claim ? `${claim.subject} · ${field}` : "";
  const value = incoming?.object;
  const oldValue = previous?.object;
  const values = value && oldValue ? { value, oldValue } : null;

  switch (decision.action) {
    case "INSERT":
      return { title: "New claim recorded", description: value && topic
        ? `Recorded ${value} for ${topic}. There was no earlier claim to update.`
        : "Recorded a new claim. There was no earlier claim to update." };
    case "REINFORCE":
      return { title: "Existing claim supported", description: value || oldValue
        ? `The new evidence agreed with ${value ?? oldValue}, raising its confidence.`
        : "The new evidence agreed with the existing claim, raising its confidence." };
    case "REPLACE":
      return { title: "Previous claim replaced", description: values && topic
        ? `Changed ${topic} from ${values.oldValue} to ${values.value}. The old value is kept in history.`
        : "The new claim took precedence. The earlier claim is kept in history." };
    case "MODIFY":
      return { title: "Existing claim refined", description: values
        ? `Updated ${values.oldValue} to ${values.value} to reflect more specific evidence.`
        : "The new evidence added detail to the existing claim." };
    case "COEXIST": {
      const describe = (node: GraphNode) => {
        const scope = Object.entries(node.scope).map(([key, value]) => `${key}=${String(value)}`).join(", ");
        return scope ? `${node.object} (${scope})` : node.object;
      };
      return { title: "Both claims kept", description: incoming && previous
        ? `Kept ${describe(incoming)} and ${describe(previous)} because they apply in different contexts.`
        : "The claims apply in different contexts, so both remain in memory." };
    }
    case "REJECT":
      return { title: "Incoming claim rejected", description: values
        ? `Rejected ${values.value} and kept ${values.oldValue}.`
        : "The incoming claim wasn’t accepted as the current record." };
    case "QUARANTINE":
      return { title: "Held for review", description: decision.conflict_type === "POISON_SUSPECT"
        ? `${value ? `${value} was` : "The incoming claim was"} flagged as potentially unreliable and is waiting for a review.`
        : `${value ? `${value} was` : "The incoming claim was"} held for review because the evidence didn’t support a clear decision.` };
    default:
      return { title: "Decision recorded", description: "MemoryMesh compared the update with the existing evidence." };
  }
}

export function reviewCopy(item: ReviewDetail): string {
  switch (item.kind) {
    case "POISON":
      return "The incoming claim was flagged as potentially unreliable. Check the source before accepting it.";
    case "RECHECK":
      return "A claim this one depends on changed. Check whether the original claim still holds.";
    default:
      return "The sources disagree and neither claim clearly takes precedence. Compare the evidence before deciding.";
  }
}

export function trustChangeCopy(source: string, before: number, after: number): string {
  if (after === before) return `Trust in ${source} stayed the same.`;
  return `${source} will carry ${after > before ? "more" : "less"} weight in future decisions.`;
}
