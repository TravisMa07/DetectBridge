export type SourceField = { name: string; value: string; contract: string };
type Span = { start: number; end: number };

function xmlValue(text: string) {
  const entities: Record<string, string> = {
    "&amp;": "&",
    "&lt;": "<",
    "&gt;": ">",
    "&apos;": "'",
    "&quot;": '"',
  };
  return text.replace(
    /&(?:amp|lt|gt|apos|quot);/g,
    (entity) => entities[entity],
  );
}

// These offsets describe literal source text in a verified preview. Accept only
// unambiguous field syntax from the source contracts explicitly handled here.
export function sourceSpan(
  text: string,
  field: SourceField,
  truncated: boolean,
): Span | null {
  if (truncated) return null;
  let span: Span | null = null;
  if (
    ["windows-security-4688-xml", "windows-sysmon-process-xml"].includes(
      field.contract,
    )
  ) {
    const body = text.replace(/^\uFEFF?<\?xml\s+[^<>?]*\?>/, "");
    if (body.includes("<!") || body.includes("<?") || !field.value) return null;
    const sections = [
      ...text.matchAll(/<EventData\s*>([\s\S]*?)<\/EventData\s*>/g),
    ];
    if (sections.length !== 1) return null;
    const section = sections[0];
    const pattern = /<Data\s+Name\s*=\s*(["'])([\w]+)\1\s*>([^<]*)<\/Data\s*>/g;
    const elements = [...section[0].matchAll(pattern)].filter(
      (m) => m[2] === field.name,
    );
    if (elements.length !== 1) return null;
    const element = elements[0];
    if (xmlValue(element[3]) !== field.value) return null;
    const start = section.index + element.index + element[0].indexOf(">") + 1;
    return { start, end: start + element[3].length };
  }
  if (
    field.contract === "openssh-authentication-p12a" &&
    field.name === "user"
  ) {
    const message =
      /(?:^| )\uFEFF?(?:Accepted|Failed) password for ([^ \r\n]+) from [^ \r\n]+ port [0-9]+ ssh2\n?$/.exec(
        text,
      );
    if (!message || message[1] !== field.value) return null;
    const start =
      message.index +
      message[0].indexOf(" password for ") +
      " password for ".length;
    return { start, end: start + field.value.length };
  }
  if (field.contract !== "linux-audit-execution-p12a" || field.name !== "exe")
    return null;
  const header = /^(?:node=[^\s]+ )?type=SYSCALL msg=audit\([\d.:]+\):/.exec(
    text,
  );
  if (!header) return null;
  const body = text.slice(header[0].length).replace(/\n$/, "");
  const tokens = / ([\w]+)=("[^"\r\n]*"|[^ "\r\n]+)/gy;
  let end = 0;
  for (const token of body.matchAll(tokens)) {
    end = token.index + token[0].length;
    if (token[1] !== field.name) continue;
    const raw = token[2];
    if (span || raw !== '"' + field.value + '"') return null;
    const start = header[0].length + end - raw.length + 1;
    span = { start, end: start + field.value.length };
  }
  return end === body.length ? span : null;
}
