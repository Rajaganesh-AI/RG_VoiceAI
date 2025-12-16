#!/bin/bash
# RG Cinemas Voice Agent - Setup Script
# Run this script to set up your development environment

set -e

echo "🎬 RG Cinemas Voice Agent - Setup Script"
echo "========================================="

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m' # No Color

# Check Python version
echo -e "\n${YELLOW}Checking Python version...${NC}"
if command -v python3.11 &> /dev/null; then
    PYTHON_CMD=python3.11
elif command -v python3 &> /dev/null; then
    PYTHON_CMD=python3
    PYTHON_VERSION=$(python3 --version | cut -d' ' -f2 | cut -d'.' -f1,2)
    if [[ "$PYTHON_VERSION" < "3.11" ]]; then
        echo -e "${RED}Python 3.11+ is required. Current version: $PYTHON_VERSION${NC}"
        exit 1
    fi
else
    echo -e "${RED}Python 3 is not installed. Please install Python 3.11+${NC}"
    exit 1
fi
echo -e "${GREEN}✓ Using $($PYTHON_CMD --version)${NC}"

# Create virtual environment
echo -e "\n${YELLOW}Creating virtual environment...${NC}"
if [ ! -d "venv" ]; then
    $PYTHON_CMD -m venv venv
    echo -e "${GREEN}✓ Virtual environment created${NC}"
else
    echo -e "${GREEN}✓ Virtual environment already exists${NC}"
fi

# Activate virtual environment
echo -e "\n${YELLOW}Activating virtual environment...${NC}"
source venv/bin/activate
echo -e "${GREEN}✓ Virtual environment activated${NC}"

# Upgrade pip
echo -e "\n${YELLOW}Upgrading pip...${NC}"
pip install --upgrade pip
echo -e "${GREEN}✓ pip upgraded${NC}"

# Install dependencies
echo -e "\n${YELLOW}Installing dependencies...${NC}"
pip install -r requirements.txt
echo -e "${GREEN}✓ Dependencies installed${NC}"

# Install dev dependencies
echo -e "\n${YELLOW}Installing development dependencies...${NC}"
pip install -e ".[dev]" 2>/dev/null || pip install pytest pytest-asyncio pytest-cov black isort flake8 mypy
echo -e "${GREEN}✓ Development dependencies installed${NC}"

# Create .env file if it doesn't exist
echo -e "\n${YELLOW}Setting up environment variables...${NC}"
if [ ! -f ".env" ]; then
    cp .env.example .env
    echo -e "${GREEN}✓ Created .env file from template${NC}"
    echo -e "${YELLOW}⚠ Please edit .env and add your API keys${NC}"
else
    echo -e "${GREEN}✓ .env file already exists${NC}"
fi

# Check if Redis is available
echo -e "\n${YELLOW}Checking Redis availability...${NC}"
if command -v redis-cli &> /dev/null; then
    if redis-cli ping &> /dev/null; then
        echo -e "${GREEN}✓ Redis is running${NC}"
    else
        echo -e "${YELLOW}⚠ Redis is installed but not running${NC}"
        echo "  Start Redis with: redis-server"
    fi
else
    echo -e "${YELLOW}⚠ Redis is not installed${NC}"
    echo "  Install Redis or use Docker: docker run -d -p 6379:6379 redis:alpine"
    echo "  The app will fall back to in-memory storage without Redis"
fi

# Run initial tests
echo -e "\n${YELLOW}Running initial tests...${NC}"
pytest tests/ -v --tb=short 2>/dev/null || echo -e "${YELLOW}⚠ Some tests may require API keys${NC}"

# Print success message
echo -e "\n${GREEN}=========================================${NC}"
echo -e "${GREEN}✓ Setup complete!${NC}"
echo -e "${GREEN}=========================================${NC}"
echo ""
echo "Next steps:"
echo "1. Edit .env file with your API keys:"
echo "   - OPENAI_API_KEY (required)"
echo "   - LIVEKIT_API_KEY (optional, for voice)"
echo "   - ELEVENLABS_API_KEY (optional, for TTS)"
echo ""
echo "2. Start the development server:"
echo "   ${GREEN}uvicorn app.main:app --reload${NC}"
echo ""
echo "3. Open the demo page:"
echo "   ${GREEN}http://localhost:8000/demo${NC}"
echo ""
echo "4. View API documentation:"
echo "   ${GREEN}http://localhost:8000/docs${NC}"
echo ""
echo "Happy coding! 🎬"
