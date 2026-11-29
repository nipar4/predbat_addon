# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this repo is

This is `nipar4`'s fork of the Predbat Home Assistant add-on. It does **not** contain the Predbat
application logic itself (that lives upstream at `springfall2008/batpred`). Instead it packages that
upstream code into installable artifacts:

- A Home Assistant **add-on** (`predbat/config.yaml`, `predbat/build.yaml`) built from `predbat/Dockerfile*`.
- Standalone **Docker images** (Alpine/Slim/Noble variants) pushed to Docker Hub as `nipar44/predbat_addon`,
  for running Predbat outside of Home Assistant Supervisor.

Two version numbers are tracked independently in `versions.env`:
- `PREDBAT_VERSION` — the upstream `springfall2008/batpred` release tag to fetch/build against.
- `ADDON_VERSION` — the version of upstream `springfall2008/predbat_addon` this fork is synced to
  (also mirrored in `predbat/config.yaml`'s `version:` field).

There is no application source code to build/lint/test locally — almost all of the real work in this
repo is Dockerfile/CI/packaging changes. Validate changes by reasoning through the Dockerfiles/workflows
and, where possible, a local `docker build`, rather than looking for a test suite.

## Repository layout

```
versions.env              # single source of truth for PREDBAT_VERSION / ADDON_VERSION
repository.yaml            # HA add-on repository metadata
archive/                   # files pulled out of the build tree because nothing references them anymore,
                             # kept (not deleted) in case that turns out to be wrong — see each subdir's README
predbat/
  config.yaml               # HA add-on manifest (slug, ports, options schema, version) — synced from upstream, not fork-maintained
  build.yaml                 # base images per arch for the HAOS add-on build — synced from upstream, not fork-maintained
  Dockerfile                  # the actual HAOS add-on Dockerfile (BUILD_FROM from build.yaml) — synced from upstream, not fork-maintained
  Dockerfile.noble               # ubuntu:latest based, fetches Predbat via `ADD <git-url>` — fork-original
  Dockerfile.alpine                # multi-stage: python:3.13-alpine + s6-overlay, fetches Predbat via `ADD <git-url>` — fork-original
  Dockerfile.slim                   # multi-stage: python:3.13-slim-bookworm + s6-overlay, same pattern as alpine — fork-original
  Dockerfile.standalone              # standalone (non-HAOS) Dockerfile — synced from upstream, not fork-maintained,
                                       # and not part of this fork's build/release matrix (not built, tagged, or
                                       # boot-tested by any workflow here)
  requirements.txt                    # Python deps installed into the image (independent of Predbat's own reqs)
  scripts/
    build-boot-test.sh                  # formal build+boot verification, shared by CI and local use — see
                                          # "Testing a Dockerfile change locally" below
  rootfs/                              # files copied/ADDed into images; several parallel variants exist:
    startup.py, run.sh                   # the LIVE entrypoint for the main HAOS Dockerfile — not legacy: landed by
                                           # `ADD rootfs requirements.txt /`, then s6's init-predbat execs /run.sh,
                                           # which execs `python3 /startup.py`
    run.csh                               # only referenced by Dockerfile.standalone's CMD (upstream-owned, not part
                                            # of this fork's build/release matrix)
    addon/{run.sh,startup.py}             # legacy HA add-on entrypoint (root=/data) — superseded by the top-level
                                            # run.sh/startup.py above; not referenced by any current Dockerfile
    noble/{startup.py,run.standalone.sh}   # Dockerfile.noble entrypoint
    alpine/{startup.py,run.docker.sh}      # shared by Dockerfile.alpine/.slim — run.docker.sh is what s6's predbat
                                             # service execs; there used to also be an unused run.standalone.sh here
                                             # (same shape as noble's but never wired to anything) - archived to
                                             # archive/alpine-run-standalone/
    test/{startup.py,run.docker.sh,run.standalone.sh}     # a WIP/scratch variant, keep in sync manually
    docker/s6-rc/                           # s6 service definitions used ONLY by Dockerfile.alpine/.slim:
      predbat/                                # main "predbat" service (runs after wait-for-ha)
      wait-for-ha/                             # optional service that polls HA and can force-restart the container
    etc/s6-overlay/s6-rc.d/                    # s6 service (init-predbat) used by the HAOS add-on image: Dockerfile
                                                # does `ADD rootfs requirements.txt /`, which lands this at
                                                # /etc/s6-overlay/s6-rc.d/ where the HAOS base image's s6-overlay
                                                # picks it up — this is the primary Supervisor-install entrypoint,
                                                # not legacy/unused
.github/workflows/
  sync-predbat.yml           # hourly: checks upstream batpred releases and bumps PREDBAT_VERSION unconditionally, but only
                               # builds+pushes all 3 image variants and cuts a GitHub release if ADDON_VERSION is already
                               # current with upstream predbat_addon (addon_current) AND PREDBAT_VERSION actually changed —
                               # otherwise the bump (or an unrelated versions.env edit, e.g. an S6_VERSION bump) lands with
                               # no build. A manual workflow_dispatch bypasses all of that gating and always builds+pushes+
                               # releases — this is also how sync-addon.yml requests a rebuild after merging upstream (it
                               # calls `gh workflow run sync-predbat.yml`, a workflow_dispatch, rather than relying on its
                               # own push), and the way to force a rebuild of the current versions.env on demand.
  sync-addon.yml              # daily: merges upstream springfall2008/predbat_addon main, bumps ADDON_VERSION, triggers sync-predbat.yml
  build-test-images.yml           # manual only: builds and pushes nipar44/predbat_addon:noble-test and :alpine-test
                                    # (amd64+arm64) from the branch it runs on, with apps/predbat from a given batpred
                                    # repo + full commit SHA (e.g. a fork carrying an unreleased fix); never touches
                                    # latest/alpine-latest/slim-*/version tags. Must be on main to be dispatchable.
  lint-workflows.yml              # runs actionlint against .github/workflows/*.yml on push and PR
  lint-build-boot-test.yml        # on push/PR touching predbat/Dockerfile.{alpine,noble,slim}, predbat/rootfs/**,
                                    # predbat/requirements.txt, or versions.env: hadolint + shellcheck, then a real
                                    # docker buildx build (linux/amd64 and linux/arm64, arm64 under QEMU emulation,
                                    # load: true/push: false so nothing reaches Docker Hub) for each of those 3
                                    # variants, then boot-tests each image via predbat/scripts/build-boot-test.sh
                                    # (waits for the "update apps.yaml" prompt, fails on any "warning" in the boot
                                    # logs, and for alpine/slim checks predbat/wait-for-ha service state via
                                    # s6-svstat) — see "Testing a Dockerfile change locally" below, same script.
                                    #
                                    # IMPORTANT: this workflow only tests Dockerfile.alpine, Dockerfile.noble, and
                                    # Dockerfile.slim. It does NOT test Dockerfile or Dockerfile.standalone (both
                                    # upstream-synced), and it will NOT automatically start testing any brand
                                    # new Dockerfile.<something> you add to predbat/ - a new Dockerfile gets zero
                                    # CI coverage until you manually edit this workflow file to add it. Concretely,
                                    # to add coverage for a new variant, open .github/workflows/lint-build-boot-test.yml
                                    # and: (1) add the new file's path (e.g. 'predbat/Dockerfile.myvariant') to the
                                    # paths: list near the top of the file, under `on:` - it's written once and
                                    # shared between the pull_request and push triggers via a YAML anchor
                                    # (`&paths`/`*paths`), so you only need to add it in that one list; (2) add a
                                    # new entry for the variant name to the `variant:` list inside `strategy: matrix:`
                                    # in BOTH the `lint` job and the `build-and-boot` job further down the file.
                                    # Forgetting either step doesn't cause an error - the new Dockerfile just silently
                                    # never gets linted, built, or boot-tested by CI.
  dependabot.yml
```

## Workflow conventions (established during a workflow security review)

- **Third-party actions are pinned to commit SHAs**, not floating tags, with a trailing `# vX.Y.Z` comment
  for readability, e.g. `actions/checkout@9c091bb21b7c1c1d1991bb908d89e4e9dddfe3e0 # v7.0.0`. This guards
  against a tag being force-moved to different code. Dependabot's `github-actions` ecosystem (configured
  in `dependabot.yml`) still resolves and updates SHA-pinned actions — it updates both the SHA and the
  version comment in its PRs, so update PRs keep working as before. When adding a new third-party action,
  look up its SHA via the GitHub API (`api.github.com/repos/<owner>/<repo>/tags`) rather than using a tag
  directly, and follow the same pattern.
