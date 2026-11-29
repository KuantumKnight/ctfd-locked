# Interface design

## Shared shell

Ship an immersive detective experience and a compact event interface. Both must support missions, dossiers, attempts, phone messages, leaderboard, preferences and logout. Maintain stable deep links across the two modes and resolve the same server data projections. Store mode as a preference with a compact fallback.

## Interaction standards

Provide visible focus, landmark navigation, meaningful labels, a responsive layout and readable status text. Support reduced motion and muted audio by default until user interaction. Focus returns to the initiating control when closing a panel. Expose submission and reconnect results to assistive technology without repeated announcements.

## Error and loading states

Provide distinct loading, empty, locked, expired-session and retry states. Preserve the intended route during sign-in. After network failure during submission, reconcile with authoritative progress before offering a retry. Optional media failures should leave all core actions reachable.

## Parity tests

Rehearse the complete solve path in each mode, switch modes from a mission and confirm progress continuity. Run keyboard-only and mobile checks on both modes. Verify failed media and slow network behavior.
