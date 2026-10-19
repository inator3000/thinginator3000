# Changelog

## Unreleased

- First scaffold: sign-in, invites, users, workspaces, API tokens and settings.
- Things API: Things nested without limit (places are Things too), moves that refuse cycles, deletes that move or delete what a Thing holds, per-Thing history, tags, places and a dashboard summary.
- Things UI: dashboard, Things list (search, filters, rows or cards), Thing page (details, what is inside, where it lives, purchase and warranty, notes and tags, history), Places, and drawers to add, edit, move and delete.
- Classes API: workspace classes (templates) with ordered text, number and item fields; a Thing carries several classes and fills their values; item fields are slots its children fill, with a required minimum, an optional maximum (the server refuses one more), an accepted class (a soft rule, flagged) and per-Thing min/max overrides; slot candidates; needs-attention and class counts on the dashboard.
- Classes UI: Classes page and class editor (fields, types, units, required, slot minimum/maximum, accepted class, starter templates), class blocks on a Thing's page (values, slots with placeholders only for what is required, "Not recorded" line, per-thing slot limits, remove), a fill drawer (accepted class first, "will move", new thing with the class applied), classes in the add/edit form, and class counts on the dashboard. Fix: "It is a place" in the add form now saves.
- Theme: the page background, cards, borders and dividers use the UI kit's standard tokens, as every other app does (the design mock's darker page and lighter cards are gone); card padding and section spacing follow the kit too.
- Photos and documents: up to 20 photos per Thing (the first is its cover, shown in lists, cards, places and the dashboard; 480 px thumbnails without metadata; lightbox, change cover, delete) and documents (PDF, image or text; name, kind, download). Files live in the bind-mounted `thing-files/` directory next to the compose file; uploads refuse wrong types (422), files over 25 MB (413) and a disk below the reserve (507).
- History: an entry can be deleted from a Thing's History card (bin on hover with a mouse, ⋮ menu on a phone, after a confirm). The Thing itself does not change and the delete leaves no entry of its own; `DELETE /api/things/{thing_id}/events/{event_id}` answers 204, or 404 `thing.event_not_found` for an entry of another Thing.
