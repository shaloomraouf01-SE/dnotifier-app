# Reference Driven UI Agent — Screenshot version

Tum ek screenshot do, agent us jaisa UI code bana dega.

## Kaise kaam karta hai

```
screenshot.png
  -> ui-analyzer  (Gemini 2.0 Flash, vision — image ko dekh kar JSON spec)
  -> ui-planner   (Gemini 2.0 Flash — layout + colors + components ka plan)
  -> ui-builder   (GPT-4o — single-file HTML + Tailwind code)
  -> ui-reviewer  (Gemini 2.0 Flash — spec vs code, score + fix list)
  -> ui-builder (2nd pass, sirf agar fixes hon)
  -> ui.save_code tool -> output.html
```

Ye DNotifier Workflow hai — wahi `dnotifier-app` project, wahi App ID / Secret,
wahi pattern jo `agent_gemini.py` mein tha (`define_agent`, `tools.register`,
`run_workflow`). Image analyzer ko multimodal message ke tor par bheji jati
hai (DNotifier `ImageContentPart`: type `image`, mimeType, base64).

## Frontend — Reference UI Agent Studio

`reference-ui-studio.html` — browser mein kholo, koi install nahi chahiye.

- Screenshot upload / drag-drop + preview
- Prompt, output stack aur builder model choose karo — ye tumhare liye
  exact run command bana deta hai (`python ui_agent.py --image ...`)
- Agent pipeline (Analyzer → Planner → Builder → Reviewer) dikhata hai
- `output.html` ka code paste karo to live preview, copy aur download milta hai
- "Load sample UI" se preview kaise kaam karta hai, wo dekh sakte ho

Ek sach: live run frontend se nahi hota — DNotifier secret browser mein
safe nahi hai (wahi wajah jo calculator frontend mein thi). Frontend
command banata hai aur result ko preview karta hai; agent `ui_agent.py`
se VS / Colab mein chalta hai.

## Connect DNotifier — backend bridge (`server.py`)

Direct connection browser se **nahi** ho sakta — DNotifier secret static
page mein daalna unsafe hai, koi bhi use padh kar tumhara account use kar
sakta hai. Is liye flow ye hai:

```
Studio (browser) --POST /api/generate--> server.py --ui_agent.py--> DNotifier
Studio <--generated HTML JSON-- server.py
```

Secret sirf backend ke `.env` mein rehta hai, browser ko kabhi nahi bheja
jata. Steps:

```bash
pip install -r requirements.txt
# .env: DNOTIFIER_APP_ID + DNOTIFIER_SECRET
python server.py        # Studio khulta hai: http://localhost:8000
```

Phir Studio mein screenshot upload karo aur **"Generate UI with
DNotifier"** dabao — backend agent chala kar HTML wapas bhej dega aur
preview mein dikha dega. **"Check connection"** se pehle verify kar lo ke
backend chal raha hai aur keys set hain.

Bina backend ke tareeqa bhi chalta hai: Studio se run command copy karo,
VS / Colab mein `ui_agent.py` chalao, aur `output.html` ka code Studio
mein paste kar ke preview dekho.

## Run karo

### Visual Studio / local

```bash
cd reference-ui-agent
pip install -r requirements.txt
# .env banao (kabhi commit mat karo):
# DNOTIFIER_APP_ID=app_...
# DNOTIFIER_SECRET=...

python ui_agent.py --image reference.png --out output.html
python ui_agent.py --image reference.png --out output.html --prompt "Make it responsive, keep the same colours"
```

### Google Colab

1. Is folder ki files Colab mein upload karo (ya GitHub se lo).
2. `!pip install -r requirements.txt`
3. Colab Secrets mein `DNOTIFIER_APP_ID` aur `DNOTIFIER_SECRET` add karo.
4. Cell mein chalao:
   ```python
   !python ui_agent.py --image reference.png --out output.html
   ```
5. `output.html` download kar ke browser mein kholo.

### Bina keys ke test (dry run)

```bash
python ui_agent.py --image reference.png --dry-run --out output.html
```

Ye koi live call nahi karta — sirf prompts check karta hai aur ek template
HTML save karta hai.

## Options

| Option | Default | Matlab |
|---|---|---|
| `--image` | — | Reference screenshot (png / jpg / webp) |
| `--out` | `output.html` | Banne wali HTML file |
| `--prompt` | — | Extra instruction, jaise "dark mode bana do" |
| `--stack` | HTML + Tailwind CDN, single file | Kis stack mein code chahiye |
| `--builder-provider` / `--builder-model` | `open_ai` / `gpt-4o` | Builder model. Agar OpenAI Live na ho to: `--builder-provider google_gemini --builder-model gemini-2.0-flash` |
| `--dry-run` | off | Bina keys ke test |

## Sachi expectations

- Pehli output usually **70–80% close** hoti hai, 100% pixel-perfect nahi.
  Reviewer + 2nd pass is gap ko kam karta hai.
- Saaf, seedha screenshot do — seedha angle, achi roshni, poora UI nazar aaye.
  Blurry ya aadha screenshot ho to result bhi waisa hi hoga.
- Text wala design ho to analyzer text ko exactly copy karne ki koshish
  karta hai; phir bhi spelling ek dafa check kar lo.
- Kisi ki copyrighted design ki exact copy mat banao — reference se
  inspiration lo, text aur branding apni rakho.

## Files

- `ui_agent.py` — poora agent + workflow
- `requirements.txt` — `dnotifier>=1.0.17`, `python-dotenv`
- `.env.example` — keys ka format
- `test_ui_agent.py` — bina live run ke checks (syntax, image load, HTML extract)
