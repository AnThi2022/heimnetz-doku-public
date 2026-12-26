# heimnetz-doku-public

Öffentliche, bereinigte Dokumentation eines Heimnetzes mit **zwei Standorten** und einem **lokalen LLM**. Sie zeigt den Aufbau als Muster:

- Rechner an beiden Standorten per Wake-on-LAN einschalten, auch über die Standortgrenze hinweg, über die TR-064-Schnittstelle der FritzBoxen.
- Ein kleiner Python-Agent, der ein Ollama-Modell auf einem eigenen GPU-Server per HTTPS anspricht und Wartungsaufgaben per SSH erledigt.
- Gleiche Härtung auf allen Rechnern: von außen nur SSH, auf dem LLM-Server zusätzlich der HTTPS-Port des Gateways.

Echte Betriebsdaten (Adressen, MACs, Rechnernamen, Fingerabdrücke, Änderungsprotokoll) stehen in einem privaten Schwester-Repo.

| Dokument | Zweck |
|---|---|
| [docs/01-architektur.md](docs/01-architektur.md) | Architekturskizzen (Mermaid) |
| [docs/02-wake.md](docs/02-wake.md) | Wake-on-LAN über FritzBox TR-064 |
| [docs/03-agent.md](docs/03-agent.md) | Agent mit lokalem LLM |
| [docs/04-haertung.md](docs/04-haertung.md) | Härtung: von außen nur SSH, Fallstricke, Prüfbefehle |
| [scripts/](scripts/) | `wake` und `agent.py` mit Platzhaltern |
| [config/](config/) | Vorlage für die Zugangsdaten |

## Stack

Fedora · NetworkManager · FRITZ!Box (TR-064) · Ollama · Caddy (`tls internal`) · firewalld · SELinux · Python 3 + `requests` · curl

## Platzhalter

| Platzhalter | Bedeutung |
|---|---|
| Standort A, Standort B | zwei Netze, deren FritzBoxen miteinander verbunden sind und gegenseitig routen |
| `ROUTER_A_IP`, `ROUTER_B_IP` | LAN-Adresse der FritzBox am jeweiligen Standort |
| `NETZ_A`, `NETZ_B` | die beiden LAN-Netze |
| `LLM_IP` | Adresse des LLM-Servers |
| `llm`, `server-a`, `server-b`, `notebook`, `forum` | Rechnernamen |
| `AA:BB:CC:00:00:0x` | MAC-Adressen |

## Regeln für dieses Repo

- Nur Inhalte, die öffentlich sein dürfen: keine Adressen, keine MACs, keine Rechner- oder Ortsnamen, keine Zugangsdaten, keine Fingerabdrücke.
- Neue Inhalte zuerst im privaten Repo erfassen, dann bereinigt hierher übernehmen.
- Vor jedem Push prüft ein pre-push-Hook den Stand auf echte Werte. Das Prüfskript liegt bewusst nur im privaten Repo.
