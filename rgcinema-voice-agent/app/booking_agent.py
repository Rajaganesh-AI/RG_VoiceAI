"""
Core Booking Agent for RG Cinemas Voice Agent.
Handles conversation flow, intent extraction, and booking logic.
"""

import re
from datetime import datetime, date, timedelta
from typing import Optional, Tuple, Dict, Any
import structlog

from app.models import (
    Session, BookingState, BookingDetails,
    City, Showtime, SeatCategory, PaymentMethod
)
from app.config import CINEMA_CONFIG, MOVIES_DATA

logger = structlog.get_logger(__name__)


class BookingAgent:
    """
    Conversational booking agent that manages the ticket booking flow.
    Handles intent recognition, slot filling, and response generation.
    """
    
    def __init__(self):
        self.movies = {m["title"].lower(): m for m in MOVIES_DATA}
        self.city_aliases = {
            "chennai": City.CHENNAI,
            "madras": City.CHENNAI,
            "coimbatore": City.COIMBATORE,
            "kovai": City.COIMBATORE,
            "bengaluru": City.BENGALURU,
            "bangalore": City.BENGALURU,
            "blr": City.BENGALURU,
        }
        self.showtime_aliases = {
            "morning": Showtime.MORNING,
            "am": Showtime.MORNING,
            "matinee": Showtime.MATINEE,
            "afternoon": Showtime.MATINEE,
            "evening": Showtime.EVENING,
            "pm": Showtime.EVENING,
            "night": Showtime.NIGHT,
            "late": Showtime.NIGHT,
            "9": Showtime.NIGHT,
            "10": Showtime.MORNING,
        }
        self.seat_aliases = {
            "silver": SeatCategory.SILVER,
            "standard": SeatCategory.SILVER,
            "regular": SeatCategory.SILVER,
            "gold": SeatCategory.GOLD,
            "premium": SeatCategory.GOLD,
            "platinum": SeatCategory.PLATINUM,
            "plat": SeatCategory.PLATINUM,
            "recliner": SeatCategory.PLATINUM,
            "vip": SeatCategory.VIP,
            "luxury": SeatCategory.VIP,
        }
        self.payment_aliases = {
            "upi": PaymentMethod.UPI,
            "gpay": PaymentMethod.UPI,
            "google pay": PaymentMethod.UPI,
            "phonepe": PaymentMethod.UPI,
            "paytm": PaymentMethod.WALLET,
            "card": PaymentMethod.CARD,
            "credit": PaymentMethod.CARD,
            "debit": PaymentMethod.CARD,
            "wallet": PaymentMethod.WALLET,
            "counter": PaymentMethod.PAY_AT_COUNTER,
            "cash": PaymentMethod.PAY_AT_COUNTER,
            "pay at counter": PaymentMethod.PAY_AT_COUNTER,
        }
    
    def get_welcome_message(self) -> str:
        """Generate welcome message."""
        return (
            "Hi there! Welcome to RG Cinemas — I'm your virtual assistant. "
            "I can help you book tickets for your favorite movies. "
            "Which movie would you like to watch today?"
        )
    
    def process_message(self, session: Session, user_input: str) -> str:
        """
        Process user input and return agent response.
        Main entry point for conversation handling.
        """
        user_input = user_input.strip()
        
        # Log interaction
        logger.info(
            "Processing message",
            session_id=session.session_id,
            state=session.state.value,
            input_length=len(user_input)
        )
        
        # Check for cancellation intent
        if self._check_cancellation(user_input):
            session.state = BookingState.CANCELLED
            session.reset_booking()
            return "Alright, I've cancelled this booking. You can start over anytime. Thank you for choosing RG Cinemas!"
        
        # Check for help intent
        if self._check_help(user_input):
            return self._get_help_message(session)
        
        # Try to extract multiple entities from the input
        extracted = self._extract_entities(user_input)
        
        # Update booking with extracted entities
        self._update_booking(session, extracted)
        
        # Determine next state and generate response
        response = self._generate_response(session, user_input, extracted)
        
        return response
    
    def _check_cancellation(self, text: str) -> bool:
        """Check if user wants to cancel."""
        cancel_phrases = [
            "cancel", "stop", "quit", "exit", "nevermind", 
            "never mind", "forget it", "start over"
        ]
        text_lower = text.lower()
        return any(phrase in text_lower for phrase in cancel_phrases)
    
    def _check_help(self, text: str) -> bool:
        """Check if user needs help."""
        help_phrases = ["help", "what can you do", "options", "how does this work"]
        text_lower = text.lower()
        return any(phrase in text_lower for phrase in help_phrases)
    
    def _get_help_message(self, session: Session) -> str:
        """Generate context-aware help message."""
        base_help = (
            "I can help you book movie tickets at RG Cinemas. "
            "Just tell me the movie you want to watch, and I'll guide you through "
            "selecting the city, date, showtime, seats, and payment method. "
        )
        
        if session.state == BookingState.WELCOME:
            return base_help + "Let's start — which movie would you like to see?"
        elif session.state == BookingState.COLLECTING_CITY:
            return "We have theatres in Chennai, Coimbatore, and Bengaluru. Which city?"
        elif session.state == BookingState.COLLECTING_DATE:
            return "You can say 'today', 'tomorrow', or mention a specific date."
        elif session.state == BookingState.COLLECTING_SHOWTIME:
            return "Shows are available in morning, matinee, evening, and night slots."
        elif session.state == BookingState.COLLECTING_TICKETS:
            return "How many tickets do you need? You can book up to 10 at a time."
        elif session.state == BookingState.COLLECTING_SEATS:
            return "We have Silver, Gold, Platinum, and VIP categories. Which would you prefer?"
        elif session.state == BookingState.COLLECTING_PAYMENT:
            return "You can pay via UPI, Card, Wallet, or at the counter."
        
        return base_help
    
    def _extract_entities(self, text: str) -> Dict[str, Any]:
        """Extract booking entities from user input."""
        text_lower = text.lower()
        extracted = {}
        
        # Extract movie
        movie = self._extract_movie(text_lower)
        if movie:
            extracted["movie"] = movie
        
        # Extract city
        city = self._extract_city(text_lower)
        if city:
            extracted["city"] = city
        
        # Extract date
        booking_date = self._extract_date(text_lower)
        if booking_date:
            extracted["date"] = booking_date
        
        # Extract showtime
        showtime = self._extract_showtime(text_lower)
        if showtime:
            extracted["showtime"] = showtime
        
        # Extract number of tickets
        num_tickets = self._extract_tickets(text_lower)
        if num_tickets:
            extracted["num_tickets"] = num_tickets
        
        # Extract seat category
        seat = self._extract_seat(text_lower)
        if seat:
            extracted["seat_category"] = seat
        
        # Extract payment method
        payment = self._extract_payment(text_lower)
        if payment:
            extracted["payment_method"] = payment
        
        return extracted
    
    def _extract_movie(self, text: str) -> Optional[str]:
        """Extract movie name from text."""
        for movie_title in self.movies:
            if movie_title in text:
                return self.movies[movie_title]["title"]
        
        # Fuzzy matching for common variations
        for movie_title, movie_data in self.movies.items():
            words = movie_title.split()
            if any(word in text for word in words if len(word) > 3):
                return movie_data["title"]
        
        return None
    
    def _extract_city(self, text: str) -> Optional[City]:
        """Extract city from text."""
        for alias, city in self.city_aliases.items():
            if alias in text:
                return city
        return None
    
    def _extract_date(self, text: str) -> Optional[date]:
        """Extract date from text."""
        today = date.today()
        
        if "today" in text:
            return today
        elif "tomorrow" in text:
            return today + timedelta(days=1)
        elif "day after" in text:
            return today + timedelta(days=2)
        
        # Try to extract specific date patterns
        date_patterns = [
            r'(\d{1,2})[/-](\d{1,2})',  # DD/MM or DD-MM
            r'(\d{1,2})(?:st|nd|rd|th)?(?:\s+(?:of\s+)?)?(\w+)',  # 25th December
        ]
        
        months = {
            'january': 1, 'jan': 1, 'february': 2, 'feb': 2,
            'march': 3, 'mar': 3, 'april': 4, 'apr': 4,
            'may': 5, 'june': 6, 'jun': 6, 'july': 7, 'jul': 7,
            'august': 8, 'aug': 8, 'september': 9, 'sep': 9,
            'october': 10, 'oct': 10, 'november': 11, 'nov': 11,
            'december': 12, 'dec': 12
        }
        
        for pattern in date_patterns:
            match = re.search(pattern, text)
            if match:
                try:
                    groups = match.groups()
                    if len(groups) == 2:
                        day = int(groups[0])
                        if groups[1].isdigit():
                            month = int(groups[1])
                        else:
                            month = months.get(groups[1].lower(), today.month)
                        year = today.year
                        if month < today.month or (month == today.month and day < today.day):
                            year += 1
                        return date(year, month, day)
                except (ValueError, KeyError):
                    pass
        
        # Check for weekdays
        weekdays = {
            'monday': 0, 'tuesday': 1, 'wednesday': 2, 'thursday': 3,
            'friday': 4, 'saturday': 5, 'sunday': 6,
            'mon': 0, 'tue': 1, 'wed': 2, 'thu': 3, 'fri': 4, 'sat': 5, 'sun': 6
        }
        
        for day_name, day_num in weekdays.items():
            if day_name in text:
                days_ahead = day_num - today.weekday()
                if days_ahead <= 0:
                    days_ahead += 7
                return today + timedelta(days=days_ahead)
        
        return None
    
    def _extract_showtime(self, text: str) -> Optional[Showtime]:
        """Extract showtime from text."""
        for alias, showtime in self.showtime_aliases.items():
            if alias in text:
                return showtime
        return None
    
    def _extract_tickets(self, text: str) -> Optional[int]:
        """Extract number of tickets from text."""
        # Number words
        number_words = {
            'one': 1, 'two': 2, 'three': 3, 'four': 4, 'five': 5,
            'six': 6, 'seven': 7, 'eight': 8, 'nine': 9, 'ten': 10,
            'a': 1, 'an': 1, 'single': 1, 'couple': 2, 'pair': 2
        }
        
        # Check for number words
        for word, num in number_words.items():
            pattern = rf'\b{word}\b'
            if re.search(pattern, text):
                return num
        
        # Check for digits
        match = re.search(r'\b(\d{1,2})\b', text)
        if match:
            num = int(match.group(1))
            if 1 <= num <= 10:
                return num
        
        return None
    
    def _extract_seat(self, text: str) -> Optional[SeatCategory]:
        """Extract seat category from text."""
        for alias, seat in self.seat_aliases.items():
            if alias in text:
                return seat
        return None
    
    def _extract_payment(self, text: str) -> Optional[PaymentMethod]:
        """Extract payment method from text."""
        for alias, payment in self.payment_aliases.items():
            if alias in text:
                return payment
        return None
    
    def _update_booking(self, session: Session, extracted: Dict[str, Any]):
        """Update session booking with extracted entities."""
        booking = session.booking
        
        if "movie" in extracted and not booking.movie:
            booking.movie = extracted["movie"]
        
        if "city" in extracted and not booking.city:
            booking.city = extracted["city"]
        
        if "date" in extracted and not booking.date:
            booking.date = extracted["date"]
        
        if "showtime" in extracted and not booking.showtime:
            booking.showtime = extracted["showtime"]
        
        if "num_tickets" in extracted and not booking.num_tickets:
            booking.num_tickets = extracted["num_tickets"]
        
        if "seat_category" in extracted and not booking.seat_category:
            booking.seat_category = extracted["seat_category"]
        
        if "payment_method" in extracted and not booking.payment_method:
            booking.payment_method = extracted["payment_method"]
    
    def _generate_response(self, session: Session, user_input: str, extracted: Dict[str, Any]) -> str:
        """Generate appropriate response based on current state."""
        booking = session.booking
        
        # Check if in confirmation state
        if session.state == BookingState.CONFIRMING:
            return self._handle_confirmation(session, user_input)
        
        # Determine what's missing and update state
        missing = booking.get_missing_fields()
        
        if not missing:
            # All details collected, ask for confirmation
            session.state = BookingState.CONFIRMING
            return (
                f"Perfect! Let me confirm your booking: {booking.get_summary()}. "
                "Shall I confirm this booking?"
            )
        
        # Generate response for the next missing field
        next_field = missing[0]
        
        # Build contextual acknowledgment
        ack = self._build_acknowledgment(extracted)
        
        # Generate prompt for next field
        prompt = self._get_field_prompt(next_field, booking)
        
        # Update state
        session.state = self._get_state_for_field(next_field)
        
        if ack:
            return f"{ack} {prompt}"
        return prompt
    
    def _handle_confirmation(self, session: Session, user_input: str) -> str:
        """Handle booking confirmation."""
        text_lower = user_input.lower()
        
        positive_words = ["yes", "yeah", "yep", "sure", "confirm", "okay", "ok", "go ahead", "proceed", "book"]
        negative_words = ["no", "nope", "change", "modify", "edit", "wait"]
        
        if any(word in text_lower for word in positive_words):
            session.state = BookingState.COMPLETED
            booking_id = f"RGC{session.session_id[:8].upper()}"
            return (
                f"Done! Your tickets are confirmed at RG Cinemas. "
                f"Booking ID: {booking_id}. "
                "A copy of your booking details has been sent to your registered contact. "
                "Enjoy your movie! Thank you for choosing RG Cinemas!"
            )
        elif any(word in text_lower for word in negative_words):
            # Check what they want to change
            extracted = self._extract_entities(text_lower)
            if extracted:
                # They specified what to change
                return self._handle_modification(session, extracted, text_lower)
            else:
                return (
                    "No problem! What would you like to change — "
                    "movie, city, date, showtime, tickets, seats, or payment method?"
                )
        else:
            return "Sorry, I didn't catch that. Would you like me to confirm this booking? Just say yes or no."
    
    def _handle_modification(self, session: Session, extracted: Dict[str, Any], text: str) -> str:
        """Handle booking modifications."""
        booking = session.booking
        modified = []
        
        # Check for specific field mentions
        if "movie" in text and "movie" in extracted:
            booking.movie = extracted["movie"]
            modified.append("movie")
        
        if "city" in text and "city" in extracted:
            booking.city = extracted["city"]
            modified.append("city")
        
        if "ticket" in text and "num_tickets" in extracted:
            booking.num_tickets = extracted["num_tickets"]
            modified.append("tickets")
        
        if "seat" in text and "seat_category" in extracted:
            booking.seat_category = extracted["seat_category"]
            modified.append("seat category")
        
        if "payment" in text and "payment_method" in extracted:
            booking.payment_method = extracted["payment_method"]
            modified.append("payment method")
        
        # If direct modification detected
        if "num_tickets" in extracted and not modified:
            booking.num_tickets = extracted["num_tickets"]
            modified.append("tickets")
        
        if "seat_category" in extracted and not modified:
            booking.seat_category = extracted["seat_category"]
            modified.append("seat category")
        
        if modified:
            return (
                f"Got it! I've updated the {', '.join(modified)}. "
                f"Here's the updated booking: {booking.get_summary()}. "
                "Shall I confirm this?"
            )
        
        return (
            "I couldn't understand what you'd like to change. "
            "Please specify — movie, city, date, showtime, tickets, seats, or payment?"
        )
    
    def _build_acknowledgment(self, extracted: Dict[str, Any]) -> str:
        """Build acknowledgment for extracted entities."""
        parts = []
        
        if "movie" in extracted:
            parts.append(f"'{extracted['movie']}'")
        
        if "city" in extracted:
            parts.append(f"RG Cinemas {extracted['city'].value}")
        
        if "date" in extracted:
            if extracted["date"] == date.today():
                parts.append("today")
            elif extracted["date"] == date.today() + timedelta(days=1):
                parts.append("tomorrow")
            else:
                parts.append(extracted["date"].strftime("%A, %d %B"))
        
        if "showtime" in extracted:
            parts.append(f"{extracted['showtime'].value} show")
        
        if "num_tickets" in extracted:
            tickets = extracted["num_tickets"]
            parts.append(f"{tickets} ticket{'s' if tickets > 1 else ''}")
        
        if "seat_category" in extracted:
            parts.append(f"{extracted['seat_category'].value.capitalize()} class")
        
        if "payment_method" in extracted:
            parts.append(f"payment via {extracted['payment_method'].value}")
        
        if parts:
            return f"Great! {', '.join(parts)}."
        return ""
    
    def _get_field_prompt(self, field: str, booking: BookingDetails) -> str:
        """Get prompt for a specific field."""
        prompts = {
            "movie": "Which movie would you like to watch?",
            "city": "Which city or RG Cinemas branch would you prefer — Chennai, Coimbatore, or Bengaluru?",
            "date": "When would you like to go — today, tomorrow, or another date?",
            "showtime": "Would you like a morning, matinee, evening, or night show?",
            "num_tickets": "How many tickets should I book?",
            "seat_category": "Which seat category would you like — Silver, Gold, Platinum, or VIP?",
            "payment_method": "How would you like to pay — UPI, card, wallet, or pay at the counter?"
        }
        return prompts.get(field, "What else do you need?")
    
    def _get_state_for_field(self, field: str) -> BookingState:
        """Get booking state for a field."""
        state_map = {
            "movie": BookingState.COLLECTING_MOVIE,
            "city": BookingState.COLLECTING_CITY,
            "date": BookingState.COLLECTING_DATE,
            "showtime": BookingState.COLLECTING_SHOWTIME,
            "num_tickets": BookingState.COLLECTING_TICKETS,
            "seat_category": BookingState.COLLECTING_SEATS,
            "payment_method": BookingState.COLLECTING_PAYMENT
        }
        return state_map.get(field, BookingState.WELCOME)
    
    def get_available_movies(self, city: Optional[str] = None) -> list:
        """Get list of available movies, optionally filtered by city."""
        if city:
            return [m for m in MOVIES_DATA if city in m["cities"]]
        return MOVIES_DATA
    
    def validate_movie_in_city(self, movie: str, city: City) -> bool:
        """Check if a movie is available in a specific city."""
        movie_data = self.movies.get(movie.lower())
        if movie_data:
            return city.value in movie_data["cities"]
        return False
