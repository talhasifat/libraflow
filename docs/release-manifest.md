# Complete publication manifests | CD-02

**Local implementation only.** Jenkins has not run this stage. No operational seed, promotion, application pull credentials or deployment is included. The current CI job must remain serialized. The only automatic writer is the protected main job. Operator maintenance requires an idle job with scheduling held and separate authorization.

## Contract

[Schema version 1](../jenkins/release-manifest.schema.json) fixes six keys. Five applications are eligible for DEV and PROD. Loan Export shares the Loan Service repository, uses `exporter-git-<source revision>`, and is PROD-only with a pending separate decision. The other tags use `git-<source revision>`. Only a future environment-specific approval record can authorize promotion. No generated candidate records an environment as tested or deployed.

The candidate records the full checkout SHA and Jenkins job/build. Its chart tree and SHA-256 hashes of base, DEV, PROD and exporter values come from Git objects at that revision. Rendered settings, credentials, dynamic inputs and cluster state are outside this identity. The manifest validator reads the JSON schema on each program invocation. Its standard-library validator supports the exact subset used by the file and rejects unknown keywords. Semantic validation additionally enforces component-specific tags, repository mapping, digest references, eligibility, inventory and provenance.

For a selected component, publication checks the local candidate and source labels, repository immutability, exact tag and raw ECR manifest. A callback journals the verified row and original ECR response fields before writing its workspace ledger row. Generation compares the expected selection, zero-length Trivy reports, raw ECR manifest hash, embedded config digest and exact workspace ledger. A registry reference ends in the **manifest** digest. A config digest identifies the configuration inside that manifest. Each publication record hash covers one canonical ledger row. Security evidence hashes cover the recorded report names, byte counts and Trivy metadata. The publisher relies on the existing strict pipeline gate for exit status and database age. A checksum does not prove who wrote the input.

The generator starts with the trusted parent's six entries and replaces exactly those in the verified selection. Inherited images retain source, tag, digest, build number and security evidence. Each child links to its parent checksum. Build order must increase. The root has a null parent and all six selected. JSON uses sorted keys, compact separators, UTF-8, no NaN and one final LF. Hash those exact bytes with SHA-256. The sidecar contains the lowercase hash, two spaces, filename and LF. No current clock or host paths participate.

| Run | Publication state |
| --- | --- |
| Successful affected images | Generate a full candidate after all selected rows verify |
| Successful Helm-only | Record a new chart/configuration candidate with an empty changed list and inherited images |
| Docs, tests or infrastructure only, no chart or images | Keep the existing manifest address. The successful CI selection cursor can advance as before |
| Deferred | Preserve pending work and both publication references |
| Verification-only | Use the existing separate verification marker |
| Incomplete publication | Retain partial evidence, preserve the old cursor and use existing immutable verification on an authorized retry |
| Complete publication, failed generation | Block later publishing until the pending records have been reviewed and recovered |

## Initial trust and offline replay

From the repository root with the original archive directory available, the following is an offline operation. Use a fresh output directory. `SOURCE` refers to the preserved `evidence/660735/publication-pr-20` directory in the CI worktree.

```sh
python3 -B jenkins/release_manifest.py "$SOURCE" "$OUTPUT"
(cd "$OUTPUT" && sha256sum -c release-manifest.sha256)
```

The anchor uses fixed hashes of the original Jenkins, independent ECR, selection, Trivy version and publication ledger files. All six archived registry manifests must match their original byte digests, identities and configuration digests. The reconstructed Build #12 manifest must hash to `6ae192e8dc5bf255433af842d6a7c268a79509c19f96fbc8c8e152a9716f21a5`. Source files must retain their exact bytes. A replacement checksum supplied alongside a changed manifest is insufficient.

## Storage, interruption and recovery

The native service account owns `~/.local/state/libraflow-main-ci/`. Keep `true` for publishing and `false` for verification. Keep `infra-start` intact. Each CLI invocation locks the existing state directory with nonblocking Linux flock. Readers share a lock and writers require exclusive access. Jenkins still serializes entire runs. The per-command lock cannot exclude manual changes between stages. Hold scheduling, confirm idle executors and queue, freeze other writers and back up the state and job archive before authorized maintenance. Use the reviewed checkout with full Git history as the Jenkins account.

