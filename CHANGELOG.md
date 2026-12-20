# Historique

## V2.0 (20 décembre 2026)

- Refonte complète : un seul modèle de page pour les 6 équipes jeunes (U13 Pré-Excellence, U13 Standard, U15 Pré-Excellence, U15 Inter-Départemental, U18 Inter-Départemental, U18 Standard).
- Équipes seniors retirées.
- Nouveau design aux couleurs du blason : prochain match mis en avant, compte à rebours, itinéraire, ajout à l'agenda, calendrier .ics auquel on peut s'abonner, équipe favorite, mode sombre.
- Accueil « tous les matchs », trié par prochain match.
- Le moteur est maintenant dans le dépôt (`scripts/`) et tourne via GitHub Actions, une fois par jour à 18h (environ 9 requêtes FFHandball par jour, aucun appel à une IA).
- Source unique : FFHandball (données structurées).
- Fin des tâches planifiées sur la VM Hermes.
- L'ancienne URL `smuc-handball/` redirige vers l'accueil.

## V1 (sept. à déc. 2026)

- Page U15 Pré-Excellence générée par l'agent Hermes (VM), plus des mini-pages par équipe (source HandStats).
