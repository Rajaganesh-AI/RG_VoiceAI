# 🎬 RG Cinemas Voice Agent

A production-ready, real-time conversational AI voice assistant for booking movie tickets at RG Cinemas India. Built with Python, FastAPI, LiveKit, and OpenAI.

## 🌟 Features

- **Real-time Voice Interaction**: Low-latency speech-to-speech conversation
- **Natural Language Understanding**: Powered by OpenAI GPT-4o
- **Indian Context Aware**: Handles Indian accents, names, and cultural context
- **Multi-City Support**: Chennai, Coimbatore, Bengaluru
- **Session Management**: Redis-backed session state
- **WebSocket Streaming**: Real-time audio streaming via LiveKit
- **Production Ready**: Docker, logging, error handling, health checks

## 📁 Project Structure

```
rgcinema-voice-agent/
├── app/
│   ├── __init__.py
│   ├── main.py                 # FastAPI application entry point
│   ├── config.py               # Configuration management
│   ├── models.py               # Pydantic models
│   ├── booking_agent.py        # Core booking logic
│   ├── voice_handler.py        # LiveKit voice processing
│   ├── llm_service.py          # OpenAI integration
│   ├── tts_service.py          # Text-to-Speech service
│   ├── stt_service.py          # Speech-to-Text service
│   ├── session_manager.py      # Redis session management
│   ├── websocket_handler.py    # WebSocket endpoints
│   └── utils.py                # Utility functions
├── tests/
│   ├── __init__.py
│   ├── test_booking_agent.py
│   ├── test_models.py
│   └── test_api.py
├── docs/
│   └── API.md
├── scripts/
│   ├── start.sh
│   └── setup_env.sh
├── static/
│   └── demo.html               # Web demo interface
├── templates/
│   └── index.html
├── .env.example
├── .gitignore
├── docker-compose.yml
├── Dockerfile
├── requirements.txt
├── pyproject.toml
└── README.md
```

## 🚀 Quick Start

### Prerequisites

- Python 3.11+
- Redis Server
- VS Code (recommended)
- Docker & Docker Compose (optional)

### Step 1: Clone and Setup Environment

```bash
# Create project directory
mkdir rgcinema-voice-agent
cd rgcinema-voice-agent

# Create virtual environment
python -m venv venv

# Activate virtual environment
# On Windows:
venv\Scripts\activate
# On macOS/Linux:
source venv/bin/activate

# Install dependencies
pip install -r requirements.txt
```

### Step 2: Configure Environment Variables

```bash
# Copy example environment file
cp .env.example .env

# Edit .env with your API keys
```

Required API Keys:
- `OPENAI_API_KEY`: Get from https://platform.openai.com/api-keys
- `LIVEKIT_API_KEY`: Get from https://cloud.livekit.io
- `LIVEKIT_API_SECRET`: Get from https://cloud.livekit.io
- `ELEVENLABS_API_KEY`: Get from https://elevenlabs.io (optional)

### Step 3: Start Redis

```bash
# Using Docker
docker run -d --name redis -p 6379:6379 redis:alpine

# Or install locally (Ubuntu)
sudo apt install redis-server
sudo systemctl start redis

# Or install locally (macOS)
brew install redis
brew services start redis

# Or install locally (Windows)
# Download from https://github.com/microsoftarchive/redis/releases
```

### Step 4: Run the Application

```bash
# Development mode
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000

# Production mode
uvicorn app.main:app --host 0.0.0.0 --port 8000 --workers 4
```

### Step 5: Access the Application

- **API Documentation**: http://localhost:8000/docs
- **Web Demo**: http://localhost:8000/demo
- **Health Check**: http://localhost:8000/health

## 🐳 Docker Deployment

```bash
# Build and run with Docker Compose
docker-compose up -d

# View logs
docker-compose logs -f

# Stop services
docker-compose down
```

## 📖 VS Code Setup

### Recommended Extensions

1. **Python** (ms-python.python)
2. **Pylance** (ms-python.vscode-pylance)
3. **Docker** (ms-azuretools.vscode-docker)
4. **REST Client** (humao.rest-client)
5. **GitLens** (eamodio.gitlens)

