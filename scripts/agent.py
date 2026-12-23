#!/usr/bin/env python3
"""Agent für Rechnerwartung und Forum-Auswertung. Läuft auf server-a oder server-b, LLM auf llm.
Der lokale Rechner wird am Rechnernamen erkannt. Die Forum-Werkzeuge gibt es nur,
wenn ~/forum-analyse lokal vorhanden ist (server-a).

Aufruf:  python3 agent.py                  interaktiv (Standardmodell)
         python3 agent.py "Aufgabe"         einmalig (Standardmodell)
         python3 agent.py qwen4              interaktiv, Modell qwen4 auf llm
         python3 agent.py qwen4 "Aufgabe"   einmalig, Modell qwen4 auf llm
Das erste Argument gilt als Modellname, wenn es wie ein Modell-Tag aussieht
und in der Ollama-Modellliste auf llm vorkommt (qwen*, gemma*, llama* ...).
Sonst wird es wie bisher als Aufgabe behandelt.
Umgebung: MODEL (Standard qwen4), OLLAMA_URL (Standard https://llm:8443,
          ohne Namensauflösung https://LLM_IP:8443),
          NUM_CTX (Standard 196608), THINK=0|1 (Standard: nicht mitsenden).
Alles, was etwas ändert, fragt vorher nach. Es werden nur Token-Zähler geloggt.
"""
import json, os, re, shlex, socket, subprocess, sys, time
import requests

def _default_url():
    # Am anderen Standort löst der Kurzname llm nicht auf, dann direkt die IP (steht im Caddy-Zertifikat).
    try:
        socket.getaddrinfo("llm", 8443)
        return "https://llm:8443"
    except OSError:
        return "https://LLM_IP:8443"
URL = os.environ.get("OLLAMA_URL") or _default_url()
MODEL = os.environ.get("MODEL", "qwen4")
NUM_CTX = int(os.environ.get("NUM_CTX", "196608"))
KEEP_ALIVE = "30m"

# Farben nur bei Terminalausgabe; NO_COLOR=1 schaltet sie ab.
_COLOR = "NO_COLOR" not in os.environ


def _c(code, stream):
    return f"\033[{code}m" if _COLOR and stream.isatty() else ""


def grau(text):
    return f"{_c('90', sys.stderr)}{text}{_c('0', sys.stderr)}"
MAX_STEPS = 15
MAX_OUT = 6000
BASE = os.path.dirname(os.path.abspath(__file__))
USAGE_LOG = os.path.join(BASE, "usage.log")

LOCAL = socket.gethostname().split(".")[0]
HOSTS = {"notebook": "notebook", "llm": "llm", "server-a": "server-a", "server-b": "server-b", "forum": "forum"}
if LOCAL in HOSTS:
    HOSTS[LOCAL] = None  # None = lokal
# Wecken über die FritzBox des jeweiligen Standorts (~/bin/wake), geht standortübergreifend.
MACS = {"llm": "aa:bb:cc:00:00:02", "server-a": "aa:bb:cc:00:00:01", "server-b": "aa:bb:cc:00:00:03"}
WAKE = os.path.expanduser("~/bin/wake")
FORUM = os.path.isdir(os.path.expanduser("~/forum-analyse"))

# Nur lesende, fest vorgegebene Prüfungen (laufen ohne Rückfrage).
CHECKS = {
    "uptime": "uptime -p; uptime",
    "disk": "df -h -x tmpfs -x devtmpfs -x efivarfs",
    "memory": "free -h",
    "failed_units": "systemctl --failed --no-legend --no-pager",
    "updates": "(dnf check-update -q --refresh 2>&1 || apt list --upgradable 2>/dev/null) | head -40",
    "journal_errors": "journalctl -p err -b --no-pager -n 30",
    "python_processes": "ps -C python3 -o pid,etime,args=",
    "load": "cat /proc/loadavg; ps -eo pcpu,pmem,comm --sort=-pcpu | head -8",
    "gpu": "nvidia-smi --query-gpu=memory.used,memory.total,utilization.gpu,temperature.gpu --format=csv",
    "ollama_models": "ollama ps; ollama list",
}

