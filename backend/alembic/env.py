"""Alembic environment of the catalog schema.

The only import from the application is the metadata of its tables,
which autogenerate compares with the database: the migrations keep
working while the rest of the application changes. ``adriano migrate``
passes the database URL; the ``alembic`` command reads
``ADRIANO_DATABASE_URL`` from the environment.
"""

import os
from logging.config import fileConfig

from sqlalchemy import engine_from_config, pool

from alembic import context
from app.storage.postgres.models import Base

target_metadata = Base.metadata

#: Tables of libraries, which have migrations of their own.
_FOREIGN_TABLES = ("turnstile_", "purveyor_")


def _include_name(name, type_, _parent_names):
    """Leave the tables of libraries out of autogenerate."""
    return type_ != "table" or not name.startswith(_FOREIGN_TABLES)


# this is the Alembic Config object, which provides
# access to the values within the .ini file in use.
config = context.config

# Interpret the config file for Python logging.
# This line sets up loggers basically.
# Programmatic callers (the test suite) pass
# ``attributes["configure_logger"] = False`` so running migrations does
# not reconfigure (and disable) the caller's loggers.
if config.config_file_name is not None and config.attributes.get(
    "configure_logger", True
):
    fileConfig(config.config_file_name)

# A plain ``postgresql://`` DSN; the driver is added here. The config
# file format needs every % doubled.
_url = (
    config.attributes.get("database_url") or os.environ["ADRIANO_DATABASE_URL"]
)
config.set_main_option(
    "sqlalchemy.url",
    _url.replace("postgresql://", "postgresql+psycopg://", 1).replace(
        "%", "%%"
    ),
)

# other values from the config, defined by the needs of env.py,
# can be acquired:
# my_important_option = config.get_main_option("my_important_option")
# ... etc.


def run_migrations_offline() -> None:
    """
    Run migrations in 'offline' mode.

    This configures the context with just a URL and not an
    Engine, though an Engine is acceptable here as well. By
    skipping the Engine creation we don't even need a DBAPI to be
    available.

    Calls to context.execute() here emit the given string to the
    script output.
    """
    url = config.get_main_option("sqlalchemy.url")
    context.configure(
        url=url,
        target_metadata=target_metadata,
        include_name=_include_name,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )

    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    """
    Run migrations in 'online' mode.

    In this scenario we need to create an Engine and associate a
    connection with the context.
    """
    connectable = engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )

    with connectable.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            include_name=_include_name,
        )

        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
