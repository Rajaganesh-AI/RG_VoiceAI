"""
Text-to-Speech Service for RG Cinemas Voice Agent.
Supports OpenAI TTS and ElevenLabs.
"""

import base64
import io
from typing import Optional
from abc import ABC, abstractmethod
import structlog
from openai import AsyncOpenAI

from app.config import get_settings

logger = structlog.get_logger(__name__)


class TTSService(ABC):
    """Abstract base class for TTS services."""
    
    @abstractmethod
    async def synthesize(self, text: str) -> bytes:
        """Convert text to speech audio bytes."""
        pass
    
    @abstractmethod
    async def synthesize_base64(self, text: str) -> str:
        """Convert text to base64-encoded audio."""
        pass


class OpenAITTSService(TTSService):
    """OpenAI Text-to-Speech service."""
    
    def __init__(self):
        settings = get_settings()
        self.client = AsyncOpenAI(api_key=settings.openai_api_key)
        self.model = settings.openai_tts_model
        self.voice = settings.openai_tts_voice
    
    async def synthesize(self, text: str) -> bytes:
        """
        Convert text to speech using OpenAI TTS.
        
        Args:
            text: Text to synthesize
            
        Returns:
            Audio bytes in MP3 format
        """
        try:
            response = await self.client.audio.speech.create(
                model=self.model,
                voice=self.voice,
                input=text,
                response_format="mp3"
            )
            
            audio_bytes = response.content
            logger.info("TTS synthesis complete", text_length=len(text), audio_size=len(audio_bytes))
            return audio_bytes
            
        except Exception as e:
            logger.error("OpenAI TTS failed", error=str(e))
            raise
    
    async def synthesize_base64(self, text: str) -> str:
        """
        Convert text to base64-encoded audio.
        
        Args:
            text: Text to synthesize
            
        Returns:
            Base64-encoded audio string
        """
        audio_bytes = await self.synthesize(text)
        return base64.b64encode(audio_bytes).decode('utf-8')
    
    async def synthesize_streaming(self, text: str):
        """
        Stream audio synthesis for real-time playback.
        
        Args:
            text: Text to synthesize
            
        Yields:
            Audio chunks
        """
        try:
            async with self.client.audio.speech.with_streaming_response.create(
                model=self.model,
                voice=self.voice,
                input=text,
                response_format="mp3"
            ) as response:
                async for chunk in response.iter_bytes(chunk_size=4096):
                    yield chunk
                    
        except Exception as e:
            logger.error("Streaming TTS failed", error=str(e))
            raise


class ElevenLabsTTSService(TTSService):
    """ElevenLabs Text-to-Speech service."""
    
    def __init__(self):
        settings = get_settings()
        self.api_key = settings.elevenlabs_api_key
        self.voice_id = settings.elevenlabs_voice_id
        self.api_url = "https://api.elevenlabs.io/v1"
    
    async def synthesize(self, text: str) -> bytes:
        """
        Convert text to speech using ElevenLabs.
        
        Args:
            text: Text to synthesize
            
        Returns:
            Audio bytes in MP3 format
        """
        import httpx
        
        try:
            async with httpx.AsyncClient() as client:
                response = await client.post(
                    f"{self.api_url}/text-to-speech/{self.voice_id}",
                    headers={
                        "Accept": "audio/mpeg",
                        "Content-Type": "application/json",
                        "xi-api-key": self.api_key
                    },
                    json={
                        "text": text,
                        "model_id": "eleven_monolingual_v1",
                        "voice_settings": {
                            "stability": 0.5,
                            "similarity_boost": 0.75
                        }
                    },
                    timeout=30.0
                )
                response.raise_for_status()
                
                audio_bytes = response.content
                logger.info("ElevenLabs TTS complete", text_length=len(text), audio_size=len(audio_bytes))
                return audio_bytes
                
        except Exception as e:
            logger.error("ElevenLabs TTS failed", error=str(e))
            raise
    
    async def synthesize_base64(self, text: str) -> str:
        """
        Convert text to base64-encoded audio.
        
        Args:
            text: Text to synthesize
            
        Returns:
            Base64-encoded audio string
        """
        audio_bytes = await self.synthesize(text)
        return base64.b64encode(audio_bytes).decode('utf-8')


class MockTTSService(TTSService):
    """Mock TTS service for testing."""
    
    async def synthesize(self, text: str) -> bytes:
        """Return empty audio bytes."""
        return b""
    
    async def synthesize_base64(self, text: str) -> str:
        """Return empty base64 string."""
        return ""


def get_tts_service(provider: Optional[str] = None) -> TTSService:
    """
    Factory function to get appropriate TTS service.
    
    Args:
        provider: TTS provider name (openai, elevenlabs, mock)
        
    Returns:
        TTS service instance
    """
    settings = get_settings()
    provider = provider or settings.tts_provider
    
    if provider == "openai":
        return OpenAITTSService()
    elif provider == "elevenlabs":
        return ElevenLabsTTSService()
    elif provider == "mock":
        return MockTTSService()
    else:
        logger.warning(f"Unknown TTS provider '{provider}', defaulting to OpenAI")
        return OpenAITTSService()