# Muster, die auch mit Bestätigung nie ausgeführt werden.
BLOCKED = [
    r"nvme", r"mkfs", r"wipefs", r"\bdd\b", r"\bfdisk\b", r"\bparted\b", r"\bsfdisk\b",
    r"rm\s+-\w*r\w*\s+/(\s|$)", r"OLLAMA_KEEP_ALIVE", r"\bmount\b",
]

TOOLS = [
    {"type": "function", "function": {
        "name": "host_check",
        "description": "Lesende Systemprüfung auf einem Rechner (ohne Rückfrage). hosts: " + ", ".join(HOSTS) + ". checks: " + ", ".join(CHECKS),
        "parameters": {"type": "object", "properties": {
            "host": {"type": "string", "enum": list(HOSTS)},
            "check": {"type": "string", "enum": list(CHECKS)}},
            "required": ["host", "check"]}}},
    {"type": "function", "function": {
        "name": "host_command",
        "description": "Beliebigen Shell-Befehl auf einem Rechner ausführen. Der Nutzer wird vorher gefragt. Nur nutzen, wenn host_check nicht reicht. Auf forum nur lesen.",
        "parameters": {"type": "object", "properties": {
            "host": {"type": "string", "enum": list(HOSTS)},
            "command": {"type": "string"}},
            "required": ["host", "command"]}}},
    {"type": "function", "function": {
        "name": "wake_host",
        "description": "Rechner per Wake-on-LAN über die FritzBox seines Standorts starten (" + ", ".join(MACS) + "). Prüft vorher per SSH, ob er schon läuft.",
        "parameters": {"type": "object", "properties": {
            "host": {"type": "string", "enum": list(MACS)}}, "required": ["host"]}}},
    {"type": "function", "function": {
        "name": "forum_check",
        "description": "Technische Prüfung der Forum-Auswertung ohne Inhalte: Zähler, Längen, Verteilungen (check.py im Ordner forum-analyse).",
        "parameters": {"type": "object", "properties": {}}}},
    {"type": "function", "function": {
        "name": "forum_log",
        "description": "Letzte Zeilen eines Logs der Forum-Pipeline. dir: forum-analyse oder forum-zwei. log: Dateiname, z. B. full.log.",
        "parameters": {"type": "object", "properties": {
            "dir": {"type": "string", "enum": ["forum-analyse", "forum-zwei"]},
            "log": {"type": "string"},
            "lines": {"type": "integer"}},
            "required": ["dir", "log"]}}},
    {"type": "function", "function": {
        "name": "forum_run",
        "description": "analyze.py im Hintergrund starten (Nutzer wird vorher gefragt). stage: topics, forums, years, report, all. limit: optional, für Testläufe.",
        "parameters": {"type": "object", "properties": {
            "dir": {"type": "string", "enum": ["forum-analyse", "forum-zwei"]},
            "stage": {"type": "string", "enum": ["topics", "forums", "years", "report", "all"]},
            "limit": {"type": "integer"}},
            "required": ["dir", "stage"]}}},
]


if not FORUM:
    TOOLS = [t for t in TOOLS if not t["function"]["name"].startswith("forum_")]
def run(cmd, timeout=60):
    try:
        p = subprocess.run(cmd, shell=isinstance(cmd, str), capture_output=True, text=True,
                           timeout=timeout, stdin=subprocess.DEVNULL)
        out = (p.stdout + p.stderr).strip()
        return f"[exit {p.returncode}]\n{out}"
    except subprocess.TimeoutExpired:
        return f"[Zeitüberschreitung nach {timeout} s]"


def on_host(host, command, timeout=60):
    if host not in HOSTS:
        return f"Unbekannter Rechner: {host}"
    if HOSTS[host] is None:
        return run(command, timeout)
    return run(["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=5", HOSTS[host], command], timeout)


def confirm(text):
    ans = input(f"\n  ? {text}\n  Ausführen? [j/N] ").strip().lower()
    return ans in ("j", "ja", "y", "yes")


