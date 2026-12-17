FROM python:3.12-slim
COPY --from=ghcr.io/astral-sh/uv:0.13.5 /uv /bin/uv
WORKDIR /app

# Dependencies change less than the code, so they get their own cached layer.
COPY pyproject.toml uv.lock ./
RUN uv sync --locked --no-dev --no-install-project

COPY src ./src
COPY cases ./cases
RUN uv sync --locked --no-dev --no-editable

RUN useradd app && install -d -o app runs
USER app
EXPOSE 8000
CMD [".venv/bin/uvicorn", "traceverdict.api:app", "--host", "0.0.0.0", "--port", "8000"]
