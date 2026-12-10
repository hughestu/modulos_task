"""Import every ORM model so its table is registered on `Base.metadata`.

Alembic autogenerate and SQLAlchemy relationship resolution both need all models
imported. Add new model modules here.
"""

# pyright: reportUnusedImport=false
from api.classifications.models import ClassificationDb  # noqa: F401