- **Any job that writes with `git push` should `git pull --rebase` immediately before pushing.** Both
  `sync-predbat.yml` (the `check-and-sync` job) and `sync-addon.yml` (the `check-and-merge` job) can run
  close together and both write to `versions.env` on different lines — the rebase avoids a non-fast-forward
  push failure if the other workflow lands a commit in between.
- **GitHub Actions job `permissions:` blocks are all-or-nothing once declared** — any scope you don't list
  is set to `none`, not the default `read`/`write`. If a step needs a new capability (e.g. `gh workflow run`
  needs `actions: write`, `softprops/action-gh-release` needs `contents: write`), the job's `permissions:`
  block must explicitly list it or the step silently 403s. `sync-addon.yml`'s `check-and-merge` job hit this
  exact bug (missing `actions: write` for its "Trigger predbat sync build" step) before it was fixed.
- **Issues are intentionally disabled on this fork** — user-facing bug reports should go to upstream
  `springfall2008/predbat_addon`/`batpred`, not here. `sync-addon.yml` has no issue-filing steps for merge
  conflicts or other failures; a failed scheduled run just relies on GitHub's default failed-workflow email
  notification. Don't reintroduce `github.rest.issues.create()` calls in this repo's workflows — they'll
  fail with `HttpError: Issues has been disabled in this repository.`
