"""Sphinx configuration for the Adriano documentation site."""

import os
import sys
import tomllib
from pathlib import Path

DOCS_DIR = Path(__file__).resolve().parent
BACKEND_DIR = DOCS_DIR.parent / "backend"

# Make ``app`` importable for autodoc.
sys.path.insert(0, str(BACKEND_DIR))

# Importing app modules must not need a database or real secrets, but
# ``app.main`` builds the application at import time and the settings
# require a database and a sign-in. These placeholders are never used:
# building the app and its OpenAPI document opens no connection.
for _name, _value in {
    "DATABASE_URL": "postgresql://docs:docs@localhost/docs",
    "OIDC_ISSUER": "https://login.example.com",
    "OIDC_AUDIENCE": "docs",
    "OIDC_CLIENT_ID": "docs",
    "OIDC_CLIENT_SECRET": "docs",
    "ENCRYPTION_KEY": "A" * 43 + "=",
}.items():
    os.environ.setdefault(f"ADRIANO_{_name}", _value)

# -- OpenAPI spec -----------------------------------------------------

GENERATED_DIR = DOCS_DIR / "_generated"


def _write_openapi(_app):
    """Write the FastAPI app's OpenAPI document for ``http-api.rst``.

    The spec is rendered from the application at build time, so the
    HTTP reference can never drift from the code. (``frontend/openapi.json``
    is only refreshed when a developer runs ``npm run gen:types`` against
    a live backend, so it can lag behind.)
    """
    import json

    from app.main import app as fastapi_app

    GENERATED_DIR.mkdir(exist_ok=True)
    target = GENERATED_DIR / "openapi.json"
    target.write_text(
        json.dumps(fastapi_app.openapi(), indent=2) + "\n",
        encoding="utf-8",
    )


# -- Python API stubs -------------------------------------------------

# Modules whose automodule stub needs more than the defaults.
_EXTRA_OPTIONS = {"app.database": [":exclude-members: metadata"]}


def _write_api_stubs(_app):
    """Write one ``automodule`` stub per module of the ``app`` package.

    ``developer/api/index.rst`` keeps the curated grouping and pulls the
    stubs in from ``_generated/api``, so the reference follows the code
    without hand-maintained per-module files.
    """
    import shutil

    api_dir = GENERATED_DIR / "api"
    shutil.rmtree(api_dir, ignore_errors=True)
    api_dir.mkdir(parents=True)

    package_dir = BACKEND_DIR / "app"
    names = []
    for path in sorted(package_dir.rglob("*.py")):
        rel = path.relative_to(BACKEND_DIR).with_suffix("")
        parts = list(rel.parts)
        if parts[-1] == "__init__":
            parts.pop()
        elif parts[-1].startswith("__"):
            continue
        names.append(".".join(parts))

    for name in names:
        title = f"``{name}``"
        lines = [
            title,
            "=" * len(title),
            "",
            f".. automodule:: {name}",
            "   :members:",
            "   :undoc-members:",
            "   :show-inheritance:",
            *(f"   {o}" for o in _EXTRA_OPTIONS.get(name, [])),
            "",
        ]
        (api_dir / f"{name}.rst").write_text("\n".join(lines), encoding="utf-8")

    # Top-level modules cannot be matched by a toctree glob (``*`` also
    # matches dots), so the index includes this generated list.
    top = [n for n in names if n.count(".") <= 1 and n != "app"]
    entries = ["   /_generated/api/app"] + [
        f"   /_generated/api/{n}"
        for n in top
        if not (package_dir / n.split(".", 1)[1]).is_dir()
    ]
    directive = [".. toctree::", "   :maxdepth: 1", "", *entries]
    (api_dir / "top-level.inc").write_text(
        "\n".join(directive) + "\n", encoding="utf-8"
    )


def setup(app):
    """Register the build-time hooks."""
    app.connect("builder-inited", _write_openapi)
    app.connect("builder-inited", _write_api_stubs)


# -- Project information ---------------------------------------------

with open(BACKEND_DIR / "pyproject.toml", "rb") as _f:
    _meta = tomllib.load(_f)

project = "Adriano"
author = "Michel Albert"
copyright = "Michel Albert"  # noqa: A001
release = _meta["project"]["version"]
version = ".".join(release.split(".")[:2])

# -- General ----------------------------------------------------------

extensions = [
    "sphinx.ext.autodoc",
    "sphinx.ext.autosectionlabel",
    "sphinx.ext.intersphinx",
    "sphinx_autodoc_typehints",
    "michel_albert_sphinx",
    "sphinxcontrib.openapi",
]

# _static/screenshots/INVENTORY.rst is a working list of screenshots for
# authors, not a page of the site.
exclude_patterns = [
    "_build",
    "Thumbs.db",
    ".DS_Store",
    "_static/**/*.rst",
]

# Prefix section labels with the document path so identical headings on
# different pages do not collide: ``:ref:`user/searching:Filtering```.
autosectionlabel_prefix_document = True

autodoc_member_order = "bysource"
autodoc_default_options = {"show-inheritance": True}

# sphinx-autodoc-typehints cannot resolve guarded (TYPE_CHECKING-only)
# imports inside third-party packages (pydantic, SQLAlchemy, starlette)
# that surface when it inspects re-used names. Those are not ours.
suppress_warnings = [
    "sphinx_autodoc_typehints.forward_reference",
    "sphinx_autodoc_typehints.guarded_import",
]

intersphinx_mapping = {
    "python": ("https://docs.python.org/3", None),
}

# -- HTML output (michel-albert-design) -------------------------------

html_title = "Adriano"
html_logo = "_static/identity/adriano-mark.png"
html_favicon = "_static/identity/adriano-mark.png"
html_static_path = ["_static"]

# Non-visual theme options only; the design system owns the looks.
html_theme_options = {
    "repo_url": "https://github.com/exhuma/adriano",
    "repo_name": "exhuma/adriano",
    "edit_uri": "blob/master/docs",
    "features": [
        "content.code.copy",
        "navigation.top",
        "toc.follow",
    ],
}

# Backdrop style: "facets" (architecture viewpoints, structure) suits a
# catalog of architecture decisions.
michel_albert_backdrop_style = "facets"
