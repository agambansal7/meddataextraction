# MedDataExtraction

**Clinical Research Data Extraction Platform** - Extract data from EMR systems for retrospective studies, registries, and clinical trials with AI-powered accuracy.

## Features

- **FHIR Integration** - Connect to Epic and other FHIR-enabled EMR systems
- **AI-Powered Extraction** - Claude-based NLP for extracting data from clinical notes
- **Variable Management** - Define custom variables with validation rules
- **Review Interface** - Human-in-the-loop verification for accuracy
- **Export Options** - Export to REDCap, Excel, or CSV
- **On-Premise Deployment** - Data stays within your institution

## Architecture

```
┌─────────────────────────────────────────────────────────────┐
│                     Institution Network                      │
│                                                             │
│  ┌─────────────┐     ┌─────────────┐     ┌──────────────┐  │
│  │  Frontend   │────▶│   Backend   │────▶│  PostgreSQL  │  │
│  │  (React)    │     │  (FastAPI)  │     │   Database   │  │
│  └─────────────┘     └──────┬──────┘     └──────────────┘  │
│                             │                               │
│         ┌───────────────────┼───────────────────┐          │
│         ▼                   ▼                   ▼          │
│  ┌─────────────┐     ┌─────────────┐     ┌──────────────┐  │
│  │  Epic FHIR  │     │  Claude API │     │    REDCap    │  │
│  │   Server    │     │ (Anthropic) │     │   Export     │  │
│  └─────────────┘     └─────────────┘     └──────────────┘  │
└─────────────────────────────────────────────────────────────┘
```

## Quick Start

### Prerequisites

- Docker and Docker Compose
- Anthropic API key (for Claude)
- Epic App Orchard account (for FHIR integration)

### Setup

1. Clone the repository:
```bash
git clone https://github.com/agambansal7/meddataextraction.git
cd meddataextraction
```

2. Create environment file:
```bash
cp .env.example .env
# Edit .env with your API keys
```

3. Start with Docker:
```bash
docker-compose up -d
```

4. Access the application:
- Frontend: http://localhost:3000
- Backend API: http://localhost:8000
- API Docs: http://localhost:8000/docs

### Development Setup

**Backend:**
```bash
cd backend
python -m venv venv
source venv/bin/activate  # or `venv\Scripts\activate` on Windows
pip install -r requirements.txt
uvicorn app.main:app --reload
```

**Frontend:**
```bash
cd frontend
npm install
npm run dev
```

## Usage

### 1. Create a Study

Define your research study with:
- Study name and description
- Disease area
- Protocol/IRB numbers

### 2. Define Variables

Create variables to extract:
- Variable name and type (text, number, date, boolean, categorical)
- Description and extraction hints
- Validation rules (min/max values, allowed values)
- REDCap field mapping

### 3. Import Patients

Options:
- **FHIR Import** - Connect to Epic sandbox or production FHIR server
- **Manual Entry** - Add patients with MRN or study IDs
- **Document Upload** - Upload PDFs or clinical notes directly

### 4. Run Extraction

The AI extraction engine:
1. Reads clinical documents
2. De-identifies PHI before sending to Claude API
3. Extracts structured data for each variable
4. Validates against rules
5. Flags low-confidence extractions for review

### 5. Review & Export

- Review flagged extractions
- Correct values with audit trail
- Export to Excel, CSV, or REDCap

## API Reference

### Authentication
```bash
# Login
POST /api/auth/login
Content-Type: application/x-www-form-urlencoded
username=email&password=password

# Response
{
  "access_token": "...",
  "token_type": "bearer"
}
```

### Studies
```bash
# Create study
POST /api/studies
{
  "name": "My Study",
  "disease_area": "Cardiology",
  "study_type": "retrospective"
}

# Add variable
POST /api/studies/{study_id}/variables
{
  "name": "ejection_fraction",
  "variable_type": "number",
  "min_value": 5,
  "max_value": 90,
  "unit": "%"
}
```

### Extraction
```bash
# Start extraction
POST /api/extractions/start
{
  "patient_ids": ["uuid1", "uuid2"]
}

# Get results
GET /api/extractions/{extraction_id}
```

## Configuration

### Environment Variables

| Variable | Description | Default |
|----------|-------------|---------|
| `DATABASE_URL` | PostgreSQL connection string | `postgresql://...` |
| `ANTHROPIC_API_KEY` | Claude API key | Required |
| `SECRET_KEY` | JWT signing key | Change in production |
| `EPIC_FHIR_BASE_URL` | Epic FHIR server URL | Sandbox URL |
| `EPIC_CLIENT_ID` | Epic App Orchard client ID | Optional |
| `EXTRACTION_CONFIDENCE_THRESHOLD` | Min confidence for auto-approval | `0.85` |

### Epic FHIR Setup

1. Register at [Epic App Orchard](https://fhir.epic.com/)
2. Create a new app (Backend Services type)
3. Generate RSA key pair
4. Configure in `.env`:
```
EPIC_CLIENT_ID=your-client-id
EPIC_PRIVATE_KEY_PATH=./keys/epic_private_key.pem
```

## Security & Compliance

### PHI Handling

- **De-identification**: PHI is stripped before sending to Claude API
- **On-premise deployment**: All data stays within your institution
- **Audit logging**: All access and changes are logged
- **Role-based access**: Researcher, Reviewer, Admin roles

### Future Compliance

- SOC 2 Type II (planned)
- HIPAA BAA available
- 21 CFR Part 11 compliance (for FDA submissions)

## Contributing

1. Fork the repository
2. Create a feature branch
3. Make your changes
4. Submit a pull request

## License

MIT License - See [LICENSE](LICENSE) for details.

## Support

- GitHub Issues: https://github.com/agambansal7/meddataextraction/issues
- Email: support@meddataextraction.com