- **`gh workflow run` needs an explicit `-R <owner>/<repo>` when the job has more than one GitHub remote
  configured.** `sync-addon.yml`'s `check-and-merge` job adds an `upstream` remote (pointing at
  `springfall2008/predbat_addon`) to merge from it, which confuses `gh`'s repo auto-detection — its
  "Trigger predbat sync build" step (`gh workflow run sync-predbat.yml`) once silently dispatched against
  `springfall2008/predbat_addon` instead of the fork and failed with `HTTP 404: workflow ... not found on
  the default branch`. Always pass `-R ${{ github.repository }}` explicitly in that job.
- **`sync-addon.yml`'s "Detect if update available" step must check ancestry, not SHA equality.** This fork
  is permanently ahead of `springfall2008/predbat_addon` (it carries its own commits — `versions.env` bumps,
  `CLAUDE.md`, workflow fixes — that never merge back upstream), so a plain `git rev-parse main` vs.
  `git rev-parse upstream/main` comparison is essentially always unequal and reports `changed=true` on
  nearly every run, even when upstream added nothing. Since `changed=true` unconditionally triggers
  `gh workflow run sync-predbat.yml`, and that dispatch's `workflow_dispatch` event bypasses
  `sync-predbat.yml`'s own `addon_current`/`version_changed` build gating, this caused a full image
  build+push+release on every run regardless of whether anything actually changed — masked until the
  `-R` fix above made the dispatch start succeeding. The check now uses
  `git merge-base --is-ancestor upstream/main main` (true = upstream has no commits main doesn't already
  have = no real update) instead.

## Key mechanics worth understanding before editing

- **Not everything under `predbat/` is fork-maintained.** `Dockerfile`, `Dockerfile.standalone`,
  `config.yaml`, and `build.yaml` come from the upstream `springfall2008/predbat_addon` repo and are kept
  current purely by `sync-addon.yml`'s daily merge — if upstream bumps the HAOS base image in `build.yaml`,
  it lands here automatically, no manual tracking or Dependabot entry needed for those files. By contrast,
  `Dockerfile.noble`/`.alpine`/`.slim` (and their `rootfs/{noble,alpine}/*` support files) are original to
  this fork — upstream has no equivalent, so nothing merges in to keep them current; any base image or
  tooling bump in those has to be done here.
