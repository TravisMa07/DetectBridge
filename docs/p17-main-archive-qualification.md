# Main archive qualification after P17 integration

Main 4df0840 merged PR 73 including PR 74. In
[push attempt 1](https://github.com/TravisMa07/DetectBridge/actions/runs/48250087791)
the archive qualifier stopped at two_worker_core. The signed mixed-worker proof
had passed. The [retained archive evidence](https://github.com/TravisMa07/DetectBridge/actions/runs/48250087791/artifacts/16259640586)
shows a tagged event and manifest for rollback audit run ending in 203, both
with five members and timeout closure. The frozen fixture requires all six.
The two six-record admissions for that run took 35.883 and 36.788 seconds.
Those are controller elapsed times. Individual broker arrival intervals were
not recorded. The assembly deadline is 30 seconds. P17b replay qualification
and the subsequent preservation step were never reached. Issue 17 stays open.

## Qualification correction and expectations

Use the existing [qualification batch sender](p15b-batch-design.md) for the
multi-record synthetic groups in the archive core. The core exercises archive
and replay correctness on an independently specified complete group. Retain
ordinary admission for singleton cases. P16 separately exercises the production
publisher and late membership after real timeout. The original P15b2 ledger
records an earlier partial batch attempt. A partial/uncertain send must stop
this attempt without resending or falling back to another path.

Before implementation, the required cases are:

- A six-row source case invokes one batch send with the original ordered records.
  Each broker receipt feeds the existing oracle. A singleton invokes ordinary
  admission once. Supplied receipts cause no further sends.
- A failed batch propagates before registering any successful case or trying
  another publisher. The gate still requires original 42 admissions, 66 logical
  outputs, actual command attribution, six-member grouping and both replay modes.
- Native archive recovery and managed replay must pass on the corrected revision.
  Local selection checks alone do not qualify delivery timing. Separate owner
  authorization and actual merged-main verification are required for this change.

The local fixture-routing checks failed on the original sender choice and
passed after the correction. All 13 lifecycle archive component and gate tests,
targeted Ruff, and mypy passed. Native end-to-end qualification remains pending.
