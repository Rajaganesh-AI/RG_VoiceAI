"""
Main FastAPI Application for RG Cinemas Voice Agent.
Entry point for the API server.
"""

import asyncio
from contextlib import asynccontextmanager
from datetime import datetime
from typing import Optional
import structlog
from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect, Query, Depends, UploadFile, File
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import HTMLResponse, FileResponse, StreamingResponse
from prometheus_client import Counter, Histogram, generate_latest, CONTENT_TYPE_LATEST
from starlette.responses import Response
import base64
import io

from app.config import get_settings, CINEMA_CONFIG, MOVIES_DATA
from app.models import (
    StartSessionResponse, MessageRequest, MessageResponse,
    MovieListResponse, CityListResponse, Movie, BookingConfirmation,
    HealthResponse, ErrorResponse, BookingState
)
from app.session_manager import SessionManager, InMemorySessionManager, get_session_manager
from app.booking_agent import BookingAgent
from app.websocket_handler import VoiceWebSocketHandler

# Configure structured logging
structlog.configure(
    processors=[
        structlog.stdlib.filter_by_level,
        structlog.stdlib.add_logger_name,
        structlog.stdlib.add_log_level,
        structlog.processors.TimeStamper(fmt="iso"),
        structlog.processors.JSONRenderer()
    ],
    wrapper_class=structlog.stdlib.BoundLogger,
    context_class=dict,
    logger_factory=structlog.stdlib.LoggerFactory(),
)

logger = structlog.get_logger(__name__)

# Prometheus metrics
REQUEST_COUNT = Counter(
    'rgcinema_requests_total',
    'Total requests',
    ['method', 'endpoint', 'status']
)
REQUEST_LATENCY = Histogram(
    'rgcinema_request_latency_seconds',
    'Request latency',
    ['method', 'endpoint']
)
BOOKING_SESSIONS = Counter(
    'rgcinema_booking_sessions_total',
    'Total booking sessions created'
)
BOOKING_COMPLETIONS = Counter(
    'rgcinema_booking_completions_total',
    'Total bookings completed'
)