- **`S6_VERSION` (used by `Dockerfile.alpine`/`.slim`) is not tracked by Dependabot.** It's consumed inside a
  `RUN`/`ADD` download URL rather than a `FROM` line, so Dependabot's `docker` ecosystem (which only parses
  `FROM image:tag`, or an `ARG` with a literal default feeding a `FROM`) never sees it. It lives in
  `versions.env` (same as `PREDBAT_VERSION`/`ADDON_VERSION`) and is passed through as a build-arg by
  `sync-predbat.yml`, so there's one place to bump it by hand — the Dockerfiles' own
  `ARG S6_VERSION=v3.2.2.0` default is only a fallback for building without CI/`versions.env` and should be
  kept in sync manually if bumped. Check https://github.com/just-containers/s6-overlay/releases periodically.
- **No app code is vendored.** `Dockerfile.noble`/`.alpine`/`.slim` pull Predbat straight from GitHub with
  Docker's `ADD https://github.com/springfall2008/batpred.git#$PREDBAT_VERSION:apps/predbat/ ...` syntax —
  changing `PREDBAT_VERSION` and rebuilding is how the app itself gets updated, not editing files in this repo.
- **Startup flow (alpine/slim, s6-based):** `wait-for-ha` service (optional, only if `WAIT_FOR_HA_HOST`/`_PORT`
  env vars are set) polls Home Assistant over TCP and force-restarts the container via
  `s6-linux-init-shutdown -r now` after `WAIT_FOR_HA_MAX_FAILS` consecutive failures. The `predbat` service
  depends on it and does its own separate initial wait for HA to become reachable, then execs
  `rootfs/alpine/run.docker.sh` — **not** `startup.py` — which copies `apps.yaml` into `/config` on first
  run and blocks until the user removes `template: true` from it, then execs `python3 /addon/startup.py`.
  `startup.py` is single-shot: it starts `/addon/hass.py` with `subprocess.Popen` (nothing is downloaded at
  runtime), forwards SIGTERM/SIGINT to it and waits, then exits with hass.py's status (0 when it stopped on the
  forwarded signal). An exit nobody asked for (hass.py exits 0 to reload after a file change) waits 20 s and
  exits, and s6 restarts the service. The images set `ENV S6_KILL_GRACETIME=1000`, so s6's final process sweep
  waits 1 s instead of 3 s and a graceful Predbat stop (8 s budget, upstream batpred #6427) fits Docker's stop
  timeout more often; 30 s is still the advised stop timeout (README "Stopping the container").
- **Startup flow (noble, no s6):** `tini` is PID 1 (plain, not `-g`) and runs `sh /addon/run.standalone.sh`, which
  copies `/addon/*.py` and `apps.yaml` into `/config` only when files are missing (`cp -n`), waits out
  `template: true`, then execs `python3 /addon/startup.py` - always the image's copy, never `/config/startup.py`,
  so wrapper fixes reach existing installs. That `startup.py` owns the restart loop: it runs `hass.py` from
  `/config` (so an existing `/config` keeps its own Predbat files, and a fresh one self-installs the release on
  first boot, #531), restarts it 25 s after an exit nobody asked for, retries if it cannot be started, and on
  SIGTERM/SIGINT forwards the signal, waits and exits with hass.py's status (an overrun's 1 passes through).
- **Multiple near-duplicate startup scripts exist** (`rootfs/{addon,noble,alpine,test}/startup.py` and the
  various `run*.sh`). They differ subtly (e.g. `hass.py` vs `/addon/hass.py`, `template: True` vs
  `template: true` casing, restart-loop vs single-shot). When fixing a bug in one, check whether the same
  bug exists in the sibling copies under the other variant directories — there is no shared/templated source.
  The noble and alpine copies forward stop signals (#530); `rootfs/test/` (WIP) and the upstream-synced HAOS
  `rootfs/startup.py` were not changed and still have the old behaviour.
- **`versions.env` is the trigger for CI.** Both sync workflows watch/write this file; hand-editing
  `PREDBAT_VERSION` or `ADDON_VERSION` here (or a push touching `predbat/requirements.txt`) can kick off a
  scheduled build via the `paths:` filters in `sync-predbat.yml`.
- Image tags follow `nipar44/predbat_addon:<variant-><PREDBAT_VERSION|latest>` where `<variant->` is empty for
  noble, `alpine-` for alpine, `slim-` for slim.

## Working with GitHub Actions changes

- **A pre-push hook that mirrors `lint-workflows.yml` is checked in at `.githooks/pre-push`, but it is NOT
  active until you opt in**, by running once per clone: `git config core.hooksPath .githooks`. After that,
  every `git push` runs actionlint against `.github/workflows/*.yml` first and blocks the push if it finds
  anything (bypass with `git push --no-verify` if you need to push anyway — CI will still catch it).
- The hook downloads its own pinned, checksum-verified `actionlint` and `shellcheck` binaries (cached under
  `~/.cache/predbat-addon-hooks/`) rather than relying on whatever's on the dev machine's `PATH` or requiring
  Docker — it needs no root and no Docker engine, so it works the same on any Linux box, including one with
  no Docker installed at all (this repo doesn't only live on Docker hosts). This matters because actionlint
  also lints the shell in every workflow's inline `run:` blocks via `shellcheck`, but silently skips that
  check if `shellcheck` isn't found — and it usually won't be on a fresh machine. This bit us for real once:
  a `run:` block with three separate `>> "$GITHUB_OUTPUT"` redirects passed a bare local `actionlint` run
  with no `shellcheck` on `PATH`, then failed in CI, because CI's `ubuntu-latest` runner has `shellcheck`
  preinstalled. Bundling a pinned `shellcheck` binary alongside `actionlint` in the hook (rather than
  depending on Docker, which was the first fix for this) closes that gap unconditionally instead of
  depending on what happens to already be installed. If you validate manually instead of via the hook, the
  hook itself is the reference — run `.githooks/pre-push` directly, or reuse its cached binaries at
  `~/.cache/predbat-addon-hooks/bin/`.
- The build workflows require `DOCKERHUB_USERNAME`/`DOCKERHUB_TOKEN` secrets and push multi-arch
  (`linux/amd64,linux/arm64`) images — don't expect a full build to succeed in a sandbox without those
  secrets and QEMU/buildx set up.

## Testing a Dockerfile change locally

There's no unit/integration test suite, but there is a formal boot-test script:
`predbat/scripts/build-boot-test.sh <alpine|noble|slim>`. Run with no other arguments, it builds
the image itself, **always sourcing `PREDBAT_VERSION`/`ADDON_VERSION`/`S6_VERSION` from
`versions.env`** (never hand-type `--build-arg`s — see the incident below for why), then boots it
and asserts:
- the container reaches the "update apps.yaml" prompt within a timeout (proof the entrypoint made
  it through startup without crashing)
- **no `warning` text appears anywhere in the boot logs** (e.g. s6-overlay deprecations) — this
  check exists specifically because a warning doesn't stop the apps.yaml prompt from appearing, so
  nothing else here would otherwise catch it
- for `alpine`/`slim` (s6-based; `noble` has no s6-overlay), `predbat` is `up` via `s6-svstat` and
  `wait-for-ha` is in one of its two expected states (`up`, or a self-triggered
  `down (signal SIGTERM)` — its documented no-op-when-unconfigured behavior)

This is the *same* script `.github/workflows/lint-build-boot-test.yml`'s "Boot test" step calls
(passing `--tag`/`--platform` for the image it already built via `docker/build-push-action`, so CI
doesn't rebuild), so a local pass and a CI pass mean the same thing.

**Incident that led to this:** a manual verification build of an s6-overlay migration
(`docker build -f predbat/Dockerfile.alpine --build-arg PREDBAT_VERSION=... --build-arg
ADDON_VERSION=...`, no `S6_VERSION`) silently fell back to the Dockerfile's own `ARG
S6_VERSION=v3.2.2.0` default instead of the pinned `v3.2.3.2` in `versions.env`. `user-bundles.d`
support (see the s6-overlay changelog) was added in 3.2.3.2, so under 3.2.2.0 the new bundle
definition was silently never read at all and no service in it ever started — while looking
otherwise fine. CI's own build passes `S6_VERSION` correctly and would not have reproduced this;
only the ad hoc local build was wrong. The boot-test script closes this gap by always sourcing
`versions.env` itself when it does its own build, so the flag can't be forgotten.
