# 08 — Privacy and Testing

## Privacy
- The dashboard sends the statement to the FastAPI server for in-memory processing. The server does not persist statements or merchant mappings. Browser localStorage retains merchant corrections and valid AI assignments.
- Never log raw transactions, descriptions or amounts.
- LLM calls may include only: unique merchant names (categorizer) and aggregated
  numbers (advisor). Never send full statements.
- `.env` and any real CSVs are in `.gitignore`. Only fake sample data is committed.
- README must tell users what is and isn't sent to the API.

## Testing
- pytest; each agent has its own test file
- LLM is ALWAYS mocked in unit tests (inject a fake client into `utils/llm.py`)
- Analyst and Forecaster tests use small hand-computed fixtures
- One integration test: sample CSV -> full Report with mocked LLM
- Edge cases: empty CSV, one month of data, all income, missing columns, duplicate rows, negative/positive sign conventions

## Style
- Type hints everywhere, docstrings on public functions
- Functions under ~40 lines where possible
- No global state except the config and cache objects
