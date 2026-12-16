"""
Pydantic response models for the read-only catalog HTTP API.

Every model declares ``model_config = ConfigDict(from_attributes=True)``
so routers build responses directly from the plain dataclasses returned
by the read services with ``SomeSchema.model_validate(value)``. Import
the models from their submodules, for example
:mod:`app.schemas.records` and :mod:`app.schemas.sources`.
"""
