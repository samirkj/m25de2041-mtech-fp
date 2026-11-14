# Agentic DataOps

**An autonomous framework for self-healing data pipelines with cost-aware remediation.**

This is a LangGraph agent which monitors an ETL pipeline involving multiple tables. It identifies 5 different failure modes, diagnoses them using RAG, remedies them and validates them. A cost gate is used to determine whether expensive remedies should be delayed. It is compared to a Great Expectations rule based solution.

Developed as an MTech project by Samir Kumar Jyotishi (M25DE2041) at IIT Jodhpur.

## Results

Trials were performed on the Olist e-commerce dataset with 100 trials. Cost gate was not used.

| Metric | Agent | Great Expectations |
|---|---|---|
| Number of failures detected | 100/100 | 100/100 |
| False positives | 0 | 0 |
| Correct choice | 100/100 | n/a |
| Validated fix | 100/100 | 0 |
| Perfect restoration of data | 80/100 | n/a |
| Time to fix | 1.3s | Detection 1.1s, then manual |

Hard trials were performed which had ambiguous/simple composite issues. 50/50 were solved after fixing the detector. Before running the detector 8/10 were solved. These are also present in the repo. (50 trials)
Cost gate was used. 12 failures out of 20 expensive re-ingests were delayed. Remediation costs ranged from $0.79 to $0.46 per trial. All trials were solved (100%) down to 86%. Delaying remedy means it cannot be resolved. It is a trade-off between resolution and budget.
Forecasting was done with an ensemble of Prophet and XGBoost with a MAPE of 3.6% on 28 test instances.
Only Null spikes had less than perfect restoration. They are remedied by filling with median values.

## Architecture

```mermaid
flowchart LR
CSV["Olist CSV files"] --> DB[("DuckDB
5 tables")]
INJ["Failure injectors"] --> DB
DB --> DET["Detect"]
subgraph AGENT["LangGraph agent"]
DET --> PLAN["Plan: RAG + LLM"]
PLAN --> GATE["Cost gate"]
GATE --> FIX["Remediate"]
FIX --> VER["Verify"]
end
KB[("ChromaDB

18 fix patterns")] --> PLAN
FC["Prophet + XGBoost
spend forecast"] --> GATE
DB --> GE["Great Expectations
baseline, alerts only"]
```
5 failure modes: Schema drift, Null spikes, Type mismatch, Volume drop, Categorical inconsistency.
6 actions the agent can perform: rename_column_back, cast_type_back, impute_nulls, normalize_categories, reingest_table, escalate_to_human. The agent will pick an action from this list. Each action has pre-conditions.
## Screenshots
![Overview](docs/overview.png)
![Live Demo](docs/live-demo.png)
![Cost/FinOps](docs/cost.png)
## Getting Started
Python version 3.11+. Developed using Python 3.13.
```bash
git clone https://github.com/samirkj/m25de2041-mtech-fp.git
cd m25de2041-mtech-fp
python -m venv venv
venv\Scripts\activate          # macOS/Linux: source venv/bin/activate
pip install -r requirements.txt
```
Copy .env.example to .env, input your free Groq key (https://console.groq.com). Optionally input a LangSmith key.
Download the Olist Brazilian E-Commerce Dataset (https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce) from Kaggle. Extract the CSVs into data/raw/.
Build database, healthy baseline and baseline rules:
```bash
python load_data.py
python baseline.py
python -c "from baseline_ge import build_rules; build_rules()"
```
Start dashboard:
```bash
python -m streamlit run app.py
```
The Groq model used can be changed in agent.py. Depending on your account the models available will change.
## Benchmarking
```bash
python benchmark.py --trials 20 --gate off --out results_gate_off.csv
python benchmark.py --trials 20 --gate on --out results_gate_on.csv
python benchmark_hard.py --trials 10 --out results_hard.csv
python show_results.py
```
Each benchmark will take about 10-15 minutes to run. LLM will be called.
## Repo Structure
| File | Description |
|---|---|
| agent.py | LangGraph agent for detecting, planning, cost-gating, remediation and validation |
| detectors.py, stats.py, baseline.py | Detect health issues using snapshot of healthy baseline |
| remediation.py | 6 actions the agent can perform |
| rag_store.py, fix_patterns.py | ChromaDB containing 18 fix patterns |
| failure_injectors.py, load_data.py | Inject failures. Load tables |
| baseline_ge.py | Great Expectations Rule based baseline |
| cost_model.py, forecast.py | Cost model. Forecast using Prophet and XGBoost |
| benchmark.py, benchmark_hard.py, show_results.py | Benchmarking. Show results |
| app.py, cost_chart.py | Streamlit dashboard |
| `results_*.csv` | Benchmark results |

| spend_history.csv | Daily synthetic cost data. Used to train forecast. |
| tests/ | Manual testing. Run using python -m tests.test_all. |
## Limitations
Costs are not real. Cost model and 120 days of cost data are synthetic. This means the forecast accuracy does not reflect real world cloud costs.
Baseline resolution time assumes a response time from a human (1, 5 or 15 mins). Great Expectations only provides alerts.
Failures are only injected into one dataset (5 tables). Failures are randomly generated using a limited number of scenario templates.
LLM output is not 100% deterministic even at temperature 0.
Parquet files were originally going to be read from S3. This was never completed. Data is loaded from local CSV into a DuckDB.
Data is filled with medians so passes health check but data is not restored.
Research prototype. No authentication, scalability or rollback guarantees.
## Technologies Used

LangGraph, LangChain, Groq (openai/gpt-oss-120b), ChromaDB, sentence-transformers (MiniLM), DuckDB, Great Expectations, Prophet, XGBoost, Streamlit, Plotly.

## Author

Samir Kumar Jyotishi, MTech in Data Engineering, IIT Jodhpur.
Department: AI - School Of Artificial Intelligence And Data Science (AIDE)