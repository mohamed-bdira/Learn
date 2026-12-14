# 1. Record architecture decisions

Date: 2026-12-14
Status: Accepted

## Context

Decisions made early shape the whole project, and the reasons behind them are easy to forget. New contributors (and future us) need to know why things are the way they are before changing them.

## Decision

We record each significant decision as a short architecture decision record (ADR) in `docs/adr/`, numbered in order. Each has: context, decision, consequences. An ADR is never edited after acceptance; a new ADR supersedes it.

## Consequences

- Every pull request that makes a significant choice adds an ADR.
- The records double as interview material: each one is a trade-off explained.
