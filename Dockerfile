FROM python:3.12-slim

LABEL maintainer="qxzy-24"
LABEL description="RepoGuard — AI-powered GitHub security scanner Telegram bot"

# Prevent Python from writing .pyc files and enable unbuffered stdout
ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1

# Create a non-root user for security
RUN groupadd --gid 1000 scout && \
    useradd --uid 1000 --gid scout --create-home scout

WORKDIR /app

# Install dependencies first (cached layer)
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy application code
COPY bot.py scanner.py report.py state.py ./
COPY github-scout-bot.service ./

# Switch to non-root user
USER scout

CMD ["python", "bot.py"]
