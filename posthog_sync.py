#!/usr/bin/env python3
"""Sender podcastens downloads fra OP3 til PostHog. Køres dagligt af GitHub Actions.

Én hændelse ("podcast_download") pr. download. Hver får et fast id, så den samme
download ikke tælles dobbelt, selvom perioderne overlapper.
Loggen er offentlig: skriv aldrig nøgler eller lytter-id'er ud.
"""
import base64, json, os, sys, uuid
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parent
OP3 = os.environ.get("OP3_API", "https://op3.dev/api/1")
HOSTS = os.environ.get("POSTHOG_HOSTS", "https://eu.i.posthog.com https://us.i.posthog.com").split()
UA = {"User-Agent": "fejl40-podcast-sync"}


def notice(msg, level="notice"):
    print(f"::{level}::{msg}")


def stop(msg):
    notice(msg, "error")
    sys.exit(1)


def op3(path, token, **params):
    req = Request(f"{OP3}{path}?{urlencode(params)}", headers={**UA, "Authorization": f"Bearer {token}"})
    with urlopen(req, timeout=60) as r:
        return json.load(r)


def post(url, body):
    req = Request(url, json.dumps(body).encode(), {**UA, "Content-Type": "application/json"})
    with urlopen(req, timeout=60) as r:
        return r.read()


def posthog_host(key):
    """Find ud af, om projektet ligger på EU- eller US-serverne."""
    for h in HOSTS:
        try:
            post(f"{h}/flags/?v=2", {"api_key": key, "distinct_id": "region-check"})
            return h
        except HTTPError as e:
            if e.code != 401:
                raise
    stop("PostHog kender ikke nøglen i POSTHOG_KEY. Den skal være projektets token og begynde med phc_.")


def main():
    token = os.environ.get("OP3_TOKEN", "").strip()
    key = os.environ.get("POSTHOG_KEY", "").strip()
    days = int(os.environ.get("DAYS") or 7)
    if not token or not key:
        stop("OP3_TOKEN eller POSTHOG_KEY mangler under Settings > Secrets and variables > Actions.")
    host = posthog_host(key)
    notice(f"PostHog-nøglen virker ({host.split('//')[1].split('.')[0].upper()}).")

    feed = json.loads((ROOT / "config.json").read_text("utf-8"))["base_url"] + "feed.xml"
    feed_id = base64.urlsafe_b64encode(feed.encode()).decode().rstrip("=")
    try:
        show = op3(f"/shows/{feed_id}", token)
    except HTTPError as e:
        if e.code == 404:
            notice("OP3 kender ikke podcasten endnu. Intet at sende. Prøver igen i morgen.")
            return
        if e.code in (401, 403):
            stop("OP3 afviste nøglen i OP3_TOKEN. Brug det, OP3 kalder Bearer token.")
        raise
    notice(f"Statistikside hos OP3: {show['statsPageUrl']}")

    eps = {e["file"].rsplit("/", 1)[-1]: e for e in
           (json.loads(p.read_text("utf-8")) for p in (ROOT / "episodes").glob("*.json"))}
    batch, cont = [], None
    while True:
        q = {"start": f"-{days}d", "format": "json", "limit": 1000, "bots": "exclude"}
        if cont:
            q["continuationToken"] = cont
        page = op3(f"/downloads/show/{show['showUuid']}", token, **q)
        for d in page["rows"]:
            if d.get("botType"):
                continue
            name = d["url"].split("?")[0].rsplit("/", 1)[-1]
            ep = eps.get(name, {})
            batch.append({
                "event": "podcast_download",
                "distinct_id": d["audienceId"],
                "timestamp": d["time"],
                "uuid": str(uuid.uuid5(uuid.NAMESPACE_URL, f"{d['time']}|{d['audienceId']}|{d['episodeId']}")),
                "properties": {"$process_person_profile": False, "$geoip_disable": True, "source": "op3",
                               "episode_title": ep.get("title", name), "episode_number": ep.get("number"),
                               "app": d.get("agentName"), "app_type": d.get("agentType"),
                               "device": d.get("deviceName"), "device_type": d.get("deviceType"),
                               "country": d.get("countryCode")}})
        cont = page.get("continuationToken")
        if not cont:
            break
    for i in range(0, len(batch), 200):
        post(f"{host}/batch/", {"api_key": key, "historical_migration": False, "batch": batch[i:i + 200]})
    notice(f"{len(batch)} downloads fra de seneste {days} dage sendt til PostHog.")


if __name__ == "__main__":
    main()
