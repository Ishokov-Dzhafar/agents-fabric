# Task template

One task = one file in `tasks/`, named `NNN-short-slug.md`: a 3-digit number and a kebab-case slug, e.g. `001-create-note.md`. Numbers continue from the highest one in the folder and are never reused. The number is the task ID in branches and commits.

Copy everything below the line. Delete the hints in `<…>`.

---

# NNN: <Title: one behavior, no "and">

- **Type:** <Story | Bug>
- **Blocked by:** <links to tasks that must be merged first, e.g. [001-create-note](001-create-note.md); or "none">
- **Spec:** <link to the spec>

## Behavior

<One or two sentences: what works after this task that didn't before.>

## Edge cases

<The `EC-` numbers from the spec this task covers, e.g. EC-01, EC-04.>

## Acceptance criteria

- <Checkable statement. No "fast" or "user-friendly" without a number.>

## Bug details

<Bug only, delete for Story.>

- **Steps:** <how to reproduce>
- **Expected:** <what the spec says>
- **Actual:** <what happens>
- **Violates:** <`EC-` number or acceptance criterion>