# Global instances
settings = get_settings()
session_manager: Optional[SessionManager | InMemorySessionManager] = None
booking_agent: Optional[BookingAgent] = None
voice_handler: Optional[VoiceWebSocketHandler] = None


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan manager."""
    global session_manager, booking_agent, voice_handler
    
    logger.info("Starting RG Cinemas Voice Agent", version=settings.app_version)
    
    # Initialize components
    try:
        # Try Redis, fall back to in-memory
        session_manager = get_session_manager(use_redis=True)
        await session_manager.connect()
    except Exception as e:
        logger.warning("Redis unavailable, using in-memory storage", error=str(e))
        session_manager = get_session_manager(use_redis=False)
        await session_manager.connect()
    
    booking_agent = BookingAgent()
    voice_handler = VoiceWebSocketHandler(session_manager, booking_agent)
    
    logger.info("Application startup complete")
    
    yield
    
    # Cleanup
    logger.info("Shutting down application")
    if session_manager:
        await session_manager.disconnect()


# Create FastAPI app
app = FastAPI(
    title="RG Cinemas Voice Agent",
    description="Real-time voice assistant for booking movie tickets at RG Cinemas India",
    version=settings.app_version,
    lifespan=lifespan,
    docs_url="/docs",
    redoc_url="/redoc"
)

# CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # Allow all for demo
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# Health check endpoint
@app.get("/health", response_model=HealthResponse, tags=["System"])
async def health_check():
    """Check application health status."""
    services = {"api": "healthy"}
    
    # Check Redis
    try:
        if session_manager:
            await session_manager.session_exists("health-check")
            services["session_store"] = "healthy"
    except Exception:
        services["session_store"] = "unhealthy"
    
    return HealthResponse(
        status="healthy",
        version=settings.app_version,
        timestamp=datetime.utcnow(),
        services=services
    )


# Metrics endpoint
@app.get("/metrics", tags=["System"])
async def metrics():
    """Prometheus metrics endpoint."""
    return Response(content=generate_latest(), media_type=CONTENT_TYPE_LATEST)


# Session endpoints
@app.post("/api/v1/session/start", response_model=StartSessionResponse, tags=["Session"])
async def start_session():
    """Start a new booking session."""
    session = await session_manager.create_session()
    BOOKING_SESSIONS.inc()
    
    welcome_message = booking_agent.get_welcome_message()
    session.add_message("assistant", welcome_message)
    await session_manager.save_session(session)
    
    logger.info("Session started", session_id=session.session_id)
    
    return StartSessionResponse(
        session_id=session.session_id,
        message=welcome_message,
        state=session.state
    )


@app.post("/api/v1/session/{session_id}/message", response_model=MessageResponse, tags=["Session"])
async def send_message(session_id: str, request: MessageRequest):
    """Send a text message to the booking agent."""
    session = await session_manager.get_session(session_id)
    
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")
    
    # Record user message
    session.add_message("user", request.text)
    
    # Process with booking agent
    response = booking_agent.process_message(session, request.text)
    
    # Record agent response
    session.add_message("assistant", response)
    
    # Check if booking completed
    is_complete = session.state == BookingState.COMPLETED
    if is_complete:
        BOOKING_COMPLETIONS.inc()
    
    # Save session
    await session_manager.save_session(session)
    
    logger.info(
        "Message processed",
        session_id=session_id,
        state=session.state.value,
        is_complete=is_complete
    )
    
    return MessageResponse(
        session_id=session_id,
        response=response,
        state=session.state,
        booking=session.booking if session.booking.movie else None,
        is_complete=is_complete
    )


@app.post("/api/v1/session/{session_id}/voice", tags=["Session"])
async def send_voice_message(session_id: str, audio: UploadFile = File(...)):
    """Send a voice message to the booking agent."""
    session = await session_manager.get_session(session_id)
    
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")
    
    try:
        # Read audio file
        audio_data = await audio.read()
        
        # Transcribe using OpenAI Whisper
        from app.stt_service import get_stt_service
        stt_service = get_stt_service()
        
        transcript = await stt_service.transcribe(audio_data, format="webm")
        
        if not transcript:
            return {
                "session_id": session_id,
                "transcript": "",
                "response": "Sorry, I couldn't understand that. Could you please try again?",
                "state": session.state.value
            }
        
        # Record user message
        session.add_message("user", transcript)
        
        # Process with booking agent
        response = booking_agent.process_message(session, transcript)
        
        # Record agent response
        session.add_message("assistant", response)
        
        # Check if booking completed
        is_complete = session.state == BookingState.COMPLETED
        
        # Save session
        await session_manager.save_session(session)
        
        # Generate TTS audio response
        audio_response = None
        try:
            from app.tts_service import get_tts_service
            tts_service = get_tts_service()
            audio_bytes = await tts_service.synthesize(response)
            audio_response = base64.b64encode(audio_bytes).decode('utf-8')
        except Exception as e:
            logger.warning("TTS failed", error=str(e))
        
        return {
            "session_id": session_id,
            "transcript": transcript,
            "response": response,
            "audio": audio_response,
            "state": session.state.value,
            "is_complete": is_complete
        }
        
    except Exception as e:
        logger.error("Voice processing failed", error=str(e))
        raise HTTPException(status_code=500, detail=f"Voice processing failed: {str(e)}")


@app.post("/api/v1/tts", tags=["Voice"])
async def text_to_speech(request: MessageRequest):
    """Convert text to speech audio."""
    try:
        from app.tts_service import get_tts_service
        tts_service = get_tts_service()
        audio_bytes = await tts_service.synthesize(request.text)
        
        return StreamingResponse(
            io.BytesIO(audio_bytes),
            media_type="audio/mpeg",
            headers={"Content-Disposition": "attachment; filename=response.mp3"}
        )
    except Exception as e:
        logger.error("TTS failed", error=str(e))
        raise HTTPException(status_code=500, detail=f"TTS failed: {str(e)}")


@app.get("/api/v1/session/{session_id}", tags=["Session"])
async def get_session_status(session_id: str):
    """Get current session status and booking details."""
    session = await session_manager.get_session(session_id)
    
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")
    
    return {
        "session_id": session.session_id,
        "state": session.state.value,
        "booking": session.booking.model_dump() if session.booking else None,
        "is_complete": session.booking.is_complete() if session.booking else False,
        "created_at": session.created_at.isoformat(),
        "updated_at": session.updated_at.isoformat()
    }


@app.delete("/api/v1/session/{session_id}", tags=["Session"])
async def end_session(session_id: str):
    """End and delete a session."""
    deleted = await session_manager.delete_session(session_id)
    
    if not deleted:
        raise HTTPException(status_code=404, detail="Session not found")
    
    logger.info("Session ended", session_id=session_id)
    
    return {"message": "Session ended successfully", "session_id": session_id}


# Movie endpoints
@app.get("/api/v1/movies", response_model=MovieListResponse, tags=["Movies"])
async def list_movies(city: Optional[str] = Query(None, description="Filter by city")):
    """Get list of available movies."""
    movies = booking_agent.get_available_movies(city)
    
    return MovieListResponse(
        movies=[Movie(**m) for m in movies],
        count=len(movies)
    )


@app.get("/api/v1/cities", response_model=CityListResponse, tags=["Movies"])
async def list_cities():
    """Get list of available cities."""
    return CityListResponse(cities=CINEMA_CONFIG["cities"])


@app.get("/api/v1/showtimes", tags=["Movies"])
async def list_showtimes():
    """Get available showtimes."""
    return {"showtimes": CINEMA_CONFIG["showtimes"]}


@app.get("/api/v1/seat-categories", tags=["Movies"])
async def list_seat_categories():
    """Get available seat categories with pricing."""
    return {"categories": CINEMA_CONFIG["seat_categories"]}


@app.get("/api/v1/payment-methods", tags=["Movies"])
async def list_payment_methods():
    """Get available payment methods."""
    return {"methods": CINEMA_CONFIG["payment_methods"]}


# WebSocket endpoint for voice
@app.websocket("/ws/voice/{session_id}")
async def voice_websocket(websocket: WebSocket, session_id: str):
    """WebSocket endpoint for real-time voice interaction."""
    session = None
    
    try:
        session = await voice_handler.connect(websocket, session_id)
        
        while True:
            data = await websocket.receive_text()
            import json
            message = json.loads(data)
            await voice_handler.handle_message(websocket, session, message)
            
    except WebSocketDisconnect:
        logger.info("WebSocket disconnected", session_id=session_id)
    except Exception as e:
        logger.error("WebSocket error", session_id=session_id, error=str(e))
    finally:
        if session:
            await voice_handler.disconnect(session.session_id)


# Demo page
@app.get("/demo", response_class=HTMLResponse, tags=["Demo"])
async def demo_page():
    """Serve the demo HTML page."""
    html_content = '''
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>RG Cinemas Voice Agent Demo</title>
    <script src="https://cdn.tailwindcss.com"></script>
    <style>
        .chat-container { height: calc(100vh - 300px); min-height: 400px; }
        .message-user { background: linear-gradient(135deg, #667eea 0%, #764ba2 100%); }
        .message-agent { background: linear-gradient(135deg, #11998e 0%, #38ef7d 100%); }
        .recording { animation: pulse 1s infinite; background: #ef4444 !important; }
        @keyframes pulse {
            0%, 100% { opacity: 1; transform: scale(1); }
            50% { opacity: 0.8; transform: scale(1.05); }
        }
        .loading-dots::after {
            content: '';
            animation: dots 1.5s infinite;
        }
        @keyframes dots {
            0%, 20% { content: '.'; }
            40% { content: '..'; }
            60%, 100% { content: '...'; }
        }
    </style>
</head>
<body class="bg-gray-900 text-white min-h-screen">
    <div class="container mx-auto px-4 py-6 max-w-2xl">
        <!-- Header -->
        <div class="text-center mb-6">
            <h1 class="text-4xl font-bold bg-gradient-to-r from-purple-400 to-pink-600 bg-clip-text text-transparent">
                🎬 RG Cinemas
            </h1>
            <p class="text-gray-400 mt-2">Voice Booking Assistant</p>
        </div>
        
        <!-- Chat Container -->
        <div class="bg-gray-800 rounded-2xl shadow-xl overflow-hidden">
            <!-- Messages -->
            <div id="messages" class="chat-container overflow-y-auto p-4 space-y-4">
                <!-- Messages will be added here -->
            </div>
            
            <!-- Input Area -->
            <div class="bg-gray-700 p-4">
                <div class="flex gap-3">
                    <input 
                        type="text" 
                        id="textInput" 
                        placeholder="Type your message or use microphone..."
                        class="flex-1 bg-gray-600 rounded-xl px-4 py-3 focus:outline-none focus:ring-2 focus:ring-purple-500 text-white"
                        onkeypress="if(event.key === 'Enter' && !event.shiftKey) { event.preventDefault(); sendMessage(); }"
                    >
                    <button 
                        onclick="sendMessage()"
                        id="sendBtn"
                        class="bg-purple-600 hover:bg-purple-700 px-6 py-3 rounded-xl font-semibold transition disabled:opacity-50"
                    >
                        Send
                    </button>
                    <button 
                        id="voiceBtn"
                        onclick="toggleVoice()"
                        class="bg-green-600 hover:bg-green-700 px-4 py-3 rounded-xl font-semibold transition text-xl"
                        title="Hold to record voice"
                    >
                        🎤
                    </button>
                </div>
                <p id="status" class="text-gray-400 text-sm mt-2 text-center h-5"></p>
            </div>
        </div>
        
        <!-- Quick Actions -->
        <div class="mt-4 flex flex-wrap gap-2 justify-center">
            <button onclick="quickMessage('Book tickets for Animal')" class="bg-gray-700 hover:bg-gray-600 px-3 py-2 rounded-lg text-sm transition">
                🎬 Animal
            </button>
            <button onclick="quickMessage('Book Salaar in Bengaluru')" class="bg-gray-700 hover:bg-gray-600 px-3 py-2 rounded-lg text-sm transition">
                🎬 Salaar
            </button>
            <button onclick="quickMessage('Tomorrow evening, 2 platinum tickets')" class="bg-gray-700 hover:bg-gray-600 px-3 py-2 rounded-lg text-sm transition">
                🎫 Quick Book
            </button>
            <button onclick="startNewSession()" class="bg-red-600 hover:bg-red-700 px-3 py-2 rounded-lg text-sm transition">
                🔄 New Session
            </button>
        </div>
        
        <!-- Instructions -->
        <div class="mt-4 text-center text-gray-500 text-xs">
            <p>💡 Type a message and press Send, or click 🎤 to record voice</p>
            <p class="mt-1">Try: "Book 2 tickets for Animal in Chennai tomorrow evening"</p>
        </div>
    </div>

    <script>
        let sessionId = null;
        let isRecording = false;
        let mediaRecorder = null;
        let audioChunks = [];
        let audioContext = null;
        
        // Initialize
        async function init() {
            await startNewSession();
        }
        
        // Start new session
        async function startNewSession() {
            try {
                updateStatus('Starting new session...');
                const response = await fetch('/api/v1/session/start', { method: 'POST' });
                const data = await response.json();
                sessionId = data.session_id;
                
                document.getElementById('messages').innerHTML = '';
                addMessage('agent', data.message);
                updateStatus('Ready! Type or speak your message.');
            } catch (error) {
                updateStatus('❌ Failed to start session: ' + error.message);
            }
        }
        
        // Send text message
        async function sendMessage() {
            const input = document.getElementById('textInput');
            const text = input.value.trim();
            
            if (!text || !sessionId) return;
            
            const sendBtn = document.getElementById('sendBtn');
            sendBtn.disabled = true;
            
            addMessage('user', text);
            input.value = '';
            updateStatus('Processing...');
            
            try {
                const response = await fetch(`/api/v1/session/${sessionId}/message`, {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({ text })
                });
                
                const data = await response.json();
                addMessage('agent', data.response);
                
                if (data.is_complete) {
                    updateStatus('🎉 Booking completed!');
                } else {
                    updateStatus('Ready');
                }
            } catch (error) {
                updateStatus('❌ Error: ' + error.message);
                addMessage('agent', 'Sorry, something went wrong. Please try again.');
            } finally {
                sendBtn.disabled = false;
                input.focus();
            }
        }
        
        // Quick message
        function quickMessage(text) {
            document.getElementById('textInput').value = text;
            sendMessage();
        }
        
        // Add message to chat
        function addMessage(type, text) {
            const messages = document.getElementById('messages');
            const div = document.createElement('div');
            div.className = `flex ${type === 'user' ? 'justify-end' : 'justify-start'}`;
            
            const bubble = document.createElement('div');
            bubble.className = `max-w-[85%] px-4 py-3 rounded-2xl text-white shadow-lg ${type === 'user' ? 'message-user' : 'message-agent'}`;
            bubble.textContent = text;
            
            div.appendChild(bubble);
            messages.appendChild(div);
            messages.scrollTop = messages.scrollHeight;
        }
        
        // Update status
        function updateStatus(text) {
            document.getElementById('status').textContent = text;
        }
        
        // Toggle voice recording
        async function toggleVoice() {
            const btn = document.getElementById('voiceBtn');
            
            if (!isRecording) {
                // Start recording
                try {
                    const stream = await navigator.mediaDevices.getUserMedia({ 
                        audio: {
                            echoCancellation: true,
                            noiseSuppression: true,
                            sampleRate: 16000
                        } 
                    });
                    
                    mediaRecorder = new MediaRecorder(stream, {
                        mimeType: 'audio/webm;codecs=opus'
                    });
                    audioChunks = [];
                    
                    mediaRecorder.ondataavailable = (e) => {
                        if (e.data.size > 0) {
                            audioChunks.push(e.data);
                        }
                    };
                    
                    mediaRecorder.onstop = async () => {
                        const audioBlob = new Blob(audioChunks, { type: 'audio/webm' });
                        await sendVoiceMessage(audioBlob);
                        
                        // Stop all tracks
                        stream.getTracks().forEach(track => track.stop());
                    };
                    
                    mediaRecorder.start();
                    isRecording = true;
                    btn.classList.add('recording');
                    btn.textContent = '⏹️';
                    updateStatus('🔴 Recording... Click again to stop');
                    
                } catch (error) {
                    console.error('Microphone error:', error);
                    updateStatus('❌ Microphone access denied. Please allow microphone access.');
                }
            } else {
                // Stop recording
                if (mediaRecorder && mediaRecorder.state !== 'inactive') {
                    mediaRecorder.stop();
                }
                isRecording = false;
                btn.classList.remove('recording');
                btn.textContent = '🎤';
                updateStatus('Processing voice...');
            }
        }
        
        // Send voice message to server
        async function sendVoiceMessage(audioBlob) {
            try {
                addMessage('user', '🎤 [Voice message]');
                updateStatus('Transcribing...');
                
                const formData = new FormData();
                formData.append('audio', audioBlob, 'recording.webm');
                
                const response = await fetch(`/api/v1/session/${sessionId}/voice`, {
                    method: 'POST',
                    body: formData
                });
                
                if (!response.ok) {
                    throw new Error(`Server error: ${response.status}`);
                }
                
                const data = await response.json();
                
                // Show transcript if available
                if (data.transcript) {
                    // Update the last user message with actual transcript
                    const messages = document.getElementById('messages');
                    const lastUserMsg = messages.querySelector('.justify-end:last-of-type .message-user');
                    if (lastUserMsg) {
                        lastUserMsg.textContent = '🎤 "' + data.transcript + '"';
                    }
                }
                
                // Show agent response
                addMessage('agent', data.response);
                
                // Play audio response if available
                if (data.audio) {
                    playAudioResponse(data.audio);
                }
                
                if (data.is_complete) {
                    updateStatus('🎉 Booking completed!');
                } else {
                    updateStatus('Ready');
                }
                
            } catch (error) {
                console.error('Voice send error:', error);
                updateStatus('❌ Voice processing failed. Try typing instead.');
                addMessage('agent', 'Sorry, I had trouble processing your voice. Could you please type your message?');
            }
        }
        
        // Play audio response
        function playAudioResponse(base64Audio) {
            try {
                const audio = new Audio('data:audio/mp3;base64,' + base64Audio);
                audio.play().catch(e => console.log('Audio autoplay blocked:', e));
            } catch (error) {
                console.error('Audio playback error:', error);
            }
        }
        
        // Initialize on load
        init();
    </script>
</body>
</html>
    '''
    return HTMLResponse(content=html_content)


# Root redirect
@app.get("/", tags=["System"])
async def root():
    """Redirect to demo page."""
    return {"message": "Welcome to RG Cinemas Voice Agent API", "demo": "/demo", "docs": "/docs"}


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        "app.main:app",
        host=settings.host,
        port=settings.port,
        reload=settings.is_development
    )