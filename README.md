# Assistant scolaire — FastAPI + RAG + Ollama + Tickets

Chatbot local pour une école : il répond aux questions des élèves à partir des documents
de l'établissement (RAG) et, s'il ne trouve pas la réponse, propose de créer un **ticket**
traité par l'administration.

## Architecture

```
app/                  backend FastAPI
  main.py             API (chat, documents, tickets, stats) + sert le build React
  rag.py              extraction PDF/TXT, découpage, embeddings, recherche cosinus, prompt
  ollama_client.py    appels /api/embed et /api/chat d'Ollama
  notifications.py    emails SMTP des tickets
  db.py               SQLite (SQLAlchemy) : documents, chunks (+ vecteurs), tickets
  config.py           paramètres (.env)
frontend/             React 19 + Vite + Tailwind CSS 4 + lucide-react
  src/pages/Chat.jsx         chat élève (markdown, sources, suggestions, création de ticket)
  src/pages/TrackTicket.jsx  suivi d'un ticket (n° + email)
  src/pages/Admin.jsx        tableau de bord : stats, tickets (réponse/statut), documents (glisser-déposer)
tests/                tests pytest (Ollama mocké)
DEMO.md               script de la démo de 3 minutes
docs_exemple/       document de démonstration
```

Flux : question → embedding → top-k chunks (score ≥ `MIN_SCORE`) → LLM avec contexte →
réponse + sources. Pas de contexte pertinent, ou le modèle répond `NO_ANSWER` → `suggest_ticket: true`.

## Installation

1. Installer Python 3.11+, Node.js 20+ et [Ollama](https://ollama.com), puis :
   ```
   ollama pull llama3.2
   ollama pull nomic-embed-text
   ```
2. Projet :
   ```
   python -m venv .venv
   .venv\Scripts\activate
   pip install -r requirements.txt
   copy .env.example .env      # changer ADMIN_TOKEN
   uvicorn app.main:app --reload
   ```
3. Frontend :
   ```
   cd frontend
   npm install
   npm run dev        # développement : http://localhost:5173 (proxy /api → :8000)
   npm run build      # production : FastAPI sert ensuite frontend/dist sur http://127.0.0.1:8000
   ```
4. Ouvrir la page Admin, saisir le token, glisser `docs_exemple/reglement_interieur.md`,
   puis poser des questions dans le Chat.

Documentation API interactive : http://127.0.0.1:8000/docs

## Endpoints

| Méthode | Route | Accès |
|---|---|---|
| POST | `/api/chat` | public |
| POST/GET/DELETE | `/api/documents` | admin (`X-Admin-Token`) |
| POST | `/api/tickets` | public |
| GET | `/api/tickets/{id}?email=` | élève (email) ou admin |
| GET / PATCH | `/api/tickets`, `/api/tickets/{id}` | admin |

## Notifications email

Configurer `SMTP_*`, `MAIL_FROM` et `STAFF_EMAIL` dans `.env` (Gmail : `smtp.gmail.com`, port 587,
mot de passe d'application). Emails envoyés en arrière-plan :

- **Nouveau ticket** → confirmation à l'élève (s'il a donné son email) + alerte au personnel (`STAFF_EMAIL`, plusieurs adresses séparées par des virgules)
- **Statut ou réponse modifiés** → email à l'élève avec la réponse de l'administration (un changement de priorité seul ne déclenche rien)

Si `SMTP_HOST` est vide, les emails sont seulement écrits dans les logs (pratique en développement).
Un échec SMTP est journalisé et ne bloque jamais l'API.

## Tests

```
pytest
```

## Pistes suivantes
- Authentification élèves/personnel (JWT) au lieu d'un token admin unique
- Notification email quand un ticket est résolu
- Base vectorielle (Chroma, pgvector) si le nombre de documents devient important
- Streaming des réponses
