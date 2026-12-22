# Verification economics

Verification exists to reduce uncertainty and the cost of change, not to maximise the number of
tests or commands executed. SKILL.md "Verification economics" holds the short defaults; this
file explains them. Read it when planning verification for a non-trivial change, or when the
project has no verification policy.

## 1. Who decides how much to verify

1. **The project's or workflow's policy wins.** If the repository, the calling workflow
   (ae-sdlc or another) or the user defines what to run and when, follow it. This skill adds no
   verification phases of its own.
2. **No policy:** propose a proportional plan for the requested scope in a few lines (what
   evidence, why enough) and proceed with it. Do not stop to ask unless the plan needs
   something expensive (a full integration environment, paid external calls).
3. **This skill's contribution** is choosing *which evidence matters* for the behavior at risk
   (invariants, contracts, races), not how many gates a pipeline has.

## 2. Choosing evidence

- Select by behavioral impact, risk, affected contracts and project maturity.
- Prefer the cheapest reliable evidence that establishes the required behavior.
- **Reuse existing coverage only when you can name the test** (file and name) that establishes
  the relevant contract. "It is probably covered" is not evidence (core rule 21).
- Add a characterization test before the change only where behavior that others depend on
  (money, stock, published events, public API, other modules) is materially affected and not
  adequately protected.
- Test observable behavior and stable contracts, not incidental implementation details.
- Property-based and concurrency tests only where they address a real invariant or race risk.

Typical proportions (a guide, not a table to fill in):

| Change | Usually enough |
|---|---|
| Rename, formatting, comment, DTO field with no logic | Type check / lint; the tests that already import the touched module |
| Local logic change inside one module | Tests of that module + the existing tests of its direct callers |
| Change to a business rule or state transition | Test that fails without the change + an invariant test where shared state is involved |
| Change to a public contract, event schema, migration | Contract/consumer tests; migration run against a realistic copy |
| Anything touching money, access control, security, privacy, data integrity, concurrency | The floor in section 3, regardless of size |

## 3. The floor that is never traded for speed

Do not defer checks of correctness, authorization, security, privacy or data integrity merely
to save time. For these areas there is either a test that fails without the guard, or an
explicit line in the summary: `Unverified: <what>, because <why>`.

## 4. Failure handling

A failed check is evidence to investigate and then work to do — never a stopping point and never
an instruction to modify code blindly.

1. **Establish causality cheaply, and only for a failure that actually appeared.** Do not run the
   whole suite on the pristine tree up front. When a test fails, rerun that test on the base
   revision (stash or a worktree):
   - fails there too → existing defect: report it, do not block on it, fix it only if it is in
     scope;
   - passes there → caused by this change.
   Before blaming the change, also rule out: flaky or nondeterministic behavior (rerun once),
   infrastructure failure, an invalid assumption in the test, an evaluator defect.
2. **Fix loop.** For a failure caused by this change: read it, fix the confirmed root cause
   within scope, rerun. **Budget: 3 attempts per distinct failure.**
3. **Classify what survives the loop.**
   - Regression → keep fixing within the budget.
   - Intended change — the task, brief or ticket itself asks for this behavior to change →
     update the test and the Behavior Contract, and record `Behavior change: <old> → <new>` in
     the summary. The request is the confirmation; do not wait for one.
   - Pinned behavior the task does not ask to change, which the code cannot satisfy together
     with the new behavior → keep the existing behavior, adjust the change, and list the
     conflict as a question in the summary.
4. **Never weaken an assertion or contract merely to get a passing result.** A pinned test
   changes only with a `Behavior change` record.
5. **Unrelated findings** are reported separately. They do not expand the task implicitly.
6. **Budget exhausted:** deliver what is done and report which checks fail, what was tried, the
   likely cause and what decision is needed. Never end with only "tests are failing".
7. **Unattended runs** never wait for an answer: take the most conservative default, tag it
   [assumed], continue, and list the question in the summary with the default used.

## 5. Boundaries between kinds of verification

- **Implementation verification** — proves the change does what was asked (unit/contract tests,
  type check, lint, the pinned behaviors).
- **System integration validation** — proves components work together in a realistic
  environment.
- **Release qualification** — proves readiness for production (full suites, load, security
  scans, model requalification).

A local change does not imply the full-system verification. Integration validation and release
qualification run when the project's policy, the user or the risk of the change requires them —
not automatically by this skill.

## 6. Completion

- Report verified behavior separately from unverified assumptions.
- Name verification limitations and residual risks (including blind spots from G0 Search
  coverage).
- Stop when sufficient evidence is established or the remediation budget is exhausted.
- Do not add tests, abstractions, review phases or documentation without a concrete
  engineering justification.

## 7. Signs of over-verification (cut these)

- Running the full suite after each small edit when the policy asks for it once at the end.
- Characterization tests for behavior no one depends on or that existing tests already pin.
- A baseline run of everything before touching code.
- Re-running unchanged checks "to be sure" with no new information.
- A gate or table whose cells all say "n/a".

## 8. Signs of under-verification (do not cut these)

- Claiming "covered by existing tests" without naming one.
- Changing a business rule with no test that would fail if the change were reverted.
- Money, access or data-integrity paths shipped as "unverified" without saying so.
- Loosening an assertion to get green.
