# NIRIKSHA Backend: API routes

Every route that was planned here is built. `openapi-current.json` is the contract; it is generated from the backend.

Conventions that the file cannot show: all routes need the launch token and, except for health and login, a session header. Errors have the form `{code, detail}`. Ids are UUIDs, times are ISO 8601 with an offset, and money is whole paise.

| Code | Status | Meaning |
|---|---|---|
| `missing_fields` | 422 | `detail` lists the fields that a document still needs, separated by commas |
| `template_format`, `template_not_readable`, `template_too_large`, `template_has_active_content`, `template_has_links`, `placeholder_malformed`, `placeholder_reserved` | 422 | why a supplied template was refused |
