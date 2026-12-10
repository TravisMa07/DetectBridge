import type { EventDetail } from "./Events";
import type { Match } from "./RuleEvaluation";

type Condition = NonNullable<NonNullable<Match["explanation"]>["condition"]>;

function ruleFields(condition: Condition | undefined, fields: Set<string>) {
  if (!condition) return;
  if ("children" in condition) {
    for (const child of condition.children) ruleFields(child, fields);
  } else fields.add(condition.field);
}

function occurrenceFields(event: EventDetail) {
  const fields = new Map<string, unknown>();
  function visit(group: Record<string, unknown>, prefix: string) {
    for (const [key, value] of Object.entries(group)) {
      const name = prefix + key;
      if (value !== null && typeof value === "object" && !Array.isArray(value))
        visit(value as Record<string, unknown>, name + ".");
      else fields.set(name, value);
    }
  }
  visit(event.normalized ?? {}, "");
  for (const [key, count] of Object.entries(event.counts))
    fields.set("Outcome · " + key.replaceAll("_", " "), count);
  return fields;
}

export function comparisonRows(first: EventDetail, second: EventDetail) {
  const referenced = new Set<string>();
  for (const event of [first, second])
    for (const match of event.matches)
      ruleFields(match.explanation?.condition, referenced);
  const left = occurrenceFields(first);
  const right = occurrenceFields(second);
  const fields = new Set([...referenced, ...left.keys(), ...right.keys()]);
  return Array.from(fields, (field) => ({
    field,
    first: left.get(field),
    second: right.get(field),
    same: JSON.stringify(left.get(field)) === JSON.stringify(right.get(field)),
    ruleField: referenced.has(field),
  })).sort(
    (a, b) =>
      Number(b.ruleField) - Number(a.ruleField) ||
      a.field.localeCompare(b.field),
  );
}
