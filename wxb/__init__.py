"""wxb — the website-builder application package.

`builder.py` at the repo root is a thin shim: `python3 builder.py` calls
`wxb.app.main()`. Everything lives here, stdlib only, no build step.
"""

__version__ = "0.1.0"

# The on-disk/in-memory model schema version. migrate_model() upgrades anything
# older; MIGRATIONS in wxb/migrate.py holds one total + idempotent step per hop.
MODEL_VERSION = 2