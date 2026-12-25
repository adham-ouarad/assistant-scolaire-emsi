# Démo Pitch Day (4 minutes, puis 4 minutes de questions)

Human Advantage AI Challenge, Operator Track, samedi 26 décembre 2026, 14 h, EMSI Roudani.

## Avant de passer (15 min avant)
1. Brancher le chargeur, fermer Chrome/VirtualBox et les autres applis (la RAM est limitée à 16 Go).
2. Le serveur démarre avec Windows : ouvrir http://127.0.0.1:8000. S'il ne répond pas, lancer `.\restart-server.ps1`. Ne pas lancer un deuxième serveur.
3. **Se connecter avant de passer** : entrer son email, puis le code. En mode démo, le code s'affiche à l'écran si l'email ne part pas.
4. Poser une fois chaque question du script : le modèle se charge et les réponses suivantes sont plus rapides.
5. Générer un quiz et **laisser l'onglet ouvert** : ne pas le générer en direct.
6. Ouvrir la page Admin dans un autre onglet, token déjà saisi (ne pas le montrer).
7. Enregistrer une vidéo du parcours : c'est le plan B.
8. Ouvrir la présentation HTML dans un autre onglet et tester le passage entre slides et démo.

## Script
| Temps | Qui | À l'écran | À dire |
|---|---|---|---|
| 0:00-0:30 | Adham | Slides 1 et 2 | Équipe, Operator Track, projet en une phrase. Puis un étudiant qui cherche le prix de son année, avec sa phrase réelle. |
| 0:30-0:45 | Binôme | Slide 3 | « On pose la question, l'IA cherche dans les documents, rédige et montre ses sources. » |
| 0:45-1:15 | Binôme | Chat : `Combien coûte une année à l'EMSI ?` | Montrer la réponse, puis les sources. |
| 1:15-1:40 | Binôme | Chat : `fin kayn EMSI f fes ?` | « On peut écrire en darija. » |
| 1:40-2:30 | Binôme | Chat : `Quel est le prix du parking de l'école ?`, ticket, page Admin, slide 4 | « Voici notre moment humain : l'IA s'arrête, une personne lit la question et décide de la réponse. » |
| 2:30-3:15 | Adham | Slide 5 | Avant et après, puis 36 réponses correctes sur 42, et un ticket proposé 9 fois sur 9 quand nos documents n'ont pas la réponse (test du 25 décembre). |
| 3:15-4:00 | Binôme | Slides 6 et 7 | « Répondre aux étudiants, l'école le fait tous les jours : nous améliorons ce travail. » Quatre étapes, puis merci. |

Slides 8 à 13 : annexes pour les questions du jury (darija, quiz, fonctionnement, résultats, base, sécurité).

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
- **Répond-il à tout ?** Aux cours et à l'école avec ses sources ; aux autres sujets avec une réponse générale, signalée. Sur l'école, sans document, il propose un ticket. Il ne donne ni météo, ni prix du marché, ni résultats sportifs.
- **Pourquoi pas ChatGPT ?** Il ne connaît pas nos documents ; ici les sources sont citées et tout reste en local.
- **Et s'il se trompe ?** Un petit modèle peut se tromper : on affiche les sources et on propose un ticket.
- **Le règlement est-il officiel ?** Le règlement général est un exemple, à remplacer par le texte officiel. La règle des absences (0,2 point) a été saisie à part, à faire confirmer par l'école.
- **D'où viennent les informations sur l'EMSI ?** Du site et des brochures de l'EMSI, et de quelques articles. Le guide indique ses sources et précise qu'il n'est pas officiel. La procédure d'admission vient d'un article de 2018.
- **Pourquoi le code s'affiche à l'écran ?** C'est le mode démo. En version réelle, le code arrivera par email.
