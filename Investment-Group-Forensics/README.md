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

## Current Development Status

The backend modules have been implemented and integrated with a FastAPI application. The analysis API has been successfully tested, returning HTTP 200 OK.

Frontend development, further integration, and additional testing are planned.

## Hackathon Project

Developed as part of Inner Circle Hack '26.