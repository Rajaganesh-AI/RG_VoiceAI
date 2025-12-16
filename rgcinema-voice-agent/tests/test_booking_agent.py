"""
Tests for RG Cinemas Voice Agent.
"""

import pytest
from datetime import date, timedelta

# Test configuration
pytest_plugins = ['pytest_asyncio']


@pytest.fixture
def booking_agent():
    """Create booking agent instance."""
    from app.booking_agent import BookingAgent
    return BookingAgent()


@pytest.fixture
def sample_session():
    """Create sample session."""
    from app.models import Session
    return Session()


class TestBookingAgent:
    """Tests for BookingAgent class."""
    
    def test_welcome_message(self, booking_agent):
        """Test welcome message generation."""
        message = booking_agent.get_welcome_message()
        assert "RG Cinemas" in message
        assert "movie" in message.lower()
    
    def test_extract_movie(self, booking_agent):
        """Test movie extraction."""
        result = booking_agent._extract_movie("i want to watch animal")
        assert result == "Animal"
        
        result = booking_agent._extract_movie("book salaar tickets")
        assert result == "Salaar"
    
    def test_extract_city(self, booking_agent):
        """Test city extraction."""
        result = booking_agent._extract_city("in chennai please")
        assert result.value == "Chennai"
        
        result = booking_agent._extract_city("bangalore show")
        assert result.value == "Bengaluru"
        
        result = booking_agent._extract_city("kovai theatre")
        assert result.value == "Coimbatore"
    
    def test_extract_date(self, booking_agent):
        """Test date extraction."""
        today = date.today()
        
        result = booking_agent._extract_date("today")
        assert result == today
        
        result = booking_agent._extract_date("tomorrow")
        assert result == today + timedelta(days=1)
    
    def test_extract_showtime(self, booking_agent):
        """Test showtime extraction."""
        result = booking_agent._extract_showtime("evening show")
        assert result.value == "evening"
        
        result = booking_agent._extract_showtime("night")
        assert result.value == "night"
    
    def test_extract_tickets(self, booking_agent):
        """Test ticket number extraction."""
        result = booking_agent._extract_tickets("two tickets")
        assert result == 2
        
        result = booking_agent._extract_tickets("5 tickets please")
        assert result == 5
    
    def test_extract_seat(self, booking_agent):
        """Test seat category extraction."""
        result = booking_agent._extract_seat("platinum seats")
        assert result.value == "platinum"
        
        result = booking_agent._extract_seat("vip class")
        assert result.value == "vip"
    
    def test_extract_payment(self, booking_agent):
        """Test payment method extraction."""
        result = booking_agent._extract_payment("pay by upi")
        assert result.value == "UPI"
        
        result = booking_agent._extract_payment("credit card")
        assert result.value == "Card"
    
    def test_process_full_booking(self, booking_agent, sample_session):
        """Test complete booking flow."""
        # Step 1: Movie
        response = booking_agent.process_message(sample_session, "Book Animal in Chennai")
        assert "Animal" in response or "Chennai" in response
        
        # Step 2: Date
        response = booking_agent.process_message(sample_session, "Tomorrow evening")
        assert sample_session.booking.date is not None
        
        # Step 3: Tickets
        response = booking_agent.process_message(sample_session, "2 tickets")
        assert sample_session.booking.num_tickets == 2
        
        # Step 4: Seats
        response = booking_agent.process_message(sample_session, "Platinum")
        assert sample_session.booking.seat_category.value == "platinum"
        
        # Step 5: Payment
        response = booking_agent.process_message(sample_session, "UPI")
        assert "confirm" in response.lower()
    
    def test_cancellation(self, booking_agent, sample_session):
        """Test booking cancellation."""
        booking_agent.process_message(sample_session, "Book Animal")
        response = booking_agent.process_message(sample_session, "cancel")
        
        assert "cancel" in response.lower()
        assert sample_session.booking.movie is None


class TestModels:
    """Tests for Pydantic models."""
    
    def test_booking_details_complete(self):
        """Test booking completion check."""
        from app.models import BookingDetails, City, Showtime, SeatCategory, PaymentMethod
        
        booking = BookingDetails(
            movie="Animal",
            city=City.CHENNAI,
            date=date.today(),
            showtime=Showtime.EVENING,
            num_tickets=2,
            seat_category=SeatCategory.PLATINUM,
            payment_method=PaymentMethod.UPI
        )
        
        assert booking.is_complete()
        assert len(booking.get_missing_fields()) == 0
    
    def test_booking_details_incomplete(self):
        """Test incomplete booking detection."""
        from app.models import BookingDetails
        
        booking = BookingDetails(movie="Animal")
        
        assert not booking.is_complete()
        missing = booking.get_missing_fields()
        assert "city" in missing
        assert "date" in missing
    
    def test_booking_total_calculation(self):
        """Test price calculation."""
        from app.models import BookingDetails, SeatCategory
        
        booking = BookingDetails(
            num_tickets=2,
            seat_category=SeatCategory.PLATINUM
        )
        
        total = booking.calculate_total()
        assert total == 800  # 2 * 400
    
    def test_session_creation(self):
        """Test session model."""
        from app.models import Session, BookingState
        
        session = Session()
        
        assert session.session_id is not None
        assert session.state == BookingState.WELCOME
        assert len(session.conversation_history) == 0
    
    def test_session_message_history(self):
        """Test conversation history."""
        from app.models import Session
        
        session = Session()
        session.add_message("user", "Hello")
        session.add_message("assistant", "Hi there!")
        
        assert len(session.conversation_history) == 2
        assert session.conversation_history[0]["role"] == "user"


class TestUtils:
    """Tests for utility functions."""
    
    def test_generate_booking_id(self):
        """Test booking ID generation."""
        from app.utils import generate_booking_id
        
        booking_id = generate_booking_id()
        assert booking_id.startswith("RGC")
        assert len(booking_id) == 11
    
    def test_format_currency(self):
        """Test currency formatting."""
        from app.utils import format_currency
        
        result = format_currency(1500)
        assert "1,500" in result
    
    def test_parse_indian_date(self):
        """Test date parsing."""
        from app.utils import parse_indian_date
        
        today = date.today()
        
        assert parse_indian_date("today") == today
        assert parse_indian_date("tomorrow") == today + timedelta(days=1)
    
    def test_validate_phone(self):
        """Test phone validation."""
        from app.utils import validate_phone_indian
        
        assert validate_phone_indian("9876543210")
        assert validate_phone_indian("+919876543210")
        assert not validate_phone_indian("12345")
    
    def test_extract_numbers(self):
        """Test number extraction."""
        from app.utils import extract_numbers
        
        numbers = extract_numbers("I want two tickets for 3 people")
        assert 2 in numbers
        assert 3 in numbers


# Run tests
if __name__ == "__main__":
    pytest.main([__file__, "-v"])
