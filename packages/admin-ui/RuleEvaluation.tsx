import { useState } from "react";
import { ClauseOriginal, type OriginalScope } from "./ClauseOriginal";
import type { SourceField } from "./clauseEvidence";
import { Facts } from "./console";

type Truth = "true" | "false" | "unproven";
type Predicate = {
  op: "string" | "integer";
  field: string;
  comparison:
    | "equals (case-insensitive)"
    | "matches wildcard (case-insensitive)"
    | "equals integer";
  expected: string;
  observed_status: "present" | "missing" | "withheld";
  observed?: string | number | (string | number)[] | null;
  source_field?: SourceField;
  truth: Truth;
};
type Condition =
  Predicate | { op: "and" | "or" | "not"; children: Condition[]; truth: Truth };
export type Match = {
  id: string;
  revision: string;
  detection_id: string;
  title?: string | null;
  explanation?: {
    status: "recorded_match" | "unavailable";
    reason?: string;
    rule_yaml?: string;
    rule_yaml_status?: "verified" | "size_limit" | "unverified";
    logsource?: { product?: string; category?: string; service?: string };
    condition?: Condition;
  };
};

function ObservedValue({ node }: { node: Predicate }) {
  if (node.observed_status === "withheld")
    return <>Value unavailable for display</>;
  if (node.observed_status === "missing")
    return <>Field absent from the recorded event</>;
  if (node.observed === undefined) return <>Value unavailable</>;
  const values = Array.isArray(node.observed) ? node.observed : [node.observed];
  if (!values.length) return <>Empty list</>;
  return (
    <>
      {values.map((value, index) => (
        <code key={index}>{value === "" ? '""' : String(value)}</code>
      ))}
    </>
  );
}
function MatchReason({ node }: { node: Condition }) {
  if ("children" in node) {
    if (node.op !== "not" && node.children.length === 1)
      return <MatchReason node={node.children[0]} />;
    const reason = {
      and: "The event satisfied each requirement in this group.",
      or: "At least one alternative held. The recorded match does not identify which one.",
      not: "The event matched because the condition inside the negation was false.",
    };
    return <p className="match-reason">{reason[node.op]}</p>;
  }
  const fieldNames: Record<string, string> = {
    "process.executable": "executable",
    "user.name": "user name",
    "process.pid": "process ID",
    "process.command_line": "command line",
  };
  const field = fieldNames[node.field] ?? node.field;
  if (
    node.truth !== "true" ||
    node.observed_status !== "present" ||
    node.observed == null
  )
    return (
      <p className="match-reason">
        This rule checks the {field}. The available event evidence is shown
        below.
      </p>
    );
  const pattern = node.comparison === "matches wildcard (case-insensitive)";
  if (Array.isArray(node.observed))
    return (
      <p className="match-reason">
        At least one recorded {field} value matched the{" "}
        {pattern ? "pattern" : "value"} required by this rule.
      </p>
    );
  return (
    <p className="match-reason">
      The {field} was{" "}
      <code>{node.observed === "" ? '""' : String(node.observed)}</code>,
      matching the{" "}
      {pattern
        ? "pattern"
        : node.field === "process.executable"
          ? "path"
          : "value"}{" "}
      required by this rule.
    </p>
  );
}
function RuleCondition({
  node,
  originals,
}: {
  node: Condition;
  originals?: OriginalScope;
}) {
  const [inspect, setInspect] = useState(false);
  const truth = {
    true: "Condition true",
    false: "Condition false",
    unproven: "Branch result unproven",
  }[node.truth];
  if ("children" in node) {
    const grouping = {
      and: "All of the following",
      or: "At least one of the following",
      not: "Negation of the following condition",
    }[node.op];
    return (
      <div className="condition-group">
        <p>
          <strong>{grouping}</strong> <small>{truth}</small>
        </p>
        <ul>
          {node.children.map((child, index) => (
            <li key={index}>
              <RuleCondition node={child} originals={originals} />
            </li>
          ))}
        </ul>
      </div>
    );
  }
  const operator = {
    "equals (case-insensitive)": "equals",
    "matches wildcard (case-insensitive)": "matches wildcard pattern",
    "equals integer": "equals integer",
  }[node.comparison];
  return (
    <div className="condition-leaf">
      <p>
        <code>{node.field}</code> {operator}{" "}
        <code>{node.expected === "" ? '""' : node.expected}</code>
        {node.op === "string" && " (case-insensitive)"}
        {node.comparison === "matches wildcard (case-insensitive)" && (
          <small className="wildcard-note">
            Whole-string pattern · * matches any number of characters, ? matches
            one. A backslash escapes a literal wildcard or backslash.
          </small>
        )}
      </p>
      <div className="observed-value">
        <span>Observed in event</span> <ObservedValue node={node} />
      </div>
      <small>{truth}</small>
      <details onToggle={(event) => setInspect(event.currentTarget.open)}>
        <summary>Inspect clause evidence · {node.field}</summary>
        {inspect && (
          <>
            <Facts
              values={{
                "Normalized field": node.field,
                "Observed value": <ObservedValue node={node} />,
                ...(node.source_field
                  ? {
                      "Mapped source field": node.source_field.name,
                      "Source field value": (
                        <code>{node.source_field.value}</code>
                      ),
                    }
                  : {}),
              }}
            />
            <p>
              {node.truth === "unproven"
                ? "The recorded match leaves this branch’s evaluation unresolved."
                : "The clause result is inferred from the recorded match and the rule’s logical condition."}
            </p>
            {originals ? (
              <ClauseOriginal
                key={originals.occurrence + originals.snapshot}
                scope={originals}
                field={node.source_field}
              />
            ) : (
              <p>
                The search projection contains normalized fields only. Original
                bytes are unavailable here.
              </p>
            )}
          </>
        )}
      </details>
    </div>
  );
}
export function RuleEvaluation({
  counts,
  matches,
  projection,
  limited,
  originals,
}: {
  counts: Record<string, number>;
  matches: Match[];
  projection: boolean;
  limited?: boolean;
  originals?: OriginalScope;
}) {
  return (
    <details open className="rule-evaluation">
      <summary>Rule evaluation</summary>
      <div className="outcomes">
        {Object.entries(counts)
          .filter(([, n]) => n > 0)
          .map(([key, count]) => (
            <span className={"count " + key} key={key}>
              {key.replaceAll("_", " ")} · {count}
            </span>
          ))}
      </div>
      {matches.map((match, i) => {
        const evidence = match.explanation;
        const source = evidence?.logsource;
        const scope = [source?.product, source?.category, source?.service]
          .filter(Boolean)
          .join(" · ")
          .replaceAll("_", " ");
        return (
          <article
            aria-label="Why this rule matched"
            tabIndex={-1}
            data-inspector="match"
            data-index={i}
            className="matched-rule"
            key={match.detection_id ?? i}
          >
            <h4>{match.title ?? "Matched rule " + (i + 1)}</h4>
            <p className="scope">
              {match.detection_id ? "Detection recorded" : "Match recorded"}
            </p>
            {evidence?.status === "recorded_match" && evidence.condition ? (
              <>
                <MatchReason node={evidence.condition} />
                <h5>Condition from the original rule</h5>
                <RuleCondition
                  node={evidence.condition}
                  originals={originals}
                />
              </>
            ) : (
              <p>
                {evidence?.reason ??
                  (limited && !evidence
                    ? "This event exceeded the explanation display limit."
                    : projection
                      ? "The search projection has no verified rule condition for this match."
                      : "The original rule condition is unavailable for this match.")}
              </p>
            )}
            {scope && <p className="scope">Rule applies to {scope}</p>}
            {evidence?.rule_yaml_status === "verified" && evidence.rule_yaml ? (
              <details>
                <summary>View original Sigma rule</summary>
                <pre className="original-log">{evidence.rule_yaml}</pre>
              </details>
            ) : (
              evidence?.rule_yaml_status && (
                <p className="scope">
                  {evidence.rule_yaml_status === "size_limit"
                    ? "The original Sigma rule exceeds the source display limit."
                    : "Verified original Sigma source is unavailable."}
                </p>
              )
            )}
            <details>
              <summary>Rule and detection identifiers</summary>
              <Facts
                values={{
                  "Rule ID": match.id,
                  Revision: match.revision,
                  Detection: match.detection_id,
                }}
              />
            </details>
          </article>
        );
      })}
      {counts.matched > matches.length && (
        <p>
          Individual rule details are unavailable for some recorded matches.
        </p>
      )}
      <details>
        <summary>All recorded counts</summary>
        <ul>
          {Object.entries(counts).map(([key, count]) => (
            <li key={key}>
              {key.replaceAll("_", " ")} · {count}
            </li>
          ))}
        </ul>
      </details>
    </details>
  );
}
