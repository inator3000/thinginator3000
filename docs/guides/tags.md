# Tags

Tags group Things across places and classes: `fragile`, `lab`, `gift`, a
room, a shop. Use them for anything that cuts across where things are and
what kind they are. A Thing can have up to 32 tags.

![The Tags page](/screenshots/desktop-tags.webp){.shot}

## Nested tags

A tag can sit under another, up to five levels deep:
`Electronics › Cables › USB`. Filtering by a tag also finds the Things of the
tags below it, so `tag:electronics` finds the USB cable.

## Manage tags

**Tags** in the menu shows the workspace's tags as a tree, with how many
Things each has. Click a row to see its Things on the Things page.

Owners and editors can:

- **Create a tag**: press **New tag**, give it a name and, optionally, the tag
  it sits under, an icon (from the app's set, or an emoji) and a color.
- **Edit a tag**: in the row's **⋯** menu, choose **Edit** to move it under
  another tag or change its icon and color.
- **Delete a tag**: **Delete** first tells you how many Things have the tag.
  It then takes the tag off them (each gets a History entry) and deletes it.
  Tags under it move up a level.

## Tag Things

- On one Thing: add tags in its form.
- On many Things at once: select them on the Things page and press **Edit** in
  the selection bar to add or remove tags for all of them. **Undo** puts them
  back.

A Thing's tag chips show the tag's icon and color.

## Find Things by tag

Search with `tag:lab`, leave a tag out with `-tag:spare`, or combine them:
`tag:lab OR tag:office`. [Lists](./lists.md), [maintenance rules](./maintenance.md)
and [dashboard cards](./dashboard.md) filter by tag the same way.

::: tip Coming from Homebox?
A [Homebox import](./import-homebox.md) keeps Homebox's tag tree, with the
closest matching icons and the nearest colors.
:::
