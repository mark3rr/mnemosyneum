# Development Workflow

Every piece of work — a bug fix, a migration, a whole sprint — follows the
same six steps. This is not bureaucracy; skipping a step is where past
mistakes in this project actually came from (see the Docker/Ubuntu repo
mix-up, ADR-0008, and the NVIDIA Tesla/consumer-GPU mismatch, ADR-0009 —
both were "obvious" fixes applied without first verifying against the
actual host).

---

# The Six Steps

1. **Analyse** — establish the actual current state before proposing
   anything. Read the relevant files, run the relevant commands, check what
   is actually installed/running/configured. Don't trust a memory, a prior
   ADR, or a comment to still be accurate — verify.
2. **Plan** — decide the approach. For anything touching architecture,
   data, or with more than one reasonable approach, this is where you'd
   stop and ask (see `SESSION.md` for the exact stop conditions).
3. **Implement** — make the change. Prefer the smallest change that fully
   solves the problem (`PROJECT.md`: "AI as Assistant, not Authority" —
   don't restructure things nobody asked to restructure).
4. **Test** — verify the change actually works, functionally, not just
   "the container is running". A model that's *detected* on a GPU is not
   the same as a model that *ran* on it — see ADR-0011, which caught a
   silent CPU fallback that container status alone would have missed.
5. **Document** — update the docs the change makes true or false. See
   `DOCUMENTATION.md` for what goes where. Since ADR-0022 (extended by
   ADR-0028), this step spans three levels, not one:
   - **Developer Documentation** (Git: ADRs, Developer Kit, `SYSTEM.md`,
     `docs/architecture/`) — always.
   - **User Wiki** (`docs/wiki/`) — if the change alters anything a
     non-technical user would notice or do (a new service, a changed
     hands-on procedure, a renamed field a human enters by hand); a pure
     internal refactor with no user-visible change is the only case
     where the wiki legitimately doesn't move. Run `mnemo wiki publish`
     afterward so MediaWiki isn't left stale (`docs/architecture/
     WIKI-PUBLISHER.md`).
   - **Knowledge Base** (`knowledge/`) — if a `docs/wiki/` article was
     added or meaningfully changed, consider whether
     `scripts/register-wiki-sources.py` and a Knowledge Pipeline run are
     warranted so the curated Wissensobjekt doesn't silently drift from
     the article it was derived from (`docs/architecture/
     KNOWLEDGE-INTEGRATION.md`).
   A sprint is not done with only the first level updated when the
   second or third also applies.
6. **Commit** — see `GIT.md`.

---

# Non-Destructive by Default

Before any step that can lose data (removing a volume, deleting a
directory, overwriting a config):

1. Back it up first (see `OPERATIONS.md`).
2. Copy/apply the change to a new location or state.
3. Verify the new state (checksums, functional tests — not just "it looks
   right").
4. Only then remove the old state.

This order — backup, copy, verify, cut over, verify again, clean up — is
how both the Home Assistant migration (ADR-0006) and the AI stack migration
(ADR-0012) were done, and it's why neither lost any data.

---

# Scope Discipline

"No changes outside this sprint's scope" is a real constraint, not a
formality. When investigation surfaces an unrelated problem (a stale doc, a
second misconfigured package, an orphaned directory), the default is: note
it in `docs/TODO.md` with enough context to act on later, don't fix it
inline. The exception is when leaving it broken would make the current
change's own documentation false (see `DOCUMENTATION.md`).

---

# Reproducibility

Anything that can be scripted, should be — not because automation is a
goal in itself, but because a script is a description of the procedure that
can't silently drift from what actually happened the way a paragraph of
prose can. `scripts/benchmark.sh` exists so the baseline in
`docs/reference/BENCHMARK-BASELINE-*.md` can be re-run and compared, not
just read.
