# Démo Pitch Day (3 minutes)

## Avant de passer (15 min avant)
1. Brancher le chargeur, fermer Chrome/VirtualBox et les autres applis (la RAM est limitée à 16 Go).
2. Lancer Ollama, puis `.\run.ps1 backend`, et ouvrir http://127.0.0.1:8000
3. Poser une question dans le chat : le premier appel charge le modèle et est plus lent.
4. Générer un quiz et **laisser l'onglet ouvert** : ne pas le générer en direct.
5. Ouvrir la page Admin dans un autre onglet, token déjà saisi (ne pas le montrer).
6. Enregistrer une vidéo du parcours : c'est le plan B.

## Script
| Temps | À l'écran | À dire |
|---|---|---|
| 0:00-0:25 | Accueil | « À l'EMSI, les réponses sont dispersées entre les PDF, WhatsApp et l'administration. Notre assistant les réunit. Il tourne en local : pas d'API payante, les données restent chez nous. » |
| 0:25-1:05 | Chat : `kifach n justifier l ghiyab dyali ?` | « L'étudiant écrit en darija, l'assistant répond en français. » Ouvrir la source : « La réponse vient du règlement, et la source est affichée. » |
| 1:05-1:35 | Chat : `Quel est le prix du parking de l'école ?` | « S'il ne sait pas, il n'invente pas : il propose un ticket. » Créer le ticket. |
| 1:35-2:05 | Onglet Quiz déjà prêt | « Il crée aussi des quiz à partir des vrais cours. » Répondre à une question. |
| 2:05-2:35 | Admin : ticket, puis statistiques | « L'administration répond ici et voit les questions les plus fréquentes. » |
| 2:35-3:00 | Accueil | « 68 documents indexés, une IA 100 % locale. Prochaine étape : un test avec une vraie classe. » |

Pendant l'attente d'une réponse, expliquer : « Il cherche les passages proches, puis rédige à partir d'eux. »

## Plan B
- Réponse trop lente : continuer à parler, puis passer à la vidéo.
- Ollama en panne : montrer la vidéo, puis l'Admin et le test de niveau (son plan de secours marche sans IA).

## Questions probables du jury
- **Pourquoi pas ChatGPT ?** Il ne connaît pas nos documents ; ici les sources sont citées et tout reste en local.
- **Et s'il se trompe ?** Un petit modèle peut se tromper : on affiche les sources et on propose un ticket.
- **Le règlement est-il officiel ?** Non, c'est un exemple. Il faut le remplacer par le règlement officiel de l'EMSI.
