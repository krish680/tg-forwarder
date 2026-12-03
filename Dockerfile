FROM python:3.13-slim

WORKDIR /app

# Install system utilities needed for SQLite & async build tools
RUN apt-get update && apt-get install -y --no-install-recommends \
    gcc \
    libsqlite3-dev \
    && rm -rf /var/lib/apt/lists/*

# Install Python dependencies
COPY requirements.txt .
RUN pip install --no-cache-dir --upgrade pip && \
    pip install --no-cache-dir -r requirements.txt

# Copy project files
COPY . .

# Expose FastAPI port
EXPOSE 8080

# Execute migrations and run Web + Bot worker concurrently
CMD ["sh", "-c", "python -m app.db.migrate && python -m app.main & python -m app.bot.runner"]
