# Storyboard — exact screen sequence

1. Landing: agency emblem, KN1GHTS, countdown "EVENT OPENS IN", Join recruitment / Sign in. At start replace timer with OPEN; server controls event state.
2. Register: "Recruitment file", team setup using native CTFd flow, name/email/password fields as configured; success shows sign-in or session according to upstream; error inline. No extra personal data required. Join/create team max 3 enforced by server.
3. Sign in: "Present agency credentials", badge illustration, native email/name/password form; after successful session only animate scan 180ms, unlock door 180ms. Failure stays form, never simulate success in production.
4. First-login intro, max approximately 10–15 seconds at normal pace; every line advance with Enter or Next. Skip intro is explicit; no automatic replay. Director dialogue:
   - "You're in. Welcome to KN1GHTS." (door/room)
   - "Every file is a case. Open the dossier on the desk." (desk highlight)
   - "Work through each case in order. New files arrive in waves." (desk)
   - "Your phone holds team details and agency updates." (phone)
   - "Check the board for published Fair Play decisions. Standings are in the top bar." (board)
   - "Read the rules before you begin. Good luck." (rules transition)
     Skipping records skipped, routes to rules. Native mode may bypass tutorial by recording skipped; rules still mandatory.
5. Rules: full active revision, explicit I accept button; acceptance server result opens room or native CTFd. No skip, no Enter shortcut from tutorial; ordinary accessible button activation permitted.
6. Room: desk, phone, board, stable top bar. Desk opens cases list; Back returns focus. Phone opens own team/directory/inbox; board opens wanted records; separate standings top bar. Settings mode switch to native CTFd; no new intro. If art fails, list navigation.
7. Dossier: sealed card before publication (curated only); released file shows sections/current stage; accepted solve → update next stage from response/refetch; incorrect → neutral status; no future content. End case → completed stamp.
8. Wanted board: reviewed public record, under appeal label, decision upheld torn/crossed poster, overturned restored with correction; never show raw incident/evidence. Standings separately.
9. Outro: only server-authorized after designated final set complete; director "All assigned files are closed. Your final report is ready." then summary, return to standings; skip permitted, no replay auto.
   All mock content in prototype is explicitly synthetic. Final actual mission narratives, event rule text and author artwork are organizer-provided, never infer them from mock text.
