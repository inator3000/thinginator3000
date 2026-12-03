# Tags

Tags group Things across places and classes: `fragile`, `lab`, `gift`, a
room, a vendor. A Thing has up to 32 tags.

![The Tags page](/screenshots/desktop-tags.webp){.shot}

## Nested tags

A tag can sit under another, five levels at most:
`Electronics › Cables › USB`. Filtering by a tag finds the Things of the tags
below it too: `tag:electronics` finds the USB cable.

## The Tags page

**Tags** in the menu shows the workspace's tags as a tree, with how many
Things each has. A row opens the Things page filtered by that tag.

- **New tag** (owners and editors): a name, and optionally the tag it sits
  under, an icon (from the app's set, or an emoji) and a color.
- **Edit** in a row's ⋯ moves a tag under another, or changes its icon and
  color.
- **Delete** says first how many Things have the tag, then takes it off
  them (each with a History entry) and deletes it. The tags under it move up
  a level.

## Tagging Things

Add tags in a Thing's form, or to many Things at once from the Things page's
selection bar (**Edit** adds or removes tags for all of them, with Undo). A
Thing's tag chips show the tag's icon and color.

In searches: `tag:lab`, `-tag:spare`, `tag:lab OR tag:office`. Lists,
maintenance and dashboard cards filter by tag the same way.

A [Homebox import](./import-homebox.md) keeps its tag tree, icons (the
closest of the app's) and colors (the nearest of the app's).
