"""
Configuration management for RG Cinemas Voice Agent.
Uses pydantic-settings for environment variable validation.
"""

from functools import lru_cache
from typing import List, Optional
from pydantic_settings import BaseSettings, SettingsConfigDict
from pydantic import Field, field_validator
import json


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""
    
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore"
    )
    
    # Application Settings
    debug: bool = False
    app_name: str = "RGCinema Voice Agent"
    app_version: str = "1.0.0"
    environment: str = "development"
    
    # Server Configuration
    host: str = "0.0.0.0"
    port: int = 8000
    workers: int = 4
    
    # Redis Configuration
    redis_url: str = "redis://localhost:6379/0"
    redis_password: Optional[str] = None
    session_timeout: int = 300  # 5 minutes
    
    # OpenAI Configuration
    openai_api_key: str = Field(..., description="OpenAI API Key")
    openai_model: str = "gpt-4o"
    openai_temperature: float = 0.7
    openai_max_tokens: int = 500
    
    # LiveKit Configuration
    livekit_url: Optional[str] = None
    livekit_api_key: Optional[str] = None
    livekit_api_secret: Optional[str] = None
    
    # TTS Configuration
    tts_provider: str = "openai"  # openai or elevenlabs
    elevenlabs_api_key: Optional[str] = None
    elevenlabs_voice_id: str = "21m00Tcm4TlvDq8ikWAM"
    openai_tts_model: str = "tts-1"
    openai_tts_voice: str = "nova"
    
    # STT Configuration
    stt_provider: str = "openai"
    openai_stt_model: str = "whisper-1"
    
    # Logging
    log_level: str = "INFO"
    log_format: str = "json"
    
    # Security
    secret_key: str = "change-me-in-production"
    api_key_header: str = "X-API-Key"
    cors_origins: List[str] = ["http://localhost:3000", "http://localhost:8000"]
    
    # Rate Limiting
    rate_limit_per_minute: int = 60
    
    # Metrics
    enable_metrics: bool = True
    metrics_port: int = 9090
    
    @field_validator("cors_origins", mode="before")
    @classmethod
    def parse_cors_origins(cls, v):
        if isinstance(v, str):
            try:
                return json.loads(v)
            except json.JSONDecodeError:
                return [origin.strip() for origin in v.split(",")]
        return v
    
    @property
    def is_production(self) -> bool:
        return self.environment == "production"
    
    @property
    def is_development(self) -> bool:
        return self.environment == "development"


@lru_cache()
def get_settings() -> Settings:
    """Get cached settings instance."""
    return Settings()


# Cinema-specific configuration
CINEMA_CONFIG = {
    "name": "RG Cinemas",
    "cities": ["Chennai", "Coimbatore", "Bengaluru"],
    "showtimes": {
        "morning": "10:00 AM",
        "matinee": "01:30 PM", 
        "evening": "06:00 PM",
        "night": "09:30 PM"
    },
    "seat_categories": {
        "silver": {"price": 150, "description": "Standard seating"},
        "gold": {"price": 250, "description": "Premium comfort"},
        "platinum": {"price": 400, "description": "Luxury recliner"},
        "vip": {"price": 600, "description": "Ultimate experience with lounge access"}
    },
    "payment_methods": ["UPI", "Card", "Wallet", "Pay at Counter"],
    "max_tickets_per_booking": 10
}

# Sample movie data (in production, this would come from a database)
MOVIES_DATA = [
    {
        "id": "1",
        "title": "Animal",
        "language": "Hindi",
        "genre": "Action/Drama",
        "duration": "201 min",
        "rating": "A",
        "cities": ["Chennai", "Coimbatore", "Bengaluru"]
    },
    {
        "id": "2", 
        "title": "Salaar",
        "language": "Telugu/Hindi",
        "genre": "Action",
        "duration": "175 min",
        "rating": "UA",
        "cities": ["Chennai", "Coimbatore", "Bengaluru"]
    },
    {
        "id": "3",
        "title": "Dunki",
        "language": "Hindi",
        "genre": "Comedy/Drama",
        "duration": "161 min",
        "rating": "UA",
        "cities": ["Chennai", "Coimbatore", "Bengaluru"]
    },
    {
        "id": "4",
        "title": "Sam Bahadur",
        "language": "Hindi",
        "genre": "Biography/War",
        "duration": "155 min",
        "rating": "UA",
        "cities": ["Chennai", "Bengaluru"]
    },
    {
        "id": "5",
        "title": "Leo",
        "language": "Tamil",
        "genre": "Action/Thriller",
        "duration": "164 min",
        "rating": "UA",
        "cities": ["Chennai", "Coimbatore"]
    },
    {
        "id": "6",
        "title": "Captain Miller",
        "language": "Tamil",
        "genre": "Action/Period",
        "duration": "158 min",
        "rating": "UA",
        "cities": ["Chennai", "Coimbatore", "Bengaluru"]
    }
]