def tool_host_check(host, check):
    if check not in CHECKS:
        return f"Unbekannte Prüfung: {check}"
    return on_host(host, CHECKS[check], 90)


def tool_host_command(host, command):
    for pat in BLOCKED:
        if re.search(pat, command):
            return f"GESPERRT (Muster {pat}). Der Befehl wird nicht ausgeführt."
    if host == "forum" and re.search(r"\b(rm|mv|cp|tee|sed -i|systemctl (restart|stop|start)|apt|dpkg|reboot|poweroff|shutdown|INSERT|UPDATE|DELETE|DROP)\b", command, re.I):
        return "GESPERRT: Auf forum wird nur gelesen."
    if not confirm(f"[{host}] {command}"):
        return "Vom Nutzer abgelehnt."
    return on_host(host, command, 300)


def tool_wake_host(host):
    chk = on_host(host, "uptime -p", 8)
    if "[exit 0]" in chk:
        return f"{host} läuft bereits: {chk}"
    if not confirm(f"{host} per Wake-on-LAN wecken"):
        return "Vom Nutzer abgelehnt."
    return run([WAKE, host], 30) + "\nBootet in ca. 35 bis 50 s. Danach mit host_check prüfen."


def tool_forum_check():
    return run("cd ~/forum-analyse && python3 check.py", 120)


def tool_forum_log(dir, log, lines=20):
    if dir not in ("forum-analyse", "forum-zwei") or not re.fullmatch(r"[\w.\-]+", log):
        return "Ungültiger Ordner oder Dateiname."
    return run(["tail", "-n", str(min(int(lines), 60)), os.path.expanduser(f"~/{dir}/{log}")])


def tool_forum_run(dir, stage, limit=None):
    if dir not in ("forum-analyse", "forum-zwei"):
        return "Ungültiger Ordner."
    busy = run("ps -C python3 -o args=")
    if "analyze.py" in busy:
        return "Es läuft bereits ein analyze.py. Nicht doppelt starten:\n" + busy
    lim = f" --limit {int(limit)}" if limit else ""
    cmd = (f"cd ~/{dir} && OLLAMA_URL={shlex.quote(URL)} nohup python3 analyze.py {stage}{lim} "
           f">> agent_run.log 2>&1 < /dev/null &")
    if not confirm(f"Starte in ~/{dir}: analyze.py {stage}{lim} (schreibt results.db, Log: agent_run.log)"):
        return "Vom Nutzer abgelehnt."
    run(cmd, 10)
    return "Gestartet. Fortschritt mit forum_log (log=agent_run.log) und host_check python_processes prüfen."


IMPL = {"host_check": tool_host_check, "host_command": tool_host_command, "wake_host": tool_wake_host}
if FORUM:
    IMPL.update({"forum_check": tool_forum_check, "forum_log": tool_forum_log, "forum_run": tool_forum_run})
_ROLLEN = {"notebook": "Notebook", "llm": "LLM-Server an Standort A, Ollama",
           "server-a": "Server an Standort A, Forum-Pipeline", "server-b": "Rechner an Standort B",
           "forum": "Forum-Server, nur lesen"}
RECHNER = ", ".join(f"{h} ({_ROLLEN[h]}{', dort läufst du' if HOSTS[h] is None else ''})" for h in HOSTS)
FORUM_HINWEIS = "" if FORUM else "\n- Hier gibt es keine Forum-Werkzeuge. Die Forum-Auswertung liegt auf server-a und llm."

SYSTEM = f"""Du bist ein Wartungs- und Auswertungsagent im Heimnetz. Antworte auf Deutsch, knapp und konkret.
Rechner: {RECHNER}.
Regeln:
- Erst mit host_check prüfen, host_command nur wenn nötig. Nenne Zahlen und Befehle, rate nichts.
- Fremde Platten auf llm nie anfassen. OLLAMA_KEEP_ALIVE nicht ändern. llm nicht neu starten, wenn dort ein Job läuft.
- Forumsinhalte nicht ausgeben, nur Zähler, Laufzeiten und Fehler melden.
- Wenn ein Werkzeug scheitert, sag das offen und erfinde keine Ergebnisse.{FORUM_HINWEIS}
Heute ist {time.strftime('%d.%m.%Y')}."""

