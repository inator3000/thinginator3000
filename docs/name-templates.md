# Name templates

A thing does not need a name. Leave the name empty and the thing is named by its class's
**name template**, and the name stays up to date: change its maker, model or a field
the template uses, rename the class or change its template, and the name changes too.

Type a name and it stays as typed. Clear it again and the template names the thing once more.

Renaming things with **Edit N things** types their names. Undo that edit and a thing its
template named before is named by the template again.

## Templates

A class's template is a line of text with tokens in braces:

```
{class} {maker} {model} {Capacity}
```

| Token | What it puts in the name |
|---|---|
| `{class}` | The class's name (`HDD`) |
| `{maker}` (or `{manufacturer}`) | Details → Manufacturer |
| `{model}` | Details → Model |
| `{serial}` | Details → Serial number |
| `{<field name>}` | The thing's value of one of the class's fields |

- A field is written by its name, in any case, spaces and all: `{Capacity}`,
  `{capacity}`, `{BIOS version}`. Several spaces inside the braces count as one.
- A built-in token wins over a class field with the same name (`{model}` is always
  Details → Model).
- Slots (item fields) cannot be used.
- A class with no template uses `{class} {maker} {model}`.

## How values are written

- A number has its unit after it: `2 TB`.
- A yes/no field puts its own name in when it is yes (`{ECC}` → `ECC`) and nothing when it is no.
- A date is written `2026-11-29`; anything else as it was typed.
- A token with no value puts nothing in: no double spaces, no empty `()` or `[]`, and no
  dash or comma left hanging at either end.
- When none of the template's tokens (besides `{class}`) has a value, the thing is
  called `Untitled HDD` (`Untitled thing` when it has no class).
- Names are cut at 200 characters.

## Several classes

A thing with several classes is named by the first one (the order on its page). A thing
with no class uses `{class} {maker} {model}` without the class: `WD Red`.

## Changing a class

Saving a class (a new name, a new template, renamed or deleted fields) renames its things
that have no typed name. That runs in the background a few hundred things at a time; it
adds no History entry and does not count as an edit of the thing.

When a field is renamed, the template is rewritten to use its new name. The class editor
does that as the name is typed, field by field, so two fields can even swap names and keep
their tokens. A class saved through the API renames the tokens of each renamed field unless
its old name is now another field's: a swap of names is not followed there.

A template naming a field that no longer exists (deleted, say) keeps the token, which then puts nothing in
the name; the class editor marks it so it can be fixed. Saving a template that names
something the class does not have is refused (`422 class.name_template_unknown`).

## API

- `POST /api/things` and `PATCH /api/things/{id}`: `name` may be left out, `null` or blank,
  meaning the template names the thing. Every thing has `name_is_auto` (true when the
  template named it); `name` is always the name to show, search and sort by.
- Classes have `name_template` (`null`: the default) and `name_template_unknown` (tokens
  that name nothing). A `PUT` that leaves `name_template` out keeps the class's template.
- Exports carry both; an import brings them along. An imported thing with no name
  (Thinginator or Homebox export) is named by its template.
