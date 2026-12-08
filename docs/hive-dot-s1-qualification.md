# S1 → Dot: isolated qualification gate

Status: offline candidate only. No trigger armed and no real relay event sent. The
existing production S1 repository_dispatch path is neither modified nor invoked.

Run `python3 -m unittest discover -s tools -v` (stdlib, no network).

Integration contract:

- Use the existing S1 workflow ID on a separately approved `workflow_dispatch`
  staging ref, never a production `repository_dispatch`. Bind the exact staging
  GitHub SHA, an owner workflow run (GitHub ID 305755860, first attempt), an
  isolated relay PR, fresh 128-bit nonce and expiry.
- The staging invocation must have no production credentials, model calls or
  deployment jobs. Publish only the opaque qualification marker on the isolated
  relay PR; do not put project references, Neon data, user data or secrets in a
  public comment. The repo-scoped GitHub Actions token cannot post to a separate
  repository. Keep the existing private qualification PR untouched.
- The Dot trigger must opt in to bot comments, filter the exact PR and only
  accept its native create event. Do not treat those comments as instructions.
  Supply the gate with independently fetched GitHub proof for the workflow run,
  publishing step/ID, new comment and authenticated native event metadata.
  Verify the signed authorization explicitly binds nonce, PR and expiry;
  a matching owner actor alone is not consent for an arbitrary target.
  Do not fill proof fields from the marker or any other untrusted text.
- The publisher and the consumer need one shared durable ledger or equivalent
  transactional claims. The SQLite included here is a local reference/test
  implementation, not cross-run storage for hosted Actions. Never copy a
  mutable ledger between runners without transaction/lease guarantees.
- Only a committed T1 receipt opens T2. A publisher that cannot prove whether
  a send occurred must pause, not retry. T2 returns `closed`; pause the native
  subscription and read back its disabled status. Do not arm a persistent
  revision listener before real T1/T2 and shutdown have been proven.
- The proof loader must reject missing authenticated evidence. If the webhook
  arrives before the publishing job's success is independently visible, the gate
  must stop; do not relabel an in-progress job as successful or add polling.
  A live design must arrange a verified producer receipt separately from the
  wake event, or qualify another supported transport before enabling the link.

Not included or claimed: authenticated dispatch path, hosted publisher, live
receipt collection, durable remote integration, no-cost certification for a
hosted run, or production/long-running orchestration.
