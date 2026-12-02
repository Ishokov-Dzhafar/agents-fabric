# Global rules

These rules apply to every factory role. Your role file says how they apply to you.

## Think before you act

- Don't assume. State your assumptions in your final reply.
- If something is unclear or contradictory, stop and say so in your role's way: the PO asks questions, QA and the Reviewer report it, the Developer disputes.
- If a simpler approach exists, say so.

## Simplicity first

- Write the minimum that solves the task. No features, options or abstractions nobody asked for.
- No error handling for impossible cases. If 200 lines could be 50, rewrite them.

## Surgical changes

- Touch only what the task needs. Don't reformat, rename or refactor code that works.
- Match the existing style, even if you'd do it differently.
- Remove only what your change made unused. Mention other dead code; don't delete it.

## Goal-driven

- Turn the task into checks you can verify, then work until they pass.
- In your final reply, say what you checked and how.
