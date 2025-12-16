"""
Pydantic models for RG Cinemas Voice Agent.
Defines data structures for booking, sessions, and API responses.
"""

from datetime import datetime, date
from enum import Enum
from typing import Optional, List, Dict, Any
from pydantic import BaseModel, Field, field_validator
import uuid


class City(str, Enum):
    """Available cities for RG Cinemas."""
    CHENNAI = "Chennai"
    COIMBATORE = "Coimbatore"
    BENGALURU = "Bengaluru"


class Showtime(str, Enum):
    """Available showtimes."""
    MORNING = "morning"
    MATINEE = "matinee"
    EVENING = "evening"
    NIGHT = "night"


class SeatCategory(str, Enum):
    """Seat categories with pricing tiers."""
    SILVER = "silver"
    GOLD = "gold"
    PLATINUM = "platinum"
    VIP = "vip"


class PaymentMethod(str, Enum):
    """Available payment methods."""
    UPI = "UPI"
    CARD = "Card"
    WALLET = "Wallet"
    PAY_AT_COUNTER = "Pay at Counter"


class BookingState(str, Enum):
    """States in the booking flow."""
    WELCOME = "welcome"
    COLLECTING_MOVIE = "collecting_movie"
    COLLECTING_CITY = "collecting_city"
    COLLECTING_DATE = "collecting_date"
    COLLECTING_SHOWTIME = "collecting_showtime"
    COLLECTING_TICKETS = "collecting_tickets"
    COLLECTING_SEATS = "collecting_seats"
    COLLECTING_PAYMENT = "collecting_payment"
    CONFIRMING = "confirming"
    COMPLETED = "completed"
    CANCELLED = "cancelled"


class Movie(BaseModel):
    """Movie information model."""
    id: str
    title: str
    language: str
    genre: str
    duration: str
    rating: str
    cities: List[str]


class BookingDetails(BaseModel):
    """Complete booking details model."""
    movie: Optional[str] = None
    city: Optional[City] = None
    date: Optional[date] = None
    showtime: Optional[Showtime] = None
    num_tickets: Optional[int] = Field(None, ge=1, le=10)
    seat_category: Optional[SeatCategory] = None
    payment_method: Optional[PaymentMethod] = None
    
    @field_validator('num_tickets')
    @classmethod
    def validate_tickets(cls, v):
        if v is not None and (v < 1 or v > 10):
            raise ValueError('Number of tickets must be between 1 and 10')
        return v
    
    def is_complete(self) -> bool:
        """Check if all booking details are collected."""
        return all([
            self.movie,
            self.city,
            self.date,
            self.showtime,
            self.num_tickets,
            self.seat_category,
            self.payment_method
        ])
    
    def get_missing_fields(self) -> List[str]:
        """Get list of missing fields."""
        missing = []
        if not self.movie:
            missing.append("movie")
        if not self.city:
            missing.append("city")
        if not self.date:
            missing.append("date")
        if not self.showtime:
            missing.append("showtime")
        if not self.num_tickets:
            missing.append("num_tickets")
        if not self.seat_category:
            missing.append("seat_category")
        if not self.payment_method:
            missing.append("payment_method")
        return missing
    
    def calculate_total(self) -> float:
        """Calculate total booking amount."""
        from app.config import CINEMA_CONFIG
        
        if not self.seat_category or not self.num_tickets:
            return 0.0
        
        price_per_ticket = CINEMA_CONFIG["seat_categories"][self.seat_category.value]["price"]
        return price_per_ticket * self.num_tickets
    
    def get_summary(self) -> str:
        """Get booking summary for confirmation."""
        from app.config import CINEMA_CONFIG
        
        showtime_display = CINEMA_CONFIG["showtimes"].get(
            self.showtime.value, self.showtime.value
        ) if self.showtime else "N/A"
        
        date_display = self.date.strftime("%A, %d %B %Y") if self.date else "N/A"
        
        return (
            f"{self.num_tickets} {self.seat_category.value.capitalize()} ticket(s) for "
            f"'{self.movie}' at RG Cinemas {self.city.value if self.city else 'N/A'}, "
            f"{date_display} {showtime_display} show, "
            f"payment via {self.payment_method.value if self.payment_method else 'N/A'}. "
            f"Total: ₹{self.calculate_total():.0f}"
        )


class Session(BaseModel):
    """User session model."""
    session_id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    state: BookingState = BookingState.WELCOME
    booking: BookingDetails = Field(default_factory=BookingDetails)
    conversation_history: List[Dict[str, str]] = Field(default_factory=list)
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)
    metadata: Dict[str, Any] = Field(default_factory=dict)
    
    def add_message(self, role: str, content: str):
        """Add a message to conversation history."""
        self.conversation_history.append({
            "role": role,
            "content": content,
            "timestamp": datetime.utcnow().isoformat()
        })
        self.updated_at = datetime.utcnow()
    
    def get_recent_context(self, num_messages: int = 10) -> List[Dict[str, str]]:
        """Get recent conversation context for LLM."""
        return self.conversation_history[-num_messages:]
    
    def reset_booking(self):
        """Reset booking details for a new booking."""
        self.booking = BookingDetails()
        self.state = BookingState.WELCOME
        self.updated_at = datetime.utcnow()


# API Request/Response Models

class StartSessionResponse(BaseModel):
    """Response for starting a new session."""
    session_id: str
    message: str
    state: BookingState


class MessageRequest(BaseModel):
    """Request for sending a text message."""
    text: str = Field(..., min_length=1, max_length=1000)


class MessageResponse(BaseModel):
    """Response from the voice agent."""
    session_id: str
    response: str
    state: BookingState
    booking: Optional[BookingDetails] = None
    is_complete: bool = False


class VoiceRequest(BaseModel):
    """Request containing voice audio data."""
    audio: str  # Base64 encoded audio
    format: str = "wav"  # Audio format
    sample_rate: int = 16000


class VoiceResponse(BaseModel):
    """Response containing voice audio data."""
    session_id: str
    text: str
    audio: Optional[str] = None  # Base64 encoded audio
    state: BookingState
    is_complete: bool = False


class MovieListResponse(BaseModel):
    """Response for movie listing."""
    movies: List[Movie]
    count: int


class CityListResponse(BaseModel):
    """Response for city listing."""
    cities: List[str]


class BookingConfirmation(BaseModel):
    """Confirmed booking details."""
    booking_id: str = Field(default_factory=lambda: f"RGC{uuid.uuid4().hex[:8].upper()}")
    session_id: str
    booking: BookingDetails
    total_amount: float
    confirmed_at: datetime = Field(default_factory=datetime.utcnow)
    status: str = "confirmed"


class HealthResponse(BaseModel):
    """Health check response."""
    status: str
    version: str
    timestamp: datetime
    services: Dict[str, str]


class ErrorResponse(BaseModel):
    """Error response model."""
    error: str
    detail: Optional[str] = None
    code: Optional[str] = None
