# Mission system

## Model and publication

A mission definition contains a display slug, public summary or teaser, scoped dossier, ordered stage references, wave membership and completion requirements. Use immutable published revisions. Drafts may change freely. Validate references, ordering, duplicate backing challenges and asset classification before publish.

## Participant projection

Return permitted mission titles and safe status fields by default. An undiscoverable mission is omitted. A discoverable but restricted mission can return a curated teaser. Released missions expose only the sections and stages allowed for that scoring identity. Preserve a stable deep link and handle missing or restricted missions using accessible status copy.

## Dossier schema

Use ordered sections with ID, heading, sanitized body, asset references, and optional stage or wave visibility rule. Separate metadata used by staff from the player projection. Shared handouts are mapped through the manifest and authorized independently. Completion is derived from authoritative accepted stages and the revision's completion rule.

## Change management

Treat changes to live progression as explicit revisions with an impact report for existing solves. Reconcile completion and scoring before switching a live revision. On invalid references, keep the last valid revision active and emit a staff alert. Scenario coverage includes first visit, late join, partial completion and a revision containing removed content.
