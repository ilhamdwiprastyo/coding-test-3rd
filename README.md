# Fund Performance Analysis System

AI-powered fund performance analysis system with intelligent document processing and natural language Q&A.

## Tech Stack

### Backend
- **Framework**: FastAPI
- **AI**: Agno Framework + OpenAI GPT-5-mini
- **RAG**: LightRAG (graph-based RAG)
- **PDF Processing**: Docling
- **Database**: PostgreSQL
- **Authentication**: JWT
- **Rate Limiting**: slowapi

### Frontend
- **Framework**: Next.js 14 (App Router)
- **Language**: TypeScript
- **Styling**: Tailwind CSS
- **State Management**: Zustand + React Query
- **UI Components**: Lucide React

## Features

- 📄 **PDF Document Upload**: Automatic extraction of fund data from PDF reports
- 💬 **AI Chat Interface**: Natural language Q&A about fund performance
- 📊 **Fund Dashboard**: Comprehensive metrics (DPI, IRR, PIC)
- 📈 **Transaction History**: Capital calls, distributions, and adjustments
- 🔒 **Authentication**: Secure JWT-based authentication
- ⚡ **Rate Limiting**: API rate limiting for security

## Quick Start with Docker

### Prerequisites
- Docker & Docker Compose installed
- OpenAI API key

### 1. Clone Repository
```bash
git clone <repository-url>
cd "InterOpera Test"
```

### 2. Configure Environment
The `.env` file is already configured in `backend/.env` with your OpenAI API key.

### 3. Start Services
```bash
docker-compose up -d
```

This will start:
- **PostgreSQL** on port 5432
- **Backend API** on port 8000
- **Frontend** on port 3000

### 4. Access Application
- **Frontend**: http://localhost:3000
- **Backend API**: http://localhost:8000
- **API Docs**: http://localhost:8000/docs

### 5. Create Account
1. Go to http://localhost:3000
2. Click "Create Account"
3. Register with email, username, and password
4. Login and start using the application

## Usage

### Upload Documents
1. Navigate to "Upload" page
2. Drag & drop or select a PDF fund report
3. Wait for processing to complete
4. View extracted data in Fund Dashboard

### Chat with AI
1. Navigate to "Chat" page
2. Ask questions like:
   - "What is the current DPI?"
   - "Calculate the IRR for this fund"
   - "Show me all capital calls in 2024"
   - "What does Paid-In Capital mean?"

### View Fund Metrics
1. Navigate to "Funds" page
2. Click on a fund to view detailed metrics
3. See DPI, IRR, capital calls, and distributions

## Architecture

```
┌─────────────┐     ┌──────────────┐     ┌─────────────┐
│  Frontend   │────▶│   Backend    │────▶│ PostgreSQL  │
│  Next.js    │     │   FastAPI    │     │             │
└─────────────┘     └──────────────┘     └─────────────┘
                           │
                           ├──▶ Agno Agent (GPT-5-mini)
                           │    ├─ LightRAG Tool
                           │    ├─ Metrics Tool
                           │    └─ SQL Query Tool
                           │
                           └──▶ Docling (PDF Processing)
                                └─ Extract Tables & Text
```

## Development

### Backend Development
```bash
cd backend
pip install -r requirements.txt
uvicorn app.main:app --reload
```

### Frontend Development
```bash
cd frontend
npm install
npm run dev
```

### Database Migrations
```bash
cd backend
alembic revision --autogenerate -m "migration message"
alembic upgrade head
```

## API Endpoints

### Authentication
- `POST /api/auth/register` - Register new user
- `POST /api/auth/login` - Login
- `GET /api/auth/me` - Get current user

### Funds
- `GET /api/funds/` - List all funds
- `GET /api/funds/{id}` - Get fund details
- `GET /api/funds/{id}/metrics` - Get fund metrics
- `GET /api/funds/{id}/transactions` - Get transactions

### Documents
- `POST /api/documents/upload` - Upload PDF
- `GET /api/documents/` - List documents
- `GET /api/documents/{id}/status` - Get processing status

### Chat
- `POST /api/chat/query` - Send chat message
- `POST /api/chat/conversations` - Create conversation
- `GET /api/chat/conversations/{id}` - Get conversation history

## Environment Variables

### Backend (.env)
```env
DATABASE_URL=postgresql://user:password@localhost:5432/funddb
OPENAI_API_KEY=sk-proj-...
LIGHTRAG_WORKING_DIR=./rag_storage
LIGHTRAG_LLM_MODEL=gpt-5-mini
SECRET_KEY=your-secret-key-min-32-chars
ACCESS_TOKEN_EXPIRE_MINUTES=30
RATE_LIMIT_CHAT_PER_MINUTE=20
RATE_LIMIT_UPLOAD_PER_HOUR=10
```

### Frontend (.env)
```env
NEXT_PUBLIC_API_URL=http://localhost:8000
```

## Troubleshooting

### Backend won't start
- Check if PostgreSQL is running
- Verify `.env` file exists in backend/
- Check Docker logs: `docker logs fund-backend`

### Frontend won't start
- Check if backend is running
- Verify node_modules installed
- Check Docker logs: `docker logs fund-frontend`

### Database connection errors
- Ensure PostgreSQL container is healthy
- Verify DATABASE_URL is correct
- Check postgres logs: `docker logs fund-postgres`

## License

MIT
