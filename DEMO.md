# Démo Pitch Day (3 minutes)

## Avant de passer (15 min avant)
1. Brancher le chargeur, fermer Chrome/VirtualBox et les autres applis (la RAM est limitée à 16 Go).
2. Lancer Ollama, puis `.\run.ps1 backend`, et ouvrir http://127.0.0.1:8000
3. **Se connecter avant de passer** : entrer son email, puis le code. En mode démo, le code s'affiche à l'écran si l'email ne part pas.
4. Poser une fois chaque question du script : le modèle se charge et les réponses suivantes sont plus rapides.
5. Générer un quiz et **laisser l'onglet ouvert** : ne pas le générer en direct.
6. Ouvrir la page Admin dans un autre onglet, token déjà saisi (ne pas le montrer).
7. Enregistrer une vidéo du parcours : c'est le plan B.
8. Après la présentation, arrêter le serveur (Ctrl+C) : il est accessible aux autres appareils du même Wi-Fi.

## Script
| Temps | À l'écran | À dire |
|---|---|---|
| 0:00-0:25 | Accueil | « À l'EMSI, les réponses sont dispersées entre les PDF, WhatsApp et l'administration. Notre assistant les réunit. Il tourne en local : pas d'API payante, les données restent chez nous. » |
| 0:25-0:45 | Chat : `Combien coûte une année à l'EMSI ?` | « Une question que tout le monde pose. » Montrer les sources : « La réponse vient de nos documents, et la source est affichée. » |
| 0:45-1:05 | Chat : `fin kayn EMSI f fes ?` | « L'étudiant écrit en darija, l'assistant comprend et répond avec l'adresse et le téléphone. » |
| 1:05-1:35 | Chat : `Quel est le prix du parking de l'école ?` | « S'il ne sait pas, il n'invente pas : il propose un ticket. » Créer le ticket. |
| 1:35-2:05 | Onglet Quiz déjà prêt | « Il crée aussi des quiz à partir des vrais cours. » Répondre à une question. |
| 2:05-2:35 | Admin : ticket, puis statistiques | « L'administration répond ici et voit les questions les plus fréquentes. » |
| 2:35-3:00 | Accueil | « 80 documents indexés, une IA 100 % locale. Prochaine étape : un test avec une vraie classe. » |

Questions de secours (testées le 24 décembre 2026) :
- `Combien de points on perd pour 3 absences ?` : 0,6 point (0,2 par absence)
- `3tini cours dyal java` : liste des cours et examens, réponse immédiate
- `ach howa trigger f SQL Server ?` : explication tirée du cours

À éviter en direct : `C'est quoi une clé étrangère en SQL ?` (l'assistant ne trouve pas la réponse).

Pendant l'attente d'une réponse, expliquer : « Il cherche les passages proches, puis rédige à partir d'eux. »

## Plan B
- Réponse trop lente : continuer à parler, puis passer à la vidéo.
- Ollama en panne : montrer la vidéo, puis l'Admin et le test de niveau (son plan de secours marche sans IA).

## Questions probables du jury
- **Pourquoi pas ChatGPT ?** Il ne connaît pas nos documents ; ici les sources sont citées et tout reste en local.
- **Et s'il se trompe ?** Un petit modèle peut se tromper : on affiche les sources et on propose un ticket.
- **Le règlement est-il officiel ?** Le règlement général est un exemple, à remplacer par le texte officiel. La règle des absences (0,2 point) a été saisie à part, à faire confirmer par l'école.
- **D'où viennent les informations sur l'EMSI ?** Du site et des brochures de l'EMSI, et de quelques articles. Le guide indique ses sources et précise qu'il n'est pas officiel. La procédure d'admission vient d'un article de 2018.
- **Pourquoi le code s'affiche à l'écran ?** C'est le mode démo. En version réelle, le code arrivera par email.
