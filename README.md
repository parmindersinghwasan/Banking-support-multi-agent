# Multi-Agent Banking Support System

An AI-powered customer support assistant for banking teams. It reads incoming customer messages, figures out what the customer wants, sends the message to the right specialist AI agent, logs the ticket safely in a database, and records everything for audit and debugging.

## Why I Built This
In banking and financial operations, pure AI chatbots can be unpredictable. This project combines **CrewAI** (for smart language understanding) with **regular Python and SQLite** (for strict rules, ticket tracking, and safety nets). If the AI ever fails or gives a confusing answer, the app does not crash—it safely falls back to `Unclassified` and logs the exact error.

## How It Works (Step by Step)
1. **Customer sends a message** in the Streamlit app.
2. **Classifier Agent** (`classifier_agent.py`) reads the message and labels it as a **Query**, **Negative Feedback**, or **Positive Feedback**.
3. **Orchestrator** (`orchestrator.py`) acts like a team lead—it checks the label and passes the work to the right specialist:
   - `query_agent.py` answers general banking/account questions.
   - `feedback_agent.py` responds politely to complaints or praise.
4. **Database** (`database.py`) saves the ticket in a local SQLite database (`data/support_tickets.db`).
5. **Logger** (`logger.py`) saves a step-by-step audit trail (`logs/agent_trace.jsonl`) so you can see exactly what happened if something gets stuck.
6. **Evaluation** (`evaluations.py`) runs test messages to check if the system is still classifying and routing accurately.

## Dashboard Tabs
The **Streamlit** web app (`streamlit_app.py`) has 4 simple tabs:
- **Live Agent:** Test customer messages in real time and see the AI response.
- **Tickets:** View all saved tickets from the SQLite database.
- **Logs:** Inspect step-by-step execution traces and errors for debugging.
- **Evaluation:** Run test cases to check accuracy and routing quality.

## Project Files
```text
├── orchestrator.py       # Controls the workflow, routing, and error fallbacks
├── classifier_agent.py   # Labels incoming customer messages
├── query_agent.py        # Handles banking/support queries
├── feedback_agent.py     # Handles complaints and positive feedback
├── database.py           # Saves and reads tickets in SQLite
├── logger.py             # Records step-by-step audit logs
├── evaluations.py        # Tests accuracy with scripted prompts
├── llm.py                # Connects to the AI model
├── config.py             # App settings and labels
├── streamlit_app.py      # 4-tab web dashboard
└── requirements.txt      # Python packages needed to run the app
