# Assistant scolaire EMSI

Un assistant pour les étudiants : il répond aux questions à partir des documents de l'école et
affiche ses sources. S'il ne trouve pas la réponse, il propose d'ouvrir un ticket pour l'administration.
Le modèle d'IA tourne en local avec Ollama, sans API payante.

Projet étudiant de **Adham Ouarad**, réalisé en binôme. Ce n'est pas un service officiel de l'EMSI.

## Fonctions

**Pour l'étudiant**
- Chat en français et en darija, avec les sources de chaque réponse et l'historique des conversations
- Quiz créés à partir des cours, module par module
- Test de niveau adaptatif avec un plan de révision
- Questionnaire d'orientation vers les options du cycle ingénieur
- Création et suivi de tickets
- Connexion par code envoyé par email, sans mot de passe

**Pour l'administration**
- Import de documents (PDF, dossier complet, dossier surveillé)
- Réponse aux tickets, avec notification par email
- Statistiques, avis 👍 / 👎 et liste des questions sans bonne réponse
- Gestion des accès (emails autorisés, code d'invitation)
- Sauvegarde quotidienne de la base et des documents

## Résultats

Test du 25 décembre 2026, avec les 80 documents de notre base :
- 36 réponses correctes sur 42 questions de cours
- ticket proposé 9 fois sur 9 quand la réponse n'est pas dans les documents

L'assistant peut donc se tromper. C'est pour cela que les sources restent visibles et que les réponses
non vérifiées portent un avertissement.

## Comment ça marche

1. Les documents sont découpés en passages, puis transformés en vecteurs (`nomic-embed-text`).
2. Pour chaque question, une recherche hybride combine le sens (vecteurs) et les mots exacts (BM25).
3. Le modèle (`llama3.2`) rédige la réponse à partir des passages trouvés.
4. La réponse est comparée aux passages, phrase par phrase.
5. Sans passage pertinent, l'assistant propose un ticket.

| Partie | Technologies |
|---|---|
| Backend | Python, FastAPI, SQLAlchemy, SQLite |
| IA | Ollama (Llama 3.2, Qwen 2.5 pour les quiz, nomic-embed-text) |
| Frontend | React 19, Vite, Tailwind CSS 4 |
| Tests | pytest, avec Ollama simulé |

## Installation

Il faut Python 3.11+, Node.js 20+ et [Ollama](https://ollama.com).

```
ollama pull llama3.2
ollama pull qwen2.5:7b
ollama pull nomic-embed-text

python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env

cd frontend
npm install
npm run build
cd ..

uvicorn app.main:app
```

1. Dans `.env`, remplacer `ADMIN_TOKEN` par une longue valeur secrète.
2. Ouvrir http://127.0.0.1:8000, puis la page Admin, et saisir ce token.
3. Importer `docs_exemple/reglement_interieur.md` et poser une question dans le chat.

Les emails sont facultatifs : si `SMTP_HOST` est vide, ils sont seulement écrits dans les logs.
Pour afficher la documentation de l'API sur http://127.0.0.1:8000/docs, mettre `API_DOCS=true` dans `.env`.

## Données

Les cours, la base de données et les comptes ne sont pas dans ce dépôt. Seul un règlement d'exemple est fourni.

## Tests

```
pytest
```

## Organisation

```
app/            backend : chat, recherche, quiz, tickets, sécurité, sauvegarde
app/data/       questions du test de niveau, orientation, jeu d'évaluation
frontend/       interface React
tests/          tests automatiques
docs_exemple/   document d'exemple
```
