"""
Utility functions for RG Cinemas Voice Agent.
"""

import re
import uuid
from datetime import datetime, date, timedelta
from typing import Optional, List, Dict, Any
import structlog

logger = structlog.get_logger(__name__)


def generate_booking_id() -> str:
    """Generate unique booking ID."""
    return f"RGC{uuid.uuid4().hex[:8].upper()}"


def generate_session_id() -> str:
    """Generate unique session ID."""
    return str(uuid.uuid4())


def format_currency(amount: float, currency: str = "INR") -> str:
    """Format amount as Indian currency."""
    if currency == "INR":
        return f"\u20B9{amount:,.0f}"
    return f"{amount:,.2f}"


def format_date_indian(d: date) -> str:
    """Format date in Indian style (DD Month YYYY)."""
    return d.strftime("%d %B %Y")


def format_datetime_indian(dt: datetime) -> str:
    """Format datetime in Indian style."""
    return dt.strftime("%d %B %Y, %I:%M %p")


def parse_indian_date(text: str) -> Optional[date]:
    """
    Parse date from Indian format text.
    Supports: today, tomorrow, day after tomorrow, weekdays, dates.
    """
    text = text.lower().strip()
    today = date.today()
    
    # Relative dates
    if "today" in text:
        return today
    if "tomorrow" in text:
        return today + timedelta(days=1)
    if "day after" in text:
        return today + timedelta(days=2)
    
    # Weekdays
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
    
    # Date patterns
    patterns = [
        (r'(\d{1,2})[/-](\d{1,2})[/-](\d{2,4})', '%d-%m-%Y'),
        (r'(\d{1,2})\s+(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)\w*', None),
    ]
    
    months = {
        'jan': 1, 'feb': 2, 'mar': 3, 'apr': 4, 'may': 5, 'jun': 6,
        'jul': 7, 'aug': 8, 'sep': 9, 'oct': 10, 'nov': 11, 'dec': 12
    }
    
    for pattern, fmt in patterns:
        match = re.search(pattern, text)
        if match:
            try:
                if fmt:
                    groups = match.groups()
                    date_str = '-'.join(groups)
                    return datetime.strptime(date_str, fmt).date()
                else:
                    day = int(match.group(1))
                    month = months.get(match.group(2)[:3].lower())
                    if month:
                        year = today.year
                        if month < today.month or (month == today.month and day < today.day):
                            year += 1
                        return date(year, month, day)
            except ValueError:
                pass
    
    return None


def normalize_text(text: str) -> str:
    """Normalize text for comparison."""
    # Convert to lowercase
    text = text.lower()
    # Remove extra whitespace
    text = ' '.join(text.split())
    # Remove punctuation except hyphens
    text = re.sub(r'[^\w\s-]', '', text)
    return text


def extract_numbers(text: str) -> List[int]:
    """Extract all numbers from text."""
    # Number words to digits
    word_to_num = {
        'one': 1, 'two': 2, 'three': 3, 'four': 4, 'five': 5,
        'six': 6, 'seven': 7, 'eight': 8, 'nine': 9, 'ten': 10,
        'a': 1, 'an': 1, 'couple': 2, 'pair': 2, 'few': 3
    }
    
    numbers = []
    
    # Extract digit numbers
    numbers.extend([int(n) for n in re.findall(r'\d+', text)])
    
    # Extract word numbers
    text_lower = text.lower()
    for word, num in word_to_num.items():
        if re.search(rf'\b{word}\b', text_lower):
            numbers.append(num)
    
    return numbers


def validate_phone_indian(phone: str) -> bool:
    """Validate Indian phone number."""
    # Remove spaces and dashes
    phone = re.sub(r'[\s-]', '', phone)
    # Check pattern
    pattern = r'^(\+91|91|0)?[6-9]\d{9}$'
    return bool(re.match(pattern, phone))


def validate_email(email: str) -> bool:
    """Validate email address."""
    pattern = r'^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$'
    return bool(re.match(pattern, email))


def truncate_text(text: str, max_length: int = 100, suffix: str = "...") -> str:
    """Truncate text to max length."""
    if len(text) <= max_length:
        return text
    return text[:max_length - len(suffix)] + suffix


def clean_ssml(text: str) -> str:
    """Remove SSML tags from text."""
    return re.sub(r'<[^>]+>', '', text)


def add_ssml_breaks(text: str) -> str:
    """Add SSML breaks for natural speech."""
    # Add pause after sentences
    text = re.sub(r'([.!?])\s+', r'\1 <break time="300ms"/> ', text)
    # Add pause after commas
    text = re.sub(r',\s+', ', <break time="150ms"/> ', text)
    return f'<speak>{text}</speak>'


def calculate_response_time(start: datetime) -> float:
    """Calculate response time in seconds."""
    return (datetime.utcnow() - start).total_seconds()


def mask_sensitive_data(data: str, mask_char: str = "*") -> str:
    """Mask sensitive data like phone numbers and emails."""
    # Mask phone numbers
    data = re.sub(r'(\d{3})\d{4}(\d{3})', rf'\1{mask_char * 4}\2', data)
    # Mask email
    data = re.sub(r'([a-zA-Z0-9._%+-]+)@', lambda m: m.group(1)[:2] + mask_char * 3 + '@', data)
    return data


class Timer:
    """Context manager for timing operations."""
    
    def __init__(self, name: str = "operation"):
        self.name = name
        self.start = None
        self.end = None
    
    def __enter__(self):
        self.start = datetime.utcnow()
        return self
    
    def __exit__(self, *args):
        self.end = datetime.utcnow()
        duration = (self.end - self.start).total_seconds()
        logger.debug(f"{self.name} completed", duration_seconds=duration)
    
    @property
    def duration(self) -> float:
        if self.start and self.end:
            return (self.end - self.start).total_seconds()
        return 0.0


def retry_with_backoff(max_retries: int = 3, base_delay: float = 1.0):
    """Decorator for retry with exponential backoff."""
    import functools
    import asyncio
    import random
    
    def decorator(func):
        @functools.wraps(func)
        async def wrapper(*args, **kwargs):
            last_exception = None
            for attempt in range(max_retries):
                try:
                    return await func(*args, **kwargs)
                except Exception as e:
                    last_exception = e
                    if attempt < max_retries - 1:
                        delay = base_delay * (2 ** attempt) + random.uniform(0, 1)
                        logger.warning(
                            f"Retry {attempt + 1}/{max_retries}",
                            function=func.__name__,
                            delay=delay
                        )
                        await asyncio.sleep(delay)
            raise last_exception
        return wrapper
    return decorator
