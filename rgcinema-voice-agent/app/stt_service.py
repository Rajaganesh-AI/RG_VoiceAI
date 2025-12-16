"""
Speech-to-Text Service for RG Cinemas Voice Agent.
Handles audio transcription using OpenAI Whisper.
"""

import base64
import io
import tempfile
from typing import Optional
from abc import ABC, abstractmethod
import structlog
from openai import AsyncOpenAI

from app.config import get_settings

logger = structlog.get_logger(__name__)


class STTService(ABC):
    """Abstract base class for STT services."""
    
    @abstractmethod
    async def transcribe(self, audio_data: bytes, format: str = "wav") -> str:
        """Transcribe audio to text."""
        pass
    
    @abstractmethod
    async def transcribe_base64(self, audio_base64: str, format: str = "wav") -> str:
        """Transcribe base64-encoded audio to text."""
        pass


class OpenAISTTService(STTService):
    """OpenAI Whisper Speech-to-Text service."""
    
    def __init__(self):
        settings = get_settings()
        self.client = AsyncOpenAI(api_key=settings.openai_api_key)
        self.model = settings.openai_stt_model
    
    async def transcribe(self, audio_data: bytes, format: str = "wav") -> str:
        """
        Transcribe audio bytes to text using Whisper.
        
        Args:
            audio_data: Audio bytes
            format: Audio format (wav, mp3, webm, etc.)
            
        Returns:
            Transcribed text
        """
        try:
            # Create a temporary file for the audio
            with tempfile.NamedTemporaryFile(suffix=f".{format}", delete=False) as tmp_file:
                tmp_file.write(audio_data)
                tmp_file.flush()
                
                # Open and transcribe
                with open(tmp_file.name, "rb") as audio_file:
                    response = await self.client.audio.transcriptions.create(
                        model=self.model,
                        file=audio_file,
                        language="en",  # Can be changed for multi-language support
                        response_format="text"
                    )
            
            transcript = response.strip()
            logger.info(
                "STT transcription complete",
                audio_size=len(audio_data),
                transcript_length=len(transcript)
            )
            return transcript
            
        except Exception as e:
            logger.error("OpenAI STT failed", error=str(e))
            raise
    
    async def transcribe_base64(self, audio_base64: str, format: str = "wav") -> str:
        """
        Transcribe base64-encoded audio to text.
        
        Args:
            audio_base64: Base64-encoded audio string
            format: Audio format
            
        Returns:
            Transcribed text
        """
        audio_data = base64.b64decode(audio_base64)
        return await self.transcribe(audio_data, format)
    
    async def transcribe_streaming(self, audio_stream, format: str = "wav") -> str:
        """
        Transcribe streaming audio.
        Note: Whisper doesn't support true streaming, so we buffer and transcribe.
        
        Args:
            audio_stream: Async iterator of audio chunks
            format: Audio format
            
        Returns:
            Transcribed text
        """
        buffer = io.BytesIO()
        
        async for chunk in audio_stream:
            buffer.write(chunk)
        
        buffer.seek(0)
        return await self.transcribe(buffer.read(), format)


class MockSTTService(STTService):
    """Mock STT service for testing."""
    
    def __init__(self):
        self.mock_transcripts = [
            "I want to book tickets for Animal",
            "Chennai please",
            "Tomorrow evening",
            "Two tickets",
            "Platinum",
            "UPI",
            "Yes confirm"
        ]
        self._index = 0
    
    async def transcribe(self, audio_data: bytes, format: str = "wav") -> str:
        """Return mock transcript."""
        transcript = self.mock_transcripts[self._index % len(self.mock_transcripts)]
        self._index += 1
        return transcript
    
    async def transcribe_base64(self, audio_base64: str, format: str = "wav") -> str:
        """Return mock transcript."""
        return await self.transcribe(b"", format)


def get_stt_service(provider: Optional[str] = None) -> STTService:
    """
    Factory function to get appropriate STT service.
    
    Args:
        provider: STT provider name (openai, mock)
        
    Returns:
        STT service instance
    """
    settings = get_settings()
    provider = provider or settings.stt_provider
    
    if provider == "openai":
        return OpenAISTTService()
    elif provider == "mock":
        return MockSTTService()
    else:
        logger.warning(f"Unknown STT provider '{provider}', defaulting to OpenAI")
        return OpenAISTTService()
