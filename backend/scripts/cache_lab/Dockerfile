# Local benchmark accelerator: reuse installed production dependencies, mount exact source.
FROM portfolio-backend:latest
RUN pip install --index-url https://pypi.org/simple --no-cache-dir redis==5.2.1 pytest pytest-asyncio ruff
