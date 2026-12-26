# 03 – Agent mit lokalem LLM

Skizze: [01-architektur.md, Abschnitt 3](01-architektur.md#3-agent-und-llm).

[`scripts/agent.py`](../scripts/agent.py) schickt eine Aufgabe an Ollama (`/api/chat` mit `tools`) und führt die Werkzeugaufrufe des Modells lokal oder per SSH aus. Alles, was etwas ändert, fragt vorher nach.

## Aufruf

```bash
python3 agent.py                  # interaktiv
python3 agent.py "Aufgabe"        # einmalig
python3 agent.py qwen4 "Aufgabe"  # anderes Modell, wenn es in der Modellliste steht
```

| Variable | Standard | Zweck |
|---|---|---|
| `MODEL` | `qwen4` | Modell |
| `OLLAMA_URL` | `https://llm:8443`, ohne Namensauflösung `https://LLM_IP:8443` | API |
| `NUM_CTX` | `196608` | Kontextlänge |
| `THINK` | nicht gesetzt | `0` oder `1` schickt `think` mit |
| `NO_COLOR` | nicht gesetzt | Farben aus |

`keep_alive` wird pro Anfrage gesetzt (`30m`). Die Server-Einstellung `OLLAMA_KEEP_ALIVE` bleibt unverändert.

## Werkzeuge

| Werkzeug | Rückfrage | Zweck |
|---|---|---|
| `host_check` | nein | feste lesende Prüfungen: `uptime`, `disk`, `memory`, `failed_units`, `updates`, `journal_errors`, `python_processes`, `load`, `gpu`, `ollama_models` |
| `host_command` | ja | beliebiger Befehl. Gesperrt sind u. a. `nvme`, `mkfs`, `wipefs`, `dd`, `fdisk`, `parted`, `mount`, `rm -r /`. Auf dem Forum-Server nur lesende Befehle |
| `wake_host` | ja | prüft per SSH, ob der Rechner läuft, sonst `~/bin/wake` |
| `forum_check`, `forum_log`, `forum_run` | `forum_run` ja | nur wenn `~/forum-analyse` lokal vorhanden ist |

Derselbe Code läuft auf mehreren Rechnern. Der lokale Rechner wird am Rechnernamen erkannt und ohne SSH angesprochen. Geloggt werden nur Token-Zähler.

## LLM-Server absichern

- Ollama nur auf `127.0.0.1:11434` (`OLLAMA_HOST` im systemd-Override).
- Caddy davor mit `tls internal` auf `:8443`, `reverse_proxy 127.0.0.1:11434` mit `header_up Host localhost:11434`.
- firewalld: Port `8443/tcp` per Rich Rule nur aus den beiden Heimnetzen. Die Fedora-Standardfreigabe für hohe Ports entfernen, ebenso alle Dienste außer `ssh`. Gesamtbild: [04-haertung.md](04-haertung.md).
- SELinux: Caddy darf nur `http_port_t`-Ports öffnen. 8443 gehört dazu, HTTP/3 über UDP nicht.
- Clients brauchen das Caddy-Stammzertifikat (`/var/lib/caddy/.local/share/caddy/pki/authorities/local/root.crt`) in `/etc/pki/ca-trust/source/anchors/`, danach `update-ca-trust`.

## Fallstricke

- Am zweiten Standort löst der Kurzname des LLM-Servers nicht auf. `agent.py` prüft das mit `socket.getaddrinfo` und nimmt dann die IP. Sie muss im Caddy-Zertifikat stehen, sonst scheitert die TLS-Prüfung.
- SSH über die Standorte hinweg: `HostName <IP>` plus `HostKeyAlias <name>` in `~/.ssh/config`, damit der Host-Key unter dem Namen gefunden wird.
- Erste Anfrage nach dem Boot des LLM-Servers dauert ca. 45 bis 65 s (Modell wird von SATA-SSD geladen).
