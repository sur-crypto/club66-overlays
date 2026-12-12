# C66-WO-10B — Keyless least-privilege access plan (draft)
Owner: Marcus Adler. Independent standalone decision artifact; not an IAM change or approval. Post-show only. Separate review from WO-10A/C; future code PRs must not depend on this decision.
 
## Baseline and inventory
No live IAM inspection or change performed. Before implementation obtain a redacted, read-only inventory of project/folder inherited grants, service-account bindings, workload identities, secret accessors, bucket permissions/versioning, audit sinks, existing human and CI roles, and actual required operations. Record principals by role and approved identifier, not private emails in broadly shared evidence. Do not export secret values or key files. Identify emergency access and rollback owner. Verify existing write-only portal backup permission and independent restore process.
 
## Proposed separation (not actual grants)
- Director: approval and controlled break-glass; no shared admin credentials.
- Engineering operator: named identity, short-lived authorized elevation for bounded operations; no standing project Owner/Editor or blanket service-account impersonation. Production actions require separate approved change.
- Engine runtime: attached workload identity; read only required media/config/individual secrets, write only approved output evidence; no IAM mutation.
- Portal runtime and backup writer: separate identities; narrowly scoped backup object creation, no unnecessary read/delete/list; independent restore operator verifies backups.
- CI: short-lived workload identity federation where supported, tightly bound to repository/ref/workflow; no production deploy grant for draft work-order branches.
- Reviewer: read-only redacted evidence, no secrets, deploy or IAM mutation. Archive writer and verifier separated where practicable.
 
## Approval sequence
1. Engineering produces inventory and operation→permission matrix, scopes and inherited exceptions. Choose minimum documented roles/custom permissions; avoid broad predefined roles if not necessary. Validate service-account impersonation and workload identity conditions against official provider guidance at time of implementation.
2. Independent review checks privilege escalation paths, inherited access, secret-level resource scopes, cross-environment isolation and backup invariants.
3. Director chooses migration scope and approves exact change list, cost and rollback separately. No approval inferred from this plan.
4. Test in isolated cost-free authorized fixture first; deny tests for cross-environment access, secret read, IAM mutation, deploy from draft CI, backup read/delete and expired session. Verify audit attribution, expiry, revocation and restore.
5. Post-show migration only in a separately authorized window, staged grants before revocation, explicit rollback to previous known-working policy if tests fail; no downloaded service-account keys, no unattended new privileges. Record review and actual evidence.
 
## Done when
Engineering, independent reviewer and Director accept the inventory-backed plan; technical implementation remains separately gated. No actual role IDs, grant matrix, cloud test, IAM or Secret Manager changes are claimed. No expenditure or credential disclosure.