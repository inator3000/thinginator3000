# Changelog

## Unreleased

- First scaffold: sign-in, invites, users, workspaces, API tokens and settings.
- Things API: Things nested without limit (places are Things too), moves that refuse cycles, deletes that move or delete what a Thing holds, per-Thing history, tags, places and a dashboard summary.
- Things UI: dashboard, Things list (search, filters, rows or cards), Thing page (details, what is inside, where it lives, purchase and warranty, notes and tags, history), Places, and drawers to add, edit, move and delete.
- Classes API: workspace classes (templates) with ordered text, number and item fields; a Thing carries several classes and fills their values; item fields are slots its children fill, with a required minimum, an optional maximum (the server refuses one more), an accepted class (a soft rule, flagged) and per-Thing min/max overrides; slot candidates; needs-attention and class counts on the dashboard.
