#!/bin/bash
# RG Cinemas Voice Agent - Start Script

set -e

# Colors
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m'

echo -e "${GREEN}🎬 Starting RG Cinemas Voice Agent${NC}"

# Check if virtual environment exists
if [ ! -d "venv" ]; then
    echo -e "${YELLOW}Virtual environment not found. Running setup...${NC}"
    ./scripts/setup.sh
fi

# Activate virtual environment
source venv/bin/activate

# Check for .env file
if [ ! -f ".env" ]; then
    echo -e "${YELLOW}No .env file found. Creating from template...${NC}"
    cp .env.example .env
    echo -e "${YELLOW}Please edit .env with your API keys and restart${NC}"
    exit 1
fi

# Export environment variables
export $(grep -v '^#' .env | xargs)

# Check if Redis is available (optional)
if command -v redis-cli &> /dev/null && redis-cli ping &> /dev/null; then
    echo -e "${GREEN}✓ Redis is running${NC}"
else
    echo -e "${YELLOW}⚠ Redis not available, using in-memory storage${NC}"
fi

# Start the application
echo -e "${GREEN}Starting server on http://localhost:8000${NC}"
echo -e "${GREEN}API Docs: http://localhost:8000/docs${NC}"
echo -e "${GREEN}Demo: http://localhost:8000/demo${NC}"
echo ""

# Run uvicorn
if [ "$1" == "--prod" ]; then
    echo -e "${GREEN}Running in production mode${NC}"
    uvicorn app.main:app --host 0.0.0.0 --port 8000 --workers 4
else
    echo -e "${GREEN}Running in development mode (with reload)${NC}"
    uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
fi
