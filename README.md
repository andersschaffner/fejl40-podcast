# Fejl 40 som podcast

Feed: https://andersschaffner.github.io/fejl40-podcast/feed.xml

Nyt afsnit:

    python3 publish.py --mp3 fil.mp3 --title "Titel" --summary "Undertitel" --link https://fejl40.substack.com/p/... --date 2026-12-15

Scriptet justerer lydniveauet, gemmer lyden i `audio/` og bygger `feed.xml` og `index.html`. Commit og push udgiver afsnittet.