### VS Code Settings

Create `.vscode/settings.json`:

```json
{
    "python.defaultInterpreterPath": "${workspaceFolder}/venv/bin/python",
    "python.linting.enabled": true,
    "python.linting.pylintEnabled": true,
    "python.formatting.provider": "black",
    "editor.formatOnSave": true,
    "python.testing.pytestEnabled": true,
    "python.testing.pytestArgs": ["tests"]
}
```

### Launch Configuration

Create `.vscode/launch.json`:

```json
{
    "version": "0.2.0",
    "configurations": [
        {
            "name": "FastAPI",
            "type": "python",
            "request": "launch",
            "module": "uvicorn",
            "args": ["app.main:app", "--reload", "--port", "8000"],
            "jinja": true,
            "justMyCode": true
        },
        {
            "name": "Python: Current File",
            "type": "python",
            "request": "launch",
            "program": "${file}",
            "console": "integratedTerminal"
        }
    ]
}
```

## 🧪 Testing

```bash
# Run all tests
pytest

# Run with coverage
pytest --cov=app --cov-report=html

# Run specific test file
pytest tests/test_booking_agent.py -v
```

## 📡 API Endpoints

| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/health` | Health check |
| GET | `/docs` | Swagger documentation |
| POST | `/api/v1/session/start` | Start new booking session |
| POST | `/api/v1/session/{session_id}/message` | Send text message |
| DELETE | `/api/v1/session/{session_id}` | End session |
| GET | `/api/v1/movies` | List available movies |
| GET | `/api/v1/cities` | List available cities |
| WS | `/ws/voice/{session_id}` | WebSocket for voice streaming |

## 🔧 Configuration Options

| Variable | Description | Default |
|----------|-------------|---------|
| `DEBUG` | Enable debug mode | `false` |
| `REDIS_URL` | Redis connection URL | `redis://localhost:6379` |
| `OPENAI_API_KEY` | OpenAI API key | Required |
| `OPENAI_MODEL` | OpenAI model to use | `gpt-4o` |
| `LIVEKIT_URL` | LiveKit server URL | Required for voice |
| `TTS_PROVIDER` | TTS provider (openai/elevenlabs) | `openai` |
| `SESSION_TIMEOUT` | Session timeout in seconds | `300` |

## 🎯 Usage Examples

### Text-based Interaction

```python
import requests

# Start session
response = requests.post("http://localhost:8000/api/v1/session/start")
session_id = response.json()["session_id"]

# Send message
response = requests.post(
    f"http://localhost:8000/api/v1/session/{session_id}/message",
    json={"text": "I want to book tickets for Animal in Chennai"}
)
print(response.json()["response"])
```

### WebSocket Voice Interaction

```javascript
const ws = new WebSocket("ws://localhost:8000/ws/voice/session123");

ws.onmessage = (event) => {
    const data = JSON.parse(event.data);
    if (data.type === "audio") {
        // Play audio response
        playAudio(data.audio);
    } else if (data.type === "text") {
        console.log("Agent:", data.text);
    }
};

// Send audio data
ws.send(JSON.stringify({
    type: "audio",
    audio: base64AudioData
}));
```

## 📊 Monitoring

The application exposes Prometheus metrics at `/metrics`:

- `booking_sessions_total`: Total booking sessions
- `booking_completions_total`: Successful bookings
- `response_time_seconds`: API response times
- `voice_latency_seconds`: Voice processing latency

## 🔐 Security

- All API endpoints require authentication in production
- Environment variables for sensitive data
- Rate limiting on all endpoints
- Input validation and sanitization
- CORS configuration for web clients

## 🤝 Contributing

1. Fork the repository
2. Create a feature branch
3. Commit your changes
4. Push to the branch
5. Create a Pull Request

## 📄 License

MIT License - see LICENSE file for details.

## 🆘 Support

For issues and questions:
- Create a GitHub issue
- Email: support@rgcinemas.com
