"""
WebSocket Handler for RG Cinemas Voice Agent.
Manages real-time voice communication via WebSocket.
"""

import asyncio
import json
import base64
from typing import Optional, Dict, Any
from datetime import datetime
import structlog
from fastapi import WebSocket, WebSocketDisconnect

from app.session_manager import SessionManager, InMemorySessionManager
from app.booking_agent import BookingAgent
from app.stt_service import get_stt_service
from app.tts_service import get_tts_service
from app.models import Session

logger = structlog.get_logger(__name__)


class VoiceWebSocketHandler:
    """
    Handles WebSocket connections for voice-based interactions.
    Processes audio input, generates responses, and streams audio output.
    """
    
    def __init__(
        self,
        session_manager: SessionManager | InMemorySessionManager,
        booking_agent: BookingAgent
    ):
        self.session_manager = session_manager
        self.booking_agent = booking_agent
        self.stt_service = get_stt_service()
        self.tts_service = get_tts_service()
        self.active_connections: Dict[str, WebSocket] = {}
    
    async def connect(self, websocket: WebSocket, session_id: str) -> Optional[Session]:
        """
        Handle new WebSocket connection.
        """
        await websocket.accept()
        
        session = await self.session_manager.get_session(session_id)
        if not session:
            session = await self.session_manager.create_session()
            session_id = session.session_id
        
        self.active_connections[session_id] = websocket
        
        logger.info(
            "WebSocket connected",
            session_id=session_id,
            active_connections=len(self.active_connections)
        )
        
        welcome = self.booking_agent.get_welcome_message()
        await self._send_response(websocket, session_id, welcome)
        
        return session
    
    async def disconnect(self, session_id: str):
        """Handle WebSocket disconnection."""
        if session_id in self.active_connections:
            del self.active_connections[session_id]
        
        logger.info(
            "WebSocket disconnected",
            session_id=session_id,
            active_connections=len(self.active_connections)
        )
    
    async def handle_message(
        self,
        websocket: WebSocket,
        session: Session,
        message: Dict[str, Any]
    ):
        """Handle incoming WebSocket message."""
        message_type = message.get("type", "")
        
        try:
            if message_type == "audio":
                await self._handle_audio(websocket, session, message)
            elif message_type == "text":
                await self._handle_text(websocket, session, message)
            elif message_type == "ping":
                await websocket.send_json({"type": "pong", "timestamp": datetime.utcnow().isoformat()})
            elif message_type == "end_session":
                await self._handle_end_session(websocket, session)
            else:
                logger.warning("Unknown message type", type=message_type)
                await websocket.send_json({
                    "type": "error",
                    "message": f"Unknown message type: {message_type}"
                })
                
        except Exception as e:
            logger.error("Message handling failed", error=str(e))
            await websocket.send_json({
                "type": "error",
                "message": "An error occurred processing your request"
            })
    
    async def _handle_audio(
        self,
        websocket: WebSocket,
        session: Session,
        message: Dict[str, Any]
    ):
        """Process audio input and generate response."""
        audio_data = message.get("audio", "")
        audio_format = message.get("format", "wav")
        
        if not audio_data:
            await websocket.send_json({
                "type": "error",
                "message": "No audio data provided"
            })
            return
        
        await websocket.send_json({
            "type": "processing",
            "message": "Processing your audio..."
        })
        
        try:
            transcript = await self.stt_service.transcribe_base64(audio_data, audio_format)
            
            if not transcript:
                await self._send_response(
                    websocket,
                    session.session_id,
                    "Sorry, I didn't catch that. Could you please repeat?"
                )
                return
            
            logger.info(
                "Audio transcribed",
                session_id=session.session_id,
                transcript=transcript
            )
            
            await websocket.send_json({
                "type": "transcript",
                "text": transcript
            })
            
            session.add_message("user", transcript)
            response = self.booking_agent.process_message(session, transcript)
            session.add_message("assistant", response)
            await self.session_manager.save_session(session)
            await self._send_response(websocket, session.session_id, response)
            
        except Exception as e:
            logger.error("Audio processing failed", error=str(e))
            await self._send_response(
                websocket,
                session.session_id,
                "I'm having trouble processing that. Could you try again?"
            )
    
    async def _handle_text(
        self,
        websocket: WebSocket,
        session: Session,
        message: Dict[str, Any]
    ):
        """Process text input and generate response."""
        text = message.get("text", "").strip()
        
        if not text:
            return
        
        session.add_message("user", text)
        response = self.booking_agent.process_message(session, text)
        session.add_message("assistant", response)
        await self.session_manager.save_session(session)
        
        generate_audio = message.get("generate_audio", True)
        await self._send_response(
            websocket,
            session.session_id,
            response,
            include_audio=generate_audio
        )
    
    async def _handle_end_session(
        self,
        websocket: WebSocket,
        session: Session
    ):
        """Handle session end request."""
        await websocket.send_json({
            "type": "session_ended",
            "session_id": session.session_id,
            "booking_state": session.state.value,
            "message": "Thank you for choosing RG Cinemas!"
        })
        await self.session_manager.delete_session(session.session_id)
    
    async def _send_response(
        self,
        websocket: WebSocket,
        session_id: str,
        text: str,
        include_audio: bool = True
    ):
        """Send text and optional audio response."""
        await websocket.send_json({
            "type": "text",
            "session_id": session_id,
            "text": text
        })
        
        if include_audio:
            try:
                audio_base64 = await self.tts_service.synthesize_base64(text)
                await websocket.send_json({
                    "type": "audio",
                    "session_id": session_id,
                    "audio": audio_base64,
                    "format": "mp3"
                })
            except Exception as e:
                logger.error("TTS failed", error=str(e))


class ConnectionManager:
    """Manages multiple WebSocket connections."""
    
    def __init__(self):
        self.active_connections: Dict[str, WebSocket] = {}
    
    async def connect(self, session_id: str, websocket: WebSocket):
        await websocket.accept()
        self.active_connections[session_id] = websocket
    
    def disconnect(self, session_id: str):
        if session_id in self.active_connections:
            del self.active_connections[session_id]
    
    async def send_message(self, session_id: str, message: dict):
        if session_id in self.active_connections:
            await self.active_connections[session_id].send_json(message)
    
    async def broadcast(self, message: dict):
        for connection in self.active_connections.values():
            await connection.send_json(message)
