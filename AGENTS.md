# Layout
- FastAPI + SQLAlchemy (async, SQLite) + LangChain, managed with Poetry. Source is in `src/`, run from the repo root.
- One module per feature under `src/api/<feature>/`: `models.py` (ORM), `schemas.py` (Pydantic), `routes.py` (router). Register each new model module in `src/api/db/models.py` and each router in `src/api/main.py`.
- The frontend is one page whose HTML lives in `src/api/frontend/routes.py` and is returned by `GET /`. There are no static files.


# URL Policy: No Trailing Slashes
- Declare routes as `@router.post("")` under a prefix, never `"/"`. `redirect_slashes=False` makes `/classifications/` a 404. The site root, `GET /`, is the one exception.


# Tooling Conventions
- Run Python tooling through Poetry, e.g. `poetry run ruff check`, `poetry run pyright`.
- This project has no tests, by choice. Don't add any.


# Dependency & Environment Safety
- Never run `poetry add` / `remove` / `update` / `lock` / `install`, `pip install`, or anything that creates or switches virtualenvs. Ask the user in chat instead.


# Safety & Privacy Rules
- Never search for, inspect, or summarize `.env` files by any means.
- Never print secret values (e.g. `LLM_API_KEY`) in chat, logs, diffs, or summaries.


# LLM Calls
- All LLM access goes through LangChain in `src/api/classifications/classifier.py`. Routes take the classifier as a dependency (`ClassifierDep`).
- The provider is OpenAI (`langchain-openai`), model `LLM_MODEL` (default `openai:gpt-6.2-sol`). Structured output uses `method="json_schema"`.


# Coding Practices
- Favor simple, readable, straightforward code with focused modules.
- Use informative exceptions and logging.
- Keep comments and docstrings short and useful to someone new to the repo; use single backticks for identifiers.


# Alembic Migrations
- You may create and edit migration files a schema change requires. SQLite needs batch mode (`render_as_batch=True`, already set in `alembic/env.py`).
- Never apply or roll back a migration (`alembic upgrade` / `downgrade`) on the user's database; the user does this.
