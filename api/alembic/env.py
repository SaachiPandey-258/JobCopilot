"""Alembic environment configuration."""

from logging.config import fileConfig

from sqlalchemy import engine_from_config, pool

from alembic import context
from app.agent import models as agent_models  # noqa: F401
from app.auth import models as auth_models  # noqa: F401
from app.core.config import settings
from app.db.base import Base
from app.fit import models as fit_models  # noqa: F401
from app.internships import models as internship_models  # noqa: F401
from app.matching import models as matching_models  # noqa: F401
from app.onboarding import models as onboarding_models  # noqa: F401
from app.resumes import models as resume_models  # noqa: F401
from app.retrieval import models as retrieval_models  # noqa: F401
from app.tracker import models as tracker_models  # noqa: F401

config = context.config
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

config.set_main_option("sqlalchemy.url", settings.database_url_sync)
target_metadata = Base.metadata


def run_migrations_offline() -> None:
    """Run migrations in 'offline' mode."""
    url = config.get_main_option("sqlalchemy.url")
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    """Run migrations in 'online' mode."""
    connectable = engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )
    with connectable.connect() as connection:
        context.configure(connection=connection, target_metadata=target_metadata)
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
