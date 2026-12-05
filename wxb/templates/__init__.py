"""Content libraries: section presets, theme presets, swatches.

These are CONTENT, not logic -- they reference block types, so they live
server-side and ship in the schema (the client used to keep private copies
that could drift). Preset blocks are v2 nodes WITHOUT ids; the client mints
ids at insert time. Image presets carry asset "" -- the client's
fillPresetAssets resolves it against the media library at insert time.
"""