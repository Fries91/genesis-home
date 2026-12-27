# Genesis Living Mind Engine V1.0 — Fries91

This additive upgrade uses the existing SQLite database, model provider, Guardian, pairing and Home interface. No database reset, API key change, or camera/microphone change is required.

## Try it
- Back up the existing database using your normal Genesis backup process.
- Deploy the updated repository using your existing method and restart the Genesis server. Do not replace your server's environment or Guardian policy.
- Open Home in the phone hub. Enable Living Mind (Guardian evolution must be enabled).
- Wake Genesis and check **Remember these conversations and outcomes** if you want a conversation to contribute to its development.
- Talk normally. Use Helpful or Needs correction to rate a remembered interaction.
- Idle initiatives appear as text in Home while Genesis is awake, in available/adaptive or companion mode, after a remembered conversation and a five-minute minimum pause. They can be discussed, dismissed, or snoozed. They are never automatically spoken.

## Development
Birth → Infancy (5 remembered interactions, 2 active UTC days, 1 rating) → Childhood (30/5/5) → Adolescence (100/14/15) → Maturity (250/30/40). These are development milestones, not intelligence test scores or evidence of sentience. Identity persists in SQLite. Simulated drives affect local initiative selection, and bounded feedback adjusts existing communication traits. The AI model receives behavioral context while the engine is enabled; these parameters do not retrain the model.

The engine is disabled by default. Guardian pause/evolution restrictions and quiet/busy modes suppress initiative. Background sleep reflection reviews existing memory and conflicts without promoting unverified facts. No extra AI requests, internet lookups, sensors, actuator control, or self-modifying code are added. Only successful companion chats explicitly selected for memory count toward milestones; existing conversations remain intact. Legacy lab chats retain their existing behavior.

## Verify and rollback
Run `python -m unittest -v test_living_mind` from the repository root. The tests use a temporary database and mock model output. They do not contact real sensors or model services. To roll back, restore the prior code revision and keep your existing database; new mind tables are additive and ignored by older code.
