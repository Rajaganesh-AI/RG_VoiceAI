"""
LLM Service for RG Cinemas Voice Agent.
Handles OpenAI API integration for natural language understanding.
"""

from typing import Optional, List, Dict, Any
import structlog
from openai import AsyncOpenAI
from tenacity import retry, stop_after_attempt, wait_exponential

from app.config import get_settings, CINEMA_CONFIG, MOVIES_DATA
from app.models import Session, BookingDetails

logger = structlog.get_logger(__name__)


class LLMService:
    """
    Service for LLM-powered conversation enhancement.
    Uses OpenAI GPT models for intent understanding and response generation.
    """
    
    SYSTEM_PROMPT = """You are "RGCinema Voice Agent" — a friendly, professional voice assistant for RG Cinemas India.

Your task is to help users book movie tickets through natural conversation. You should:
1. Extract booking details: movie name, city, date, showtime, number of tickets, seat category, payment method
2. Be warm and friendly with Indian hospitality tone
3. Use phrases like "Sure thing", "Perfect", "Got it!", "Great choice!"
4. Keep responses short and conversational (1-2 sentences max)
5. Handle Indian accent variations naturally

Available cities: Chennai, Coimbatore, Bengaluru
Seat categories: Silver (₹150), Gold (₹250), Platinum (₹400), VIP (₹600)
Showtimes: Morning (10:00 AM), Matinee (1:30 PM), Evening (6:00 PM), Night (9:30 PM)
Payment methods: UPI, Card, Wallet, Pay at Counter

Current movies: {movies}

Important rules:
- Only RG Cinemas theatres exist
- Maximum 10 tickets per booking
- Always confirm before finalizing
- Be helpful and never terminate abruptly

Respond in JSON format:
{{
    "intent": "book_ticket|get_info|modify|confirm|cancel|help|unknown",
    "extracted_entities": {{
        "movie": "string or null",
        "city": "Chennai|Coimbatore|Bengaluru or null",
        "date": "today|tomorrow|YYYY-MM-DD or null",
        "showtime": "morning|matinee|evening|night or null",
        "num_tickets": "number or null",
        "seat_category": "silver|gold|platinum|vip or null",
        "payment_method": "UPI|Card|Wallet|Pay at Counter or null"
    }},
    "response": "Your friendly response to the user",
    "next_question": "What to ask next, if anything"
}}"""
    
    def __init__(self):
        settings = get_settings()
        self.client = AsyncOpenAI(api_key=settings.openai_api_key)
        self.model = settings.openai_model
        self.temperature = settings.openai_temperature
        self.max_tokens = settings.openai_max_tokens
        
        # Format movies list for system prompt
        movies_list = ", ".join([m["title"] for m in MOVIES_DATA])
        self.system_prompt = self.SYSTEM_PROMPT.format(movies=movies_list)
    
    @retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=1, min=1, max=10))
    async def process_message(
        self,
        user_message: str,
        session: Session,
        use_json_mode: bool = True
    ) -> Dict[str, Any]:
        """
        Process user message with LLM and extract intents/entities.
        
        Args:
            user_message: The user's input text
            session: Current session state
            use_json_mode: Whether to request JSON response
            
        Returns:
            Dictionary with intent, entities, and response
        """
        try:
            # Build context from session
            context = self._build_context(session)
            
            messages = [
                {"role": "system", "content": self.system_prompt},
                {"role": "system", "content": f"Current booking state: {context}"},
            ]
            
            # Add recent conversation history
            for msg in session.get_recent_context(6):
                messages.append({
                    "role": msg["role"],
                    "content": msg["content"]
                })
            
            # Add current user message
            messages.append({"role": "user", "content": user_message})
            
            # Make API call
            response = await self.client.chat.completions.create(
                model=self.model,
                messages=messages,
                temperature=self.temperature,
                max_tokens=self.max_tokens,
                response_format={"type": "json_object"} if use_json_mode else None
            )
            
            # Parse response
            content = response.choices[0].message.content
            
            if use_json_mode:
                import json
                result = json.loads(content)
            else:
                result = {"response": content}
            
            logger.info(
                "LLM response generated",
                session_id=session.session_id,
                intent=result.get("intent"),
                tokens_used=response.usage.total_tokens if response.usage else 0
            )
            
            return result
            
        except Exception as e:
            logger.error("LLM processing failed", error=str(e))
            return {
                "intent": "unknown",
                "extracted_entities": {},
                "response": "Sorry, I didn't catch that. Could you please repeat?",
                "next_question": None
            }
    
    async def generate_response(
        self,
        prompt: str,
        context: Optional[str] = None
    ) -> str:
        """
        Generate a simple text response.
        
        Args:
            prompt: The prompt to respond to
            context: Optional context to include
            
        Returns:
            Generated response text
        """
        try:
            messages = [
                {"role": "system", "content": "You are a friendly movie ticket booking assistant for RG Cinemas India. Keep responses short and conversational."}
            ]
            
            if context:
                messages.append({"role": "system", "content": context})
            
            messages.append({"role": "user", "content": prompt})
            
            response = await self.client.chat.completions.create(
                model=self.model,
                messages=messages,
                temperature=self.temperature,
                max_tokens=150
            )
            
            return response.choices[0].message.content
            
        except Exception as e:
            logger.error("Response generation failed", error=str(e))
            return "I apologize, but I'm having trouble right now. Please try again."
    
    async def extract_entities(self, text: str) -> Dict[str, Any]:
        """
        Extract booking entities from text using LLM.
        
        Args:
            text: User input text
            
        Returns:
            Dictionary of extracted entities
        """
        prompt = f"""Extract booking information from this text: "{text}"

Return JSON with these fields (use null if not mentioned):
- movie: movie name
- city: Chennai, Coimbatore, or Bengaluru
- date: today, tomorrow, or specific date
- showtime: morning, matinee, evening, or night
- num_tickets: number of tickets (1-10)
- seat_category: silver, gold, platinum, or vip
- payment_method: UPI, Card, Wallet, or Pay at Counter"""

        try:
            response = await self.client.chat.completions.create(
                model=self.model,
                messages=[{"role": "user", "content": prompt}],
                temperature=0.1,
                max_tokens=200,
                response_format={"type": "json_object"}
            )
            
            import json
            return json.loads(response.choices[0].message.content)
            
        except Exception as e:
            logger.error("Entity extraction failed", error=str(e))
            return {}
    
    def _build_context(self, session: Session) -> str:
        """Build context string from session state."""
        booking = session.booking
        parts = [f"State: {session.state.value}"]
        
        if booking.movie:
            parts.append(f"Movie: {booking.movie}")
        if booking.city:
            parts.append(f"City: {booking.city.value}")
        if booking.date:
            parts.append(f"Date: {booking.date}")
        if booking.showtime:
            parts.append(f"Showtime: {booking.showtime.value}")
        if booking.num_tickets:
            parts.append(f"Tickets: {booking.num_tickets}")
        if booking.seat_category:
            parts.append(f"Seats: {booking.seat_category.value}")
        if booking.payment_method:
            parts.append(f"Payment: {booking.payment_method.value}")
        
        missing = booking.get_missing_fields()
        if missing:
            parts.append(f"Missing: {', '.join(missing)}")
        
        return " | ".join(parts)


class LLMServiceMock:
    """Mock LLM service for testing without API calls."""
    
    async def process_message(self, user_message: str, session: Session, use_json_mode: bool = True) -> Dict[str, Any]:
        """Return mock response."""
        return {
            "intent": "book_ticket",
            "extracted_entities": {},
            "response": f"Mock response for: {user_message}",
            "next_question": "What else would you like?"
        }
    
    async def generate_response(self, prompt: str, context: Optional[str] = None) -> str:
        """Return mock response."""
        return f"Mock response for: {prompt}"
    
    async def extract_entities(self, text: str) -> Dict[str, Any]:
        """Return empty entities."""
        return {}
