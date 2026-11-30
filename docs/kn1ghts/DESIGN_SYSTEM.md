# Design system — KN1GHTS / case files

Direction: grounded confidential agency, not a hacker dashboard, not neon cyberpunk, not parody. Matte charcoal, warm paper, subtle brass and restrained red. Dark room illustration is scene-based 2.5D with static perspective, not WebGL. Original SVG pack in prototype/assets; use these as real prototype assets, not remote references. Replace with richer art only after agreeing composition and interaction mapping; retain viewBox proportions and accessible fallback.

## Tokens

| Token     | Hex/value                                         | Use                                |
| --------- | ------------------------------------------------- | ---------------------------------- |
| bg        | #101419                                           | outer background                   |
| panel     | #1B2229                                           | elevated dark surface              |
| inset     | #141A20                                           | inputs                             |
| line      | #35404A                                           | separators                         |
| ink       | #E7E1D3                                           | main dark-surface text             |
| muted     | #A7ADB2                                           | metadata                           |
| paper     | #D8C7A2                                           | dossier/poster                     |
| paper-ink | #28251F                                           | paper text                         |
| brass     | #C7A66B                                           | active/focus accents               |
| danger    | #D87C74                                           | sanctions/errors with text         |
| success   | #8EB6A1                                           | accepted with text                 |
| font UI   | system sans                                       | 14–16 px body, 24–32 headings      |
| mono      | ui-monospace                                      | case IDs, countdown, numbers       |
| serif     | Georgia                                           | dossier headings only              |
| space     | 4/8/12/16/24/32/48/64 px                          | consistent rhythm                  |
| radius    | 2/4/8 px                                          | paper nearly square, panels subtle |
| motion    | 100ms feedback, 180ms transition, max 350ms scene | no blocking animation              |

Contrast check on all actual rendered combinations; never use color alone. Focus 2px brass outline + 3px offset. Min target 44px. No gradients on text, no glow, no excessive borders. Use text labels rather than icon-only if ambiguous.

## Layout

Landing: centered agency mark, wordmark KN1GHTS, single countdown and two actions, sparse text. Registration: recruitment file on dark background, native fields, clear errors and terms. Login: badge art beside real form, scan animation after successful session only. Rules: scrollable readable page, actual acceptance button and disabled state while sending. Room: 1440x900 reference art, top nav always visible, scene aspect 16:10 contained, no clipped hotspots. Desk x 30–58% y 62–86%; board x 56–90% y 12–43%; phone x 62–77% y 66–86%; actual positions follow assets/room.svg and reference CSS. Keyboard order desk, phone, board, settings; semantic buttons placed above art. Top bar room/missions/phone/standings/fair play/mode/logout.
Dossier: left case list, right paper reading panel; case title and public status, authorized sections, current challenge and submission form, locked stages generic. Under 768px stack vertically. Phone: dark compact panel with team, directory, inbox tabs; links scoped to occupied member slots only. Wanted board: poster cards in grid, public status stamp and text, torn/crossed upheld sanctions, visible overturned correction. Standings: accessible table, distinct from posters. Admin: ordinary clear forms, revision/time/validation states; no decorative obstacles. Outro: restrained fade, text summary, skip.

## States

Loading skeleton with aria-busy (no fake content), empty explanatory copy, sealed generic message, released, current, accepted, restricted, expired, stale, retry. Focus returns to trigger on closing overlay; escape closes optional panels not rules. Enter advances intro only when no editable field focused. Reduced motion disables transforms/scan/fades. Mobile uses list navigation if art too small; never require pointer precision. Screenreader gets label, status, text transcript; decorative SVG alt empty. No audio autoplay. Art fallback preserves all functions.

## Implementation

Reference tokens in prototype/style.css. Copy approved public SVGs into B-owned plugin static/assets; only public shell art. Keep private dossier/scene assets out of static. SVGs no scripts, external references or embedded secret content. Inline icons can use same strokes. Actual final title/dialogue/story assets beyond generic shell provided by authors privately. No external font or image CDN necessary. Prototype is visual contract, not production auth.
