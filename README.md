# Blueprint Safety Compliance Demo

AI-powered fire safety advisory tool for single-floor building blueprints.

## What It Does

1. Upload a PDF blueprint
2. GPT-4o vision extracts the floor plan structure (rooms, doors, dimensions)
3. Compliance engine checks against NFPA 10 rules
4. Recommendation agent outputs violations + extinguisher placement advice
5. Results displayed on an annotated floor plan

## Architecture

```
PDF Upload
    ↓
pymupdf → high-res image
    ↓
GPT-4o Vision → structured JSON (rooms, doors, exits, scale)
    ↓
Shapely geometry engine → travel distances, coverage checks
    ↓
NFPA 10 rule evaluator → violations list
    ↓
GPT-4o reasoning agent → placement recommendations + report
    ↓
Annotated floor plan + compliance report (frontend)
```

## Key Design Decision

**LLM does semantic extraction and reasoning. Code does geometry.**

GPT-4o identifies and labels elements. `shapely` computes all distances and spatial relationships. This keeps the geometry precise and the LLM focused on what it's good at.

## Stack

- **Backend**: Python, FastAPI, OpenAI API
- **Geometry**: shapely, networkx
- **PDF processing**: pymupdf (fitz)
- **Frontend**: Single HTML file, vanilla JS

## Setup

```bash
pip install -r requirements.txt
export OPENAI_API_KEY=your_key_here
cd backend
uvicorn main:app --reload
```

Then open `frontend/index.html` in a browser (or serve it).

## Scope (v1 Demo)

- Single floor plans only
- PDF input (not DWG/Revit)
- Fire extinguisher placement (NFPA 10)
- Basic egress analysis (NFPA 101)
- Advisory output only — not a certified compliance check

## NFPA 10 Rules Implemented

- Max travel distance to extinguisher: 75 ft
- Max mounting height: 60 inches
- Min rating: 2A:10B:C for general occupancy
- Coverage area per unit: 3,000 sq ft (light hazard)
- Extinguishers required near exits and hazardous areas
