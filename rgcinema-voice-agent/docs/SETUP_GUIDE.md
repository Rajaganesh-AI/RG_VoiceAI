# RG Cinemas Voice Agent - Complete Setup Guide

This guide provides step-by-step instructions for setting up the RG Cinemas Voice Agent.

## Prerequisites

### Required Software

1. **Python 3.11+**
2. **VS Code** with Python extension
3. **Redis** (optional - falls back to in-memory)
4. **Git**

### Required API Keys

| Service | Required | Purpose |
|---------|----------|---------|
| OpenAI | Yes | LLM and TTS/STT |
| LiveKit | No | Voice streaming |
| ElevenLabs | No | Alternative TTS |

## Quick Start

### Step 1: Setup Environment

```bash
# Create and activate virtual environment
python3.11 -m venv venv
source venv/bin/activate  # Linux/Mac
# or: venv\Scripts\activate  # Windows

# Install dependencies
pip install -r requirements.txt
```

### Step 2: Configure

```bash
# Copy environment template
cp .env.example .env

# Edit .env and add your OPENAI_API_KEY
```

### Step 3: Start Redis (Optional)

```bash
# Using Docker
docker run -d -p 6379:6379 redis:alpine

# Or install locally
sudo apt install redis-server  # Ubuntu
brew install redis             # macOS
```

### Step 4: Run

```bash
# Development mode
uvicorn app.main:app --reload

# Or use the start script
./scripts/start.sh
```

### Step 5: Access

- Demo: http://localhost:8000/demo
- API Docs: http://localhost:8000/docs
- Health: http://localhost:8000/health

## VS Code Setup

### Required Extensions

1. Python (ms-python.python)
2. Pylance (ms-python.vscode-pylance)
3. Black Formatter (ms-python.black-formatter)

### Select Python Interpreter

1. Ctrl+Shift+P (Cmd+Shift+P on Mac)
2. Type "Python: Select Interpreter"
3. Choose `./venv/bin/python`

### Debug Configuration

Use the Run and Debug panel (Ctrl+Shift+D) and select:
- "FastAPI: Development" for development
- "Pytest: All Tests" for testing

## Testing

```bash
# Run all tests
pytest -v

# With coverage
pytest --cov=app
```

## Docker Deployment

```bash
# Build and run
docker-compose up -d

# View logs
docker-compose logs -f
```

## Troubleshooting

### Module not found
```bash
source venv/bin/activate
pip install -r requirements.txt
```

### Redis connection error
The app works without Redis using in-memory storage.

### Port in use
```bash
lsof -i :8000
kill -9 <PID>
```
