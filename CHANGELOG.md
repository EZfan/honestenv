# Changelog

All notable changes to this project will be documented in this file. The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

## Unreleased

### Added

- Freeze, verify, revise and retract versioned task packs, and bind trial records to task content.

- Add deterministic text-log and CSV-transform factory packs with lineage and Docker gate evidence.
- Add a model-agnostic trial harness for local OpenAI-compatible models.
- Add the factory funnel and default probes for the OpenEnv behavior grader (#52).
- Add the 50-task SQL factory pack, lineage checks, and exposure records (#55).
- Add a local SQL vertical dataset layout and deterministic builder (#56).
- Warn about substring membership in Python verifier assertions (HE-008).
- Derive unknown-label artifact candidates from instructions when no artifacts are declared.
- Add versioned case records, evidence capture and replay, behavior acceptance cases, and verifier comparison (#26).
- Add bounded, resumable static audits and Docker/full execution tiers with budgets, repeats, and network control (#43, #45).
- Add deterministic probes and semantic mutation operators for audit candidates (#46).
- Add a five-task SQL vertical pilot with reference, alternative, and counterexample solutions (#44, #47).
- Add Python verifier and configuration-comment heuristics (#35, #40).
- Document Terminal-Bench full-scan evidence and findings, and local dataset preparation (#34, #39, #41, #48, #49).

### Changed

- Improve Compose diagnostics and verifier delegation checks, and warn on unanchored grep (#30).
- Update the bilingual README navigation and workflow diagrams (#31, #36, #37).

### Fixed

- Create the reward parent directory before running the verifier (#54).
- Restrict date and shuf nondeterminism checks to command positions and support local exemptions (#42).

## 0.1.1

### Changed

- Make caller unit tests optional in reusable CI and report comment publication failures separately.
- Document an installed-wheel quickstart and require successful main-branch CI for the exact release commit.
- Run submitted task code in unprivileged subprocesses and keep scoring in the verifier.
- Pack a checked snapshot and reject links and special files instead of copying unchecked changes.

### Added

- A Simplified Chinese README.
- A PyPI Trusted Publisher workflow for releases and manual publishing.

## 0.1.0 - 2026-11-28

### Added

- Package metadata and installation instructions for the 0.1.0 release.
- The `job-order` and `date-shift` tasks.
- The `quoted-csv`, `text-normalize`, and `record-sort` tasks.
- The `invoice-cents`, `cut-field`, and `bind-config` tasks.
- A reusable CI workflow and composite actions with incremental Harbor runtime checks and pull request checkups.
- `honestenv pack` records a dataset manifest, and `honestenv verify-pack` checks packed tasks for changes.
- `honestenv init <org/task>` creates a task skeleton, and `honestenv check --static-only` runs checks without Docker.
- Rejection fixtures in `tests/fixtures/bad_tasks/` that check factory gates without adding tasks to the shipped pack.
- Static factory checks for image pins, verifier isolation and timeout headroom, agent network and user policy, test network access, and reward script quality.
- The `version-compare` program-repair task.
- Collaboration and hygiene files: `.gitignore`, contributing and security guidance, a code of conduct, issue and pull request templates, and project URLs.

### Changed

- Shipped tasks use a no-network environment policy.
- CI uses `actions/checkout@v7` and `actions/setup-python@v7` and runs official Docker-backed gates in a separate runtime job.

## 0.0.0

### Added

- Static gates for Harbor schema 1.4 and Harbor lint.
- Docker-backed runtime gates for oracle and empty agents.
- The `reservation-window` task.
- CLI commands to check tasks, run gates, and pack tasks.
- CI for unit tests and static gates.
