"""Execute a browser selection against the exact P15b2 export used to preview it.

P15b2 run specifications hash lifecycle_replay.py itself. Keep its legacy entry
point byte-identical for pending P17 jobs. This entry point owns the additional
preview binding and delegates graph checks, selection, evaluation and durable
publication to the existing executors.
"""

import shutil
from pathlib import Path

import current_replay
import historical
import lifecycle_archive_graph
import lifecycle_replay as executor
from archive_profiles import PINS


def require_prefix(observed, expected):
    if observed != expected:
        raise ValueError("replay_preview_changed")


def replay(config, run_id, request, prefix, preview_digest):
    executor.validate(request)
    executor.require(
        executor.canonical_uuid(run_id) and run_id != request["original_run_id"], "run_identity"
    )
    with executor.workspace(config.workspace) as root:
        stage = historical.partial(root)
        try:
            reader = stage / "reader.jar"
            reader_bytes = historical.read(config.reader, 128 * historical.MIB)
            executor.require(
                historical.sha(reader_bytes) == config.reader_sha256, "reader_identity"
            )
            historical.reserve(root, len(reader_bytes) + historical.MIB)
            historical.write(reader, reader_bytes)
            del reader_bytes
            header, rows, objects, graph = executor.snapshot(root, stage, config.archive, reader)
            # The graph and the executor both use this one immutable export.
            require_prefix(
                historical.sha(historical.read(stage / "export.ndjson", 128 * historical.MIB)),
                prefix,
            )
            for command in graph["commands"].values():
                executor.require(
                    all(
                        run_id not in member["assigned_runs"] for member in command["registrations"]
                    ),
                    "run_reuse",
                )
            manifest = header["manifest"]
            units = executor.selected(request, manifest, rows, graph)
            historical.install(root, objects / PINS["producer"], PINS["producer"])
            for role, jar, verify in (
                ("historical", config.historical_jar, historical.verify_executor),
                ("current", config.current_jar, current_replay.verify_executor),
            ):
                verify(historical.install(root, historical.safe(jar), PINS[role]))
            manifest_digest = executor.digest(manifest)
            selection = executor.digest(
                dict(
                    worker_id=request["worker_id"],
                    original_run_id=request["original_run_id"],
                    units=request["units"],
                    archive_manifest_sha256=manifest_digest,
                )
            )
            spec = dict(
                version=executor.VERSION,
                mode=request["mode"],
                request=request,
                run_id=run_id,
                archive=str(config.archive),
                workspace=str(root),
                heads=header["heads"],
                selection_sha256=selection,
                archive_prefix_sha256=prefix,
                preview_sha256=preview_digest,
                request_sha256=executor.digest(request),
                archive_manifest_sha256=manifest_digest,
                historical_sha256=PINS["historical"],
                current_sha256=PINS["current"],
                producer_sha256=PINS["producer"],
                archive_reader_sha256=config.reader_sha256,
                controller_sha256=historical.sha(Path(executor.__file__).read_bytes()),
                preview_controller_sha256=historical.sha(Path(__file__).read_bytes()),
                graph_sha256=historical.sha(Path(lifecycle_archive_graph.__file__).read_bytes()),
                graph_signature_helper_sha256=historical.sha(
                    (historical.ROOT / "tools/LifecycleArchiveSignatures.java").read_bytes()
                ),
                image=PINS["image"],
            )
            dest = root / "runs" / run_id
            resume = dest.exists()
            if resume:
                executor.require(historical.verified(dest / "run.json") == spec, "resume_binding")
            originals = stage / "registered-originals"
            originals.mkdir(mode=0o700)
            for item in manifest["objects"]:
                if item["kind"] == "original":
                    (objects / item["sha256"]).rename(originals / item["sha256"])
            results = executor.generated_results(
                root, stage, originals, graph, request, selection, run_id, units
            )
            prepared = executor.stage_results(root, stage, request["mode"], results)
            return executor.publish_results(root, spec, resume, prepared)
        finally:
            shutil.rmtree(stage)
            historical.sync(root)
