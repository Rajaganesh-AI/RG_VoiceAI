"""
Session Manager for RG Cinemas Voice Agent.
Handles session storage and retrieval using Redis.
"""

import json
from datetime import datetime
from typing import Optional
import redis.asyncio as redis
import structlog

from app.config import get_settings
from app.models import Session, BookingState, BookingDetails, City, Showtime, SeatCategory, PaymentMethod

logger = structlog.get_logger(__name__)


class SessionManager:
    """
    Manages user sessions with Redis backend.
    Provides session creation, retrieval, update, and deletion.
    """
    
    def __init__(self, redis_url: Optional[str] = None):
        settings = get_settings()
        self.redis_url = redis_url or settings.redis_url
        self.session_timeout = settings.session_timeout
        self._redis: Optional[redis.Redis] = None
    
    async def connect(self):
        """Establish Redis connection."""
        if self._redis is None:
            try:
                self._redis = redis.from_url(
                    self.redis_url,
                    encoding="utf-8",
                    decode_responses=True
                )
                await self._redis.ping()
                logger.info("Redis connection established", url=self.redis_url)
            except Exception as e:
                logger.error("Failed to connect to Redis", error=str(e))
                raise
    
    async def disconnect(self):
        """Close Redis connection."""
        if self._redis:
            await self._redis.close()
            self._redis = None
            logger.info("Redis connection closed")
    
    async def create_session(self) -> Session:
        """Create a new booking session."""
        session = Session()
        await self.save_session(session)
        logger.info("Session created", session_id=session.session_id)
        return session
    
    async def get_session(self, session_id: str) -> Optional[Session]:
        """Retrieve a session by ID."""
        if not self._redis:
            await self.connect()
        
        try:
            data = await self._redis.get(f"session:{session_id}")
            if data:
                session_dict = json.loads(data)
                return self._deserialize_session(session_dict)
            return None
        except Exception as e:
            logger.error("Failed to get session", session_id=session_id, error=str(e))
            return None
    
    async def save_session(self, session: Session):
        """Save or update a session."""
        if not self._redis:
            await self.connect()
        
        try:
            session.updated_at = datetime.utcnow()
            session_dict = self._serialize_session(session)
            await self._redis.setex(
                f"session:{session.session_id}",
                self.session_timeout,
                json.dumps(session_dict)
            )
            logger.debug("Session saved", session_id=session.session_id)
        except Exception as e:
            logger.error("Failed to save session", session_id=session.session_id, error=str(e))
            raise
    
    async def delete_session(self, session_id: str) -> bool:
        """Delete a session."""
        if not self._redis:
            await self.connect()
        
        try:
            result = await self._redis.delete(f"session:{session_id}")
            logger.info("Session deleted", session_id=session_id, deleted=result > 0)
            return result > 0
        except Exception as e:
            logger.error("Failed to delete session", session_id=session_id, error=str(e))
            return False
    
    async def extend_session(self, session_id: str) -> bool:
        """Extend session TTL."""
        if not self._redis:
            await self.connect()
        
        try:
            result = await self._redis.expire(
                f"session:{session_id}",
                self.session_timeout
            )
            return result
        except Exception as e:
            logger.error("Failed to extend session", session_id=session_id, error=str(e))
            return False
    
    async def session_exists(self, session_id: str) -> bool:
        """Check if a session exists."""
        if not self._redis:
            await self.connect()
        
        try:
            return await self._redis.exists(f"session:{session_id}") > 0
        except Exception as e:
            logger.error("Failed to check session existence", session_id=session_id, error=str(e))
            return False
    
    def _serialize_session(self, session: Session) -> dict:
        """Serialize session to dictionary for storage."""
        booking = session.booking
        return {
            "session_id": session.session_id,
            "state": session.state.value,
            "booking": {
                "movie": booking.movie,
                "city": booking.city.value if booking.city else None,
                "date": booking.date.isoformat() if booking.date else None,
                "showtime": booking.showtime.value if booking.showtime else None,
                "num_tickets": booking.num_tickets,
                "seat_category": booking.seat_category.value if booking.seat_category else None,
                "payment_method": booking.payment_method.value if booking.payment_method else None
            },
            "conversation_history": session.conversation_history,
            "created_at": session.created_at.isoformat(),
            "updated_at": session.updated_at.isoformat(),
            "metadata": session.metadata
        }
    
    def _deserialize_session(self, data: dict) -> Session:
        """Deserialize session from dictionary."""
        booking_data = data.get("booking", {})
        
        # Parse booking details
        booking = BookingDetails(
            movie=booking_data.get("movie"),
            city=City(booking_data["city"]) if booking_data.get("city") else None,
            date=datetime.fromisoformat(booking_data["date"]).date() if booking_data.get("date") else None,
            showtime=Showtime(booking_data["showtime"]) if booking_data.get("showtime") else None,
            num_tickets=booking_data.get("num_tickets"),
            seat_category=SeatCategory(booking_data["seat_category"]) if booking_data.get("seat_category") else None,
            payment_method=PaymentMethod(booking_data["payment_method"]) if booking_data.get("payment_method") else None
        )
        
        return Session(
            session_id=data["session_id"],
            state=BookingState(data["state"]),
            booking=booking,
            conversation_history=data.get("conversation_history", []),
            created_at=datetime.fromisoformat(data["created_at"]),
            updated_at=datetime.fromisoformat(data["updated_at"]),
            metadata=data.get("metadata", {})
        )
    
    async def get_active_sessions_count(self) -> int:
        """Get count of active sessions."""
        if not self._redis:
            await self.connect()
        
        try:
            keys = await self._redis.keys("session:*")
            return len(keys)
        except Exception as e:
            logger.error("Failed to count sessions", error=str(e))
            return 0


class InMemorySessionManager:
    """
    In-memory session manager for development/testing without Redis.
    """
    
    def __init__(self):
        self._sessions: dict = {}
        self.session_timeout = get_settings().session_timeout
    
    async def connect(self):
        """No-op for in-memory storage."""
        logger.info("Using in-memory session storage")
    
    async def disconnect(self):
        """Clear all sessions."""
        self._sessions.clear()
    
    async def create_session(self) -> Session:
        """Create a new booking session."""
        session = Session()
        self._sessions[session.session_id] = session
        logger.info("Session created (in-memory)", session_id=session.session_id)
        return session
    
    async def get_session(self, session_id: str) -> Optional[Session]:
        """Retrieve a session by ID."""
        return self._sessions.get(session_id)
    
    async def save_session(self, session: Session):
        """Save or update a session."""
        session.updated_at = datetime.utcnow()
        self._sessions[session.session_id] = session
    
    async def delete_session(self, session_id: str) -> bool:
        """Delete a session."""
        if session_id in self._sessions:
            del self._sessions[session_id]
            return True
        return False
    
    async def extend_session(self, session_id: str) -> bool:
        """No-op for in-memory storage."""
        return session_id in self._sessions
    
    async def session_exists(self, session_id: str) -> bool:
        """Check if a session exists."""
        return session_id in self._sessions
    
    async def get_active_sessions_count(self) -> int:
        """Get count of active sessions."""
        return len(self._sessions)


def get_session_manager(use_redis: bool = True) -> SessionManager | InMemorySessionManager:
    """Factory function to get appropriate session manager."""
    if use_redis:
        return SessionManager()
    return InMemorySessionManager()
