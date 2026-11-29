# Detective room

## Navigation contract

Provide reachable controls for mission desk, wanted board, spy phone and settings. Each hotspot corresponds to a semantic button or link and has a labeled equivalent in a regular navigation list. Use a stable route for each destination and let browser back restore the previous view.

## Scene behavior

Define scene art independently of interaction mapping. Support responsive hotspot regions, fixed focus order, reduced motion and optional ambient audio. Collapse to a readable list when artwork fails or available space is insufficient. Keep message badges backed by the authorized unread count.

## Data boundaries

Load only currently authorized overlays. Narrative decorations cannot contain private stage details or secrets. Opening a hotspot calls the same route or data loader used by the compact interface.

## Acceptance

Test a mobile viewport, zoom, keyboard navigation, art failure and direct room/overlay navigation after session expiration. Verify that returning from dossier and phone panels preserves focus and location.
