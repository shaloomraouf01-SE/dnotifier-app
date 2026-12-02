# DNotifier App

Python app using the [DNotifier SDK](https://pypi.org/project/dnotifier/) for realtime messages and AI, built from `requirements.txt`:

- `dnotifier>=1.0.17`
- `python-dotenv`
- `pytest`, `pytest-asyncio>=0.24`

## Setup

```bash
pip install -r requirements.txt
cp .env.example .env
# edit .env — put your real DNOTIFIER_APP_ID and DNOTIFIER_SECRET in it
# (app.dnotifier.com -> Apps -> Create app)
```

## Run

```bash
# Ask the AI (HTTP)
python main.py --ask "Summarize our refund policy in two sentences."

# Send a realtime message (WebSocket)
python main.py --mode realtime --receiver user-bob --message "Hello from DNotifier!"
```

Without keys, `main.py` exits with a clear error instead of crashing in the SDK.

## Agent (`agent.py`)

Calculator agent — registers a `math.add` tool, then asks the agent "What is 21 + 21?" using provider `open_ai`, model `gpt-4o-mini`.

```bash
python agent.py
```

Before running it, do both of these:
1. Set your DNotifier keys (`DNOTIFIER_APP_ID` and `DNOTIFIER_SECRET`) — in `.env` locally, or in Colab Secrets.
2. Enable AI in DNotifier: AI Studio → Providers → add your OpenAI key. Without this the agent call errors.

In Colab, section 8 of `DNotifierApp.ipynb` writes `agent.py` and runs it. Note: the Colab copies live in session storage — if the runtime recycles, re-run the `%%writefile` cells or re-upload the notebook. The files in this folder are the durable copies.

## Visual Studio

Open `DNotifierApp.sln` in Visual Studio (Python workload). `main.py` is the startup file. Or just open the folder and run the commands above in a terminal.

## Tests

```bash
pytest
```

Tests mock the DNotifier client — no network or real keys needed.
