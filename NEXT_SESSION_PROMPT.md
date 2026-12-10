Opus 5.5 as orchestrator, delegating to Claude subagents and Codex per the routing-work-across-claude-and-codex skill. Emprise account. Work in /Users/miguelthorpe/five-cuts on branch main (private repo Miguel-Thorpe/five-cuts).

State on 2026-12-10: five-cuts 0.2 is on main. Offline transcription (faster-whisper small.en), word and silence cuts that follow Nate Herk's filler rule, frame-aligned cuts, captions, cold opens, seam sound, test sheet. 19 unit tests pass. A real 30 fps iPhone take rendered three variants at -14.2 to -14.4 LUFS with no quality-check FAIL. Fable 5.2 and Codex Astra both reviewed it. Feedback ledger: ~/.claude/feedback-ledgers/emprise.md, rows E001 to E008 and E013 belong to this lane.

Open, in order:
1. Reconcile the ledger first: read the open rows for E001 to E013 and say the count by status.
2. Miguel recorded VSLs and content on 2026-12-11. Find the files (ask him for the folder only if Photos, AirDrop in ~/Downloads and iCloud Drive turn up nothing). Run each take through five-cuts with hooks from the picking-viral-hooks skill. Show him the five hooks before rendering.
3. If disk is at 25 GB free or more, run: bash setup.sh --with video-director --with earshot --deps. Then render with --sfx earshot and read each cut's QA report.
4. If the repo invites for Miguel's and Josh's Emprise emails are still pending, give Miguel the clicks: github.com/Miguel-Thorpe/five-cuts, Settings, Collaborators, Add people, the email, Read. Josh signs up at github.com/signup with his Emprise email first if he has no account.

Rules: no em dashes, American English, never send messages for him without his yes, never type passwords or codes, Emprise work never lands in ~/JourneyOS. Check ~/.journeyos-s2/mem_guard.sh before every render; one heavy job at a time. Finish with the review gate to SHIP, commit, push, ledger rows with proof, a Notion AI Command Center Handoff Log entry (lane Emprise), and the sign-off.
