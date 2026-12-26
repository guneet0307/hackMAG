# Investment Group Forensics

### Detecting suspicious investment promotion and coordinated activity in online investment groups.

## Overview

Investment Group Forensics is a backend-based forensic analysis tool designed to examine WhatsApp investment group conversations and identify potentially suspicious patterns, misleading investment claims, and coordinated promotional activity.

The project aims to help users understand how artificial credibility and manufactured social proof may be created in investment communities.

## Implemented Features

- **WhatsApp Chat Parser:** Parses exported WhatsApp conversations into structured message records.
- **Suspicious Claim Detection:** Identifies potentially misleading investment claims, including guaranteed returns, risk-free promises, unrealistic profits, and urgency tactics.
- **Link Checker:** Analyses links shared in conversations for potentially suspicious characteristics.
- **Similarity Detection:** Identifies repeated and similar promotional messages.
- **Burst Detection:** Detects unusual patterns of concentrated messaging activity.
- **Risk Scoring:** Combines analytical signals to assess suspicious activity.
- **FastAPI Backend:** Integrates the analysis modules through an API.
- **Pasted Text Analysis:** Analyzes copied WhatsApp, Telegram, SMS, or promotion text through `POST /analyze-text`.

## Technology Stack

- Python
- FastAPI
- Uvicorn
- Regular Expressions
- Data Analysis and Pattern Detection

## Project Structure

```text
Investment-Group-Forensics/
│
├── backend/
│   ├── main.py
│   ├── chat_parser.py
│   ├── claim_checker.py
│   ├── link_checker.py
│   ├── similarity.py
│   ├── burst_detection.py
│   ├── risk_scoring.py
│   └── requirements.txt
│
└── README.md
```

## Running the Backend

1. Navigate to the backend directory:

```bash
cd backend
```

2. Install dependencies:

```bash
pip install -r requirements.txt
```

3. Start the FastAPI server:

```bash
python -m uvicorn main:app --reload
```

4. Open the API documentation:

```text
http://127.0.0.1:8000/docs
```

### Analyze a public webpage URL

Send JSON to `POST /analyze-url`:

```json
{"url": "https://example.com"}
```

The endpoint validates HTTP(S) URLs, blocks private/internal destinations and
unsafe redirects, and extracts bounded HTML evidence. Results are indicators
for review, not proof of fraud.

### Analyze pasted text

Send JSON without uploading a chat file:

```json
POST /analyze-text
{
  "text": "Guaranteed 30% weekly returns. Limited slots; invest immediately."
}
```

The response includes the core `/analyze` risk fields, extracted URLs, UPI IDs,
amounts and percentages, flagged messages, and detection reasons. Sender and
timestamp fields are optional; unavailable burst/similarity evidence is marked
in `missing_categories` rather than inferred.

## Current Development Status

The backend modules have been implemented and integrated with a FastAPI application. The analysis API has been successfully tested, returning HTTP 200 OK.

Frontend development, further integration, and additional testing are planned.

## Hackathon Project

Developed as part of Inner Circle Hack '26.