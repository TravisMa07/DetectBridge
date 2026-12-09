# P18 operator administration contract and expectations

The numeric loopback management listener serves fixed, locally built HTML, JS
and CSS assets. All data operations require its existing bearer, Host and
Origin checks. Enter the credential in a labeled password field and keep it in
memory until refresh, rotation or disconnect. Use native buttons and labeled
inputs, keyboard submission and a focused error summary. The UI displays
read-only reviewed inputs. Editing rule content creates a new immutable input.

The worker accepts an optional private inbox containing reviewed mapped plan
and sample files named by SHA-256 of exact bytes. The browser supplies digests.
Paths, membership, authority, executor and signing remain worker-owned.
Use the lifecycle profile's plan and suite byte limits. Job envelopes retain
the existing 4096-byte cap. The UI uses the same POST /v1/jobs and GET
/v1/jobs/{id} contract as other clients. New operation arguments are:

| Operation | Required arguments | Durable result |
| --- | --- | --- |
| inspect_source | plan_sha256 | Source and mapping identities, profile compatibility, blocking input and computed bundle digest |
| import_candidate | plan_sha256 | Immutable bundle and import receipt |
| test_candidate | bundle_sha256, suite_sha256 | Lifecycle outcome and exact per-case evaluator report |
| stage_candidate | bundle_sha256 | Stage receipt |
| inspect_candidate | bundle_sha256 | Current journal flags |
| prepare_candidate | bundle_sha256, action (activate or rollback), deployment_id, expected_revision and expected_command_sha256 from inspection | Prepared command and expected signed deployment head for submission |

Validation, explicit publication and rollback reuse P17 operations. Preparation
captures the observed signed head and provisioned membership, and compares the
local preparation revision at commit. Recover the original prepared result and
its head after interruption. Remember job UUID and pending request/key in tab
session storage. Reuse a key for the same uncertain request, allocate a fresh
key for a changed request. Poll exact job UUIDs and identify queued work as
waiting for dispatch. Keep failures and incomplete worker proofs visible.

## Frozen browser expectations

1. Use the P15 reviewed synthetic rule and mapped plan. Its declared source and
   matching profile permit import. Removing mappings or changing the store
   profile identifies the missing or incompatible input. Imported closure
   verifies against original plan bytes, YAML, provenance and license.
2. Validate the closure and use the independently declared eligible matched and
   unmatched cases in the P15 suite. A deliberate expectation mismatch produces
   a failed report and stage rejection. The original suite yields two expected
   decisions and permits explicit staging. Signed head stays fixed until publish.
3. Queue publication before dispatch. Withhold both durable acknowledgments,
   then deliver one and then the other. Display queued, pending, partial and
   converged in order with the controller's exact digest, revision and worker
   incarnations. Reject stale heads and rejected workers. Rolling back to a
   previously published compatible bundle increases the signed revision.
4. A wrong credential creates zero jobs or lifecycle records. Dropping an
   accepted response then retrying creates one job. Refresh and credential
   re-entry recover that job. Submit each form by keyboard and focus its error
   on invalid input. Unavailable workers leave an identifiable unfinished job.

P19 owns investigation, dashboards and launching replay. Owner acceptance,
authorization to merge and actual merged-main CI remain distinct gates.
