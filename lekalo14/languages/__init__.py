"""The scanned languages: one file per language, the list in the order of the table.

A new language is a new file here with `LANGUAGE`, one word in the import
below and one word in `LANGUAGES`; `UNKNOWN` is the fallback for every file
no language claims.
"""
from __future__ import annotations

from . import (css, dockerfile, env, html, ini, javascript, json, markdown,
               php, python, shell, sql, systemd, toml, unknown, yaml)

LANGUAGES = (python.LANGUAGE, php.LANGUAGE, javascript.LANGUAGE, css.LANGUAGE,
             shell.LANGUAGE, sql.LANGUAGE, yaml.LANGUAGE, toml.LANGUAGE,
             ini.LANGUAGE, env.LANGUAGE, systemd.LANGUAGE, dockerfile.LANGUAGE,
             markdown.LANGUAGE, html.LANGUAGE, json.LANGUAGE)
UNKNOWN = unknown.LANGUAGE