total_in = total_out = 0


def chat(messages):
    global total_in, total_out
    body = {"model": MODEL, "messages": messages, "tools": TOOLS, "stream": False,
            "keep_alive": KEEP_ALIVE, "options": {"num_ctx": NUM_CTX}}
    if os.environ.get("THINK") in ("0", "1"):
        body["think"] = os.environ["THINK"] == "1"
    r = requests.post(f"{URL}/api/chat", json=body, timeout=600)
    r.raise_for_status()
    r = r.json()
    pin, pout = r.get("prompt_eval_count", 0), r.get("eval_count", 0)
    total_in += pin
    total_out += pout
    secs = r.get("total_duration", 0) / 1e9
    print(grau(f"  [Tokens] {pin} ein / {pout} aus | gesamt {total_in} / {total_out} | "
               f"Kontext {pin + pout}/{NUM_CTX} | {secs:.1f} s"), file=sys.stderr)
    with open(USAGE_LOG, "a") as f:
        f.write(json.dumps({"t": time.strftime("%F %T"), "model": MODEL, "in": pin, "out": pout, "s": round(secs, 1)}) + "\n")
    return r["message"]


def agent(task, history):
    history.append({"role": "user", "content": task})
    for _ in range(MAX_STEPS):
        msg = chat(history)
        history.append(msg)
        calls = msg.get("tool_calls") or []
        if not calls:
            return msg.get("content", "")
        for c in calls:
            name, args = c["function"]["name"], c["function"].get("arguments") or {}
            if isinstance(args, str):
                args = json.loads(args)
            print(grau(f"  > {name} {json.dumps(args, ensure_ascii=False)}"), file=sys.stderr)
            fn = IMPL.get(name)
            try:
                out = fn(**args) if fn else f"Unbekanntes Werkzeug: {name}"
            except Exception as e:
                out = f"Fehler: {type(e).__name__}: {e}"
            if len(out) > MAX_OUT:
                out = out[:MAX_OUT] + f"\n[gekürzt, {len(out)} Zeichen]"
            history.append({"role": "tool", "tool_name": name, "content": out})
    return f"Abbruch nach {MAX_STEPS} Schritten ohne Ergebnis."


MODEL_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]*$")


def known_models():
    try:
        r = requests.get(f"{URL}/api/tags", timeout=10)
        return [m["name"] for m in r.json().get("models", [])]
    except Exception:
        return None


def main():
    global MODEL
    args = sys.argv[1:]
    if args and MODEL_RE.match(args[0]):
        candidate = args[0]
        ks = known_models()
        if ks and any(k == candidate or k == candidate + ":latest" for k in ks):
            MODEL = candidate
            args = args[1:]
        elif ks:
            print(f"Warnung: '{candidate}' nicht in der Ollama-Modellliste "
                  f"({', '.join(sorted(ks))}) - behandle es als Aufgabe.", file=sys.stderr)
    history = [{"role": "system", "content": SYSTEM}]
    if args:
        print(agent(" ".join(args), history))
        return
    print(f"Agent ({MODEL} @ {URL}). Beenden mit Strg-D oder 'exit'.")
    while True:
        try:
            gruen, reset = _c("32", sys.stdout), _c("0", sys.stdout)
            # \001/\002 markieren Steuerzeichen für readline (korrekte Zeilenlänge)
            task = input(f"\n\001{gruen}\002> " if gruen else "\n> ").strip()
            sys.stdout.write(reset)
        except EOFError:
            sys.stdout.write(_c("0", sys.stdout))
            break
        if task in ("exit", "quit"):
            break
        if task:
            try:
                print(agent(task, history))
            except requests.RequestException as e:
                print(f"LLM nicht erreichbar: {e}")


if __name__ == "__main__":
    main()
