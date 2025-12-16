"""
API Integration Tests for RG Cinemas Voice Agent.
"""

import pytest
from fastapi.testclient import TestClient


@pytest.fixture
def client():
    """Create test client."""
    from app.main import app
    return TestClient(app)


class TestHealthEndpoints:
    """Test health check endpoints."""
    
    def test_health_check(self, client):
        """Test health endpoint."""
        response = client.get("/health")
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "healthy"
        assert "version" in data
    
    def test_root_endpoint(self, client):
        """Test root endpoint."""
        response = client.get("/")
        assert response.status_code == 200
        data = response.json()
        assert "demo" in data
        assert "docs" in data


class TestSessionEndpoints:
    """Test session management endpoints."""
    
    def test_start_session(self, client):
        """Test session creation."""
        response = client.post("/api/v1/session/start")
        assert response.status_code == 200
        data = response.json()
        assert "session_id" in data
        assert "message" in data
        assert "RG Cinemas" in data["message"]
    
    def test_send_message(self, client):
        """Test message sending."""
        # Start session
        start_response = client.post("/api/v1/session/start")
        session_id = start_response.json()["session_id"]
        
        # Send message
        response = client.post(
            f"/api/v1/session/{session_id}/message",
            json={"text": "I want to book Animal in Chennai"}
        )
        assert response.status_code == 200
        data = response.json()
        assert data["session_id"] == session_id
        assert "response" in data
    
    def test_get_session_status(self, client):
        """Test session status retrieval."""
        # Start session
        start_response = client.post("/api/v1/session/start")
        session_id = start_response.json()["session_id"]
        
        # Get status
        response = client.get(f"/api/v1/session/{session_id}")
        assert response.status_code == 200
        data = response.json()
        assert data["session_id"] == session_id
        assert "state" in data
    
    def test_end_session(self, client):
        """Test session deletion."""
        # Start session
        start_response = client.post("/api/v1/session/start")
        session_id = start_response.json()["session_id"]
        
        # End session
        response = client.delete(f"/api/v1/session/{session_id}")
        assert response.status_code == 200
        
        # Verify session is gone
        response = client.get(f"/api/v1/session/{session_id}")
        assert response.status_code == 404
    
    def test_invalid_session(self, client):
        """Test invalid session handling."""
        response = client.post(
            "/api/v1/session/invalid-session-id/message",
            json={"text": "Hello"}
        )
        assert response.status_code == 404


class TestMovieEndpoints:
    """Test movie-related endpoints."""
    
    def test_list_movies(self, client):
        """Test movie listing."""
        response = client.get("/api/v1/movies")
        assert response.status_code == 200
        data = response.json()
        assert "movies" in data
        assert "count" in data
        assert data["count"] > 0
    
    def test_list_movies_by_city(self, client):
        """Test movie filtering by city."""
        response = client.get("/api/v1/movies?city=Chennai")
        assert response.status_code == 200
        data = response.json()
        assert "movies" in data
    
    def test_list_cities(self, client):
        """Test city listing."""
        response = client.get("/api/v1/cities")
        assert response.status_code == 200
        data = response.json()
        assert "cities" in data
        assert "Chennai" in data["cities"]
        assert "Coimbatore" in data["cities"]
        assert "Bengaluru" in data["cities"]
    
    def test_list_showtimes(self, client):
        """Test showtime listing."""
        response = client.get("/api/v1/showtimes")
        assert response.status_code == 200
        data = response.json()
        assert "showtimes" in data
    
    def test_list_seat_categories(self, client):
        """Test seat category listing."""
        response = client.get("/api/v1/seat-categories")
        assert response.status_code == 200
        data = response.json()
        assert "categories" in data
        assert "silver" in data["categories"]
        assert "vip" in data["categories"]
    
    def test_list_payment_methods(self, client):
        """Test payment method listing."""
        response = client.get("/api/v1/payment-methods")
        assert response.status_code == 200
        data = response.json()
        assert "methods" in data


class TestBookingFlow:
    """Test complete booking flow."""
    
    def test_complete_booking_flow(self, client):
        """Test end-to-end booking."""
        # Start session
        response = client.post("/api/v1/session/start")
        session_id = response.json()["session_id"]
        
        # Book movie
        messages = [
            "Book Animal in Chennai",
            "Tomorrow evening",
            "2 tickets",
            "Platinum",
            "UPI",
            "Yes confirm"
        ]
        
        for msg in messages:
            response = client.post(
                f"/api/v1/session/{session_id}/message",
                json={"text": msg}
            )
            assert response.status_code == 200
        
        # Check final state
        data = response.json()
        # The booking should either be complete or in confirming state
        assert data["state"] in ["completed", "confirming"]


class TestDemoPage:
    """Test demo page."""
    
    def test_demo_page(self, client):
        """Test demo page loads."""
        response = client.get("/demo")
        assert response.status_code == 200
        assert "RG Cinemas" in response.text
        assert "Voice Booking Assistant" in response.text


# Run tests
if __name__ == "__main__":
    pytest.main([__file__, "-v"])
