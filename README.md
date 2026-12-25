# Mercek · Intelligent SQL Assistant

A Turkish retail reporting workspace. Compare store capacity, sales and stock using natural-language questions, inspect the generated query and download the report as an Excel workbook.

![Outlet capacity change in three synthetic categories](docs/report.png)

[64-second walkthrough](docs/demo.mp4) · [API schema](docs/openapi.json) · [Report engine and dataset generator](ai/main.py) · [Integration checks](ai/test_main.py)

## Run

Run `docker compose up --build` and open [Mercek](http://localhost:5081). The default uses SQLite and a deterministic Turkish planner. All 780 observations are synthetic (5 stores × 3 categories × 52 weeks). No employer records or API keys are needed.

Try **Türkiye’deki outlet mağazalarının son 12 haftalık kapasite değişimini ülke ve kategori bazında karşılaştır**. In weeks 41–52 Basic increases by 9 units, Denim declines by 3 and Outdoor increases by 3. **Son 8 hafta satış** switches to a weekly line chart.

## Architecture

```mermaid
flowchart LR
  Angular[Angular + ECharts] --> Net[ASP.NET Core gateway]
  Net --> Python[FastAPI query planner]
  Python -. optional .-> LLM[Ollama structured output]
  Python --> Check[Plan validation + SQLGlot]
  Check --> Reader[Read-only SQLite or SQL Server]
  Reader --> Report[Chart data and XLSX]
```

The planner chooses a metric, dimensions and period. Only allowlisted columns enter the SQL compiler. Filter values are parameterized. SQLGlot checks that the generated statement is a single SELECT on the expected tables. The API accepts questions, never arbitrary SQL. Reads have a five-second database timeout and a 200-row response limit.

The selected scope and parameters are shown with every query. The default deployment role is restricted to Türkiye. The regional role can also read Bulgaria. This is deployment-level scoping. Individual accounts and single sign-on are future work. Only deploy locally with synthetic data. Recent questions are saved in browser storage.

## API and configuration

POST JSON with a question string to `/api/report` for rows, explanation, SQL, chart and elapsed milliseconds. The same request to `/api/excel` regenerates the report as XLSX. See the [OpenAPI contract](docs/openapi.json).

Copy .env.example to .env to configure optional services. Set OLLAMA_MODEL to an installed model supporting structured output. The local endpoint receives the question and a fixed schema description. SQL text always comes from the compiler. Each model call can take up to 45 seconds. No paid API is used. Infrastructure costs depend on the host.

For SQL Server use a separate empty test database. Import the synthetic tables with the seed function in ai/main.py using a setup connection and the %s parameter marker. Assign a dedicated login SELECT access only on stores and weekly, then set SQL_SERVER, SQL_DATABASE, SQL_READER and SQL_PASSWORD. Keep the setup login out of the application. The included CI suite uses SQLite.

## Verification and limits

In ai/ with Python 3.12, run `pip install -r requirements.txt` and `python -m pytest -q`. CI builds the .NET gateway, Angular bundle and Python container, then requests a report and validates its XLSX archive. The sample screenshot shows one local execution. Its timing is illustrative.

The fallback understands the examples above and a limited vocabulary. This version uses a fixed schema, not dynamic schema discovery. It does not support arbitrary filters or complex period arithmetic. Weeks are synthetic. Stock and capacity are snapshots, sales also include a period sum. Excel reruns the question, so optional model output can vary.

Next steps include a SQL Server integration fixture, schema retrieval, user-specific authorization and comparison against a larger Turkish intent benchmark.

## Measured SQL results and follow-up questions

Run `python benchmark.py` from ai/ for 72 Turkish template combinations across 3 metrics, 6 intervals, 2 grouping dimensions and 2 store scopes. The benchmark compares returned groups and integer values with an independent grouping of the same fixtures. TestClient latency includes request processing and SQLite. These results describe the constrained planner, not LLM accuracy.

POST /api/dialog on the Python service with the following body. The read-only demonstration uses an isolated synthetic panel covering two years, with weeks 41–52 as its only period. Send the first turn, then the first two, then all three. The client carries context. Unsupported follow-ups return 422.

```json
{"messages":["Son 12 haftada kapasitesi artmasına rağmen satışları düşen mağazaları getir.","Sadece outlet mağazalarını göster.","Bunları geçen yılın aynı dönemiyle karşılaştır."]}
```

[Inspect the trace](https://navycoder70.github.io/en/projects/mercek/)