- `releases/pending/<build>.json` binds the parent pointer, selection, deployment identity, security evidence, ledger and raw registry responses. A complete pending receipt blocks new publication. Partial rows cannot be accepted. A retry rechecks immutable tags.
- `releases/published/<sha256>/` stores the manifest, sidecar, selection, ledger and receipt outside the workspace. Each child must reproduce from its receipt and parent back to the pinned seed. Post-seed security evidence binds the selection checksum. Recompute the Git selection and chart identity. The cursor may lead the candidate only over a verified ancestor interval for which the existing selector requires neither builds nor Helm. Missing history, divergence, unaccounted prepared directories and inconsistent pointers stop publication.
- `releases/current.json` pairs the publishing cursor with the complete candidate. Normal success requires exact workspace manifest and checksum bytes and matching durable evidence. A durable `transaction.json` precedes replacement of the pointer, then the legacy cursor, then removal of the pending record and intent. The publishing job's **preflight** can finish a validated interrupted intent in that order. An invalid transition or missing required evidence blocks progress. Never fabricate a marker or discard pending records.
- Use `python3 -B jenkins/release_state.py check` for read-only inspection. It stops at an unresolved intent. New release directories and files require service ownership and modes 0700 and 0600. Validate ancestors, legacy markers and the closed set of release files. Links, writable-by-others paths, unexpected objects and incomplete writes require investigation. Keep protected backups. Checksums and local permissions depend on trusted Jenkins and root accounts. They do not protect against privileged rewriting or loss of the VM.

### Exceptional generation failure

1. Preserve the original Jenkins records immediately. The job retains artifacts for only eight builds. A generation-stage failure hook records `manifest-failure.json` against the publication proof. Missing proof, incomplete publication, a failed gate, abort, or a failure elsewhere cannot use this procedure. A valid interrupted success intent follows normal preflight reconciliation.
2. With the maintenance controls above, run `python3 -B jenkins/release_state.py recover --build N` to preview the reconstructed manifest and receipt hashes. This reads durable evidence without writing either cursor, rebuilding or publishing. A successful preview does not establish Jenkins success or authorization.
3. Independently check job, build, revision, full stage history and the absence of other failures. Verify mandatory CI and application tests, frontend build and Helm checks where selected, strict Trivy exit status and reports, scanned image identities, immutable registry receipts and both digest types. Check the hashes against the original archive. The local verifier reads the failed workflow's `build.xml` and `archive/reports/` under `/var/lib/jenkins/jobs/libraflow-main-ci/builds/N/`. It compares the selection and lists, required JUnit cases, scanner metadata and empty gate reports, image IDs, ledger, publication proof and failure record. Shell-only outcomes require independent review.
4. **Only after separate explicit approval**, a privileged operator may record a decision at `/etc/libraflow/ci/recovery/N.json`. Use root-controlled ancestors, a single regular root-owned file readable by Jenkins (for example root:jenkins 0640), and no group or other write access. No workspace or alternate approval path is accepted. Supply exactly the fields below.
5. Under the same hold, an authorized operator can run `python3 -B jenkins/release_state.py accept-recovery --build N`. It revalidates the evidence and decision, persists the audit in `releases/recoveries/N.json`, then commits through the normal intent protocol. Recheck state, archive the audit, confirm both cursors and restore only the scheduling hold you acquired. Stop on any ambiguity. The pipeline never invokes this exceptional action.

| Decision fields | Required values |
| --- | --- |
| `job`, `build`, `revision` | `libraflow-main-ci`, original integer N and full source SHA |
| `result`, `failedStage` | `FAILURE`, `Generate complete release manifest` |
| `tests`, `strictTrivy`, `publication` | `PASSED`, `PASSED`, `VERIFIED` |
| `manifestSha256`, `receiptSha256`, `proofSha256` | Exact preview hashes and SHA-256 of canonical archived `publication-proof.json` |
| `decision`, `approver`, `ticket`, `approvedAt` | `ACCEPT_MANIFEST_RECOVERY`, reviewer and ticket identifiers, ISO 8601 time with offset no later than now |

## Operational verification proposal | Separate authorization required

Option B keeps approved CD phases on the same Story branch for a consolidated review. Each phase still needs approval. No live stage has run.

1. Review the combined change, recheck remote main and validate the live job name, publishing marker, existing release state and available disk capacity. Stop if the marker has moved beyond Build #12 or the evidence has drifted. Establish the correct intervening history first.
2. Arrange approved access to an exact, protected Build #12 source bundle and a reviewed implementation checkout before activating the pipeline change. Back up the current state. With Jenkins idle and scheduling held, an authorized operator can stage a private directory on the same filesystem with a verified copy of `true`, then run `python3 -B jenkins/release_state.py seed --state "$T" --source "$SOURCE"` and `python3 -B jenkins/release_state.py check --state "$T"`. Promote only the validated `releases` directory atomically to the absent live destination under the approved installation procedure. It requires the original evidence, matching Build #12 cursor and no existing pointer or transaction. Verify the resulting anchor, owner and permissions. Release the hold after controlled preparation.
3. After separate commit, push, merge and ECR authorization, let normal SCM polling run once. Changes to Jenkins logic still trigger the conservative full gate on the **new** revision. Confirm the release tests are discovered, Trivy precedes publication, immutable verification succeeds, and the manifest stage archives its two outputs. Confirm normal authentication cleanup and matching legacy cursor, current pointer, history and checksum.
4. On a later approved single-service change, verify five entries remain identical. Confirm Helm-only and no-image behavior on suitable changes. Exercise interrupted recovery in an isolated test state before considering any live drill. Verify no delivery or environment history was written. Deployment requires separate authorization.
