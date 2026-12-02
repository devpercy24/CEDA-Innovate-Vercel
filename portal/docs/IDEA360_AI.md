# Idea 360 — knowledge and model assistance

## How suggestions are produced

1. The applicant supplies the idea title, exact problem, solution and business assumptions. The browser cannot advance past incomplete steps because the backend validates each stage in order.
2. Local guidance detects proposal-specific topics from those user-written fields. For example, a cattle-tracking proposal receives a livestock action, not generic irrigation advice. It combines sector guidance with evidence quality, competition, funding-gap and income/expense calculations.
3. Financial calculations are done separately with `Decimal` so an AI response cannot replace or silently change applicant figures.
4. After submission, a snapshot is saved. The applicant or reviewer can download the assessment as PDF.
5. Only if a model is configured **and the applicant explicitly agrees** can the server send selected proposal fields to a model provider for deeper development suggestions.

## Optional OpenAI Responses API

Create a provider API key outside the application source and place these entries in the private `.env`:

```ini
IDEA360_AI_PROVIDER=openai
IDEA360_AI_MODEL=YOUR_SUPPORTED_MODEL_ID
OPENAI_API_KEY=YOUR_PRIVATE_SERVER_API_KEY
IDEA360_WEB_SEARCH=false
```

If your OpenAI API account supports the model and web-search tool, set `IDEA360_WEB_SEARCH=true` to allow web-assisted suggestions. This incurs provider usage costs and requires Internet connectivity. The backend sends requests to `https://api.openai.com/v1/responses` using `store=false`. A key is never sent to browser JavaScript. For an alternative provider, use `IDEA360_AI_PROVIDER=compatible`, `IDEA360_AI_ENDPOINT=<https-or-local-endpoint>` and `IDEA360_AI_MODEL=<model>`.

**Important:** No foundation model is trained by this project and no real-time web research happens when the service is unconfigured or consent is absent. The local adviser works offline but has limited curated knowledge. External model suggestions can be wrong and must be checked; the system specifically requires uncertainty and evidence gaps to be disclosed. A model cannot score, approve, or reject an applicant's idea.

## Privacy and quality checks

The server sends only selected proposal fields, not personal account details or uploaded documents. Users must consent to any third-party transfer. Determine data residency, retention, confidentiality and any applicable agreements before public production. Evaluate suggestions on many distinct industries (livestock, irrigation, waste, finance, logistics, health) with blinded human reviews for relevance, hallucinations, fairness and factual accuracy. Never present unverified market research as an official CEDA finding.
