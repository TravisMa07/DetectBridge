import assert from "node:assert/strict";
import { build } from "esbuild";
await build({
  entryPoints: ["clauseEvidence.ts"],
  outfile: "dist/test/clauseEvidence.mjs",
  platform: "node",
  format: "esm",
  bundle: true,
});
const { sourceSpan: spanInPreview } =
  await import("./dist/test/clauseEvidence.mjs");
const sourceSpan = (text, field) => spanInPreview(text, field, false);
const xml =
  '<Event><EventData><Data Name="TargetUserName">Alice</Data><Data Name="SubjectUserName">Alice</Data><Data Name="NewProcessId">0x10</Data></EventData></Event>';
const key = {
  contract: "windows-security-4688-xml",
  name: "SubjectUserName",
  value: "Alice",
};
const at = sourceSpan(xml, key);
assert.equal(at.start, xml.lastIndexOf("Alice"));
assert.equal(xml.slice(at.start, at.end), "Alice");
assert.equal(
  sourceSpan(xml, { ...key, name: "NewProcessId", value: "16" }),
  null,
);
assert.equal(
  sourceSpan(xml, { ...key, name: "NewProcessId", value: "0x10" }).start,
  xml.indexOf("0x10"),
);
assert.equal(
  sourceSpan(
    xml.replace(
      "</EventData>",
      '<Data Name="SubjectUserName">Alice</Data></EventData>',
    ),
    key,
  ),
  null,
);
assert.equal(sourceSpan("<!-- " + xml + " -->", key), null);
const audit =
  'type=SYSCALL msg=audit(1:1): syscall=59 comm="exe=decoy" exe="/usr/bin/whoami"';
const exe = {
  contract: "linux-audit-execution-p12a",
  name: "exe",
  value: "/usr/bin/whoami",
};
assert.equal(sourceSpan(audit, exe).start, audit.indexOf("/usr/bin/whoami"));
assert.equal(sourceSpan(audit.replace("SYSCALL", "PATH"), exe), null);
assert.equal(sourceSpan(audit + ' exe="/usr/bin/whoami"', exe), null);
assert.equal(
  sourceSpan(audit, { ...exe, name: "exe", value: "/bin/false" }),
  null,
);

assert.equal(spanInPreview(xml, key, true), null);
const declared = '<?xml version="1.0" encoding="UTF-8"?>' + xml;
assert.equal(sourceSpan(declared, key).start, declared.lastIndexOf("Alice"));
const ssh =
  "<86>1 - host sshd 4 - - Accepted password for ALICE from 192.0.2.3 port 22 ssh2\n";
const user = {
  contract: "openssh-authentication-p12a",
  name: "user",
  value: "ALICE",
};
assert.equal(sourceSpan(ssh, user).start, ssh.indexOf("ALICE"));
assert.equal(sourceSpan(ssh, { ...user, value: "alice" }), null);
