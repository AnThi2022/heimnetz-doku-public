# 01 – Architektur

Alle Diagramme sind Mermaid. Adressen und Namen sind Platzhalter (siehe [README](../README.md#platzhalter)).

## 1. Standorte und Netze

Die beiden FritzBoxen sind miteinander verbunden und routen zwischen den Netzen. Broadcasts gehen nicht über diese Verbindung.

```mermaid
flowchart LR
    subgraph A["Standort A (NETZ_A)"]
        FB1["FritzBox<br/>ROUTER_A_IP"]
        LLM["llm<br/>GPU-Server, Ollama"]
        SA["server-a<br/>Server, Agent"]
        FB1 --- LLM
        FB1 --- SA
    end
    subgraph B["Standort B (NETZ_B)"]
        FB2["FritzBox<br/>ROUTER_B_IP"]
        PL["Powerline-Adapter"]
        SB["server-b<br/>Agent"]
        FB2 --- PL --- SB
    end
    NB["notebook<br/>WLAN, mobil"]
    subgraph NET["Internet"]
        FO["forum<br/>Cloud-Server"]
    end
    FB1 <==>|"Verbindung der FritzBoxen<br/>Routing zwischen den Netzen"| FB2
    NB -. "WLAN je nach Standort" .- FB1
    NB -. "WLAN je nach Standort" .- FB2
    FB1 --- NET
    FB2 --- NET
```

## 2. Rechner einschalten über die FritzBoxen

`wol` sendet einen Broadcast und wirkt nur im eigenen Netz. `wake` beauftragt per TR-064 die FritzBox am Standort des Zielrechners. Sie sendet das Magic Packet in ihr eigenes LAN.

```mermaid
sequenceDiagram
    autonumber
    participant U as Nutzer an Standort A oder B
    participant W as ~/bin/wake
    participant FB as FritzBox des Zielstandorts
    participant Z as Zielrechner (aus)
    U->>W: wake server-b
    W->>W: Name → MAC und Router,<br/>Zugangsdaten aus ~/.config/fritz-wake.conf
    W->>FB: SOAP X_AVM-DE_WakeOnLANByMACAddress<br/>HTTP :49000, curl --anyauth
    FB-->>W: HTTP 200
    FB->>Z: Magic Packet im eigenen LAN
    Z->>Z: BIOS-WoL → Bootet (30 bis 50 s)
    U->>Z: ssh server-b uptime -p
```

## 3. Agent und LLM

Ollama hört auf dem LLM-Server nur auf `127.0.0.1`. Von außen geht es nur über Caddy mit TLS, und die Firewall lässt den Port nur aus den beiden Heimnetzen zu.

```mermaid
flowchart LR
    subgraph CL["Agent-Rechner"]
        AA["server-a<br/>agent.py<br/>mit Forum-Werkzeugen"]
        AB["server-b<br/>agent.py<br/>ohne Forum-Werkzeuge"]
    end
    subgraph L["llm"]
        FW["firewalld<br/>nur ssh, dazu 8443/tcp nur aus NETZ_A und NETZ_B"]
        CAD["Caddy :8443<br/>tls internal"]
        OLL["Ollama<br/>127.0.0.1:11434"]
        GPU["GPU"]
        FW --> CAD --> OLL --> GPU
    end
    AA -- "HTTPS https://llm:8443/api/chat" --> FW
    AB -- "HTTPS https://LLM_IP:8443/api/chat<br/>(Name löst an Standort B nicht auf)" --> FW
    subgraph TOOLS["Werkzeuge des Agenten"]
        HC["host_check<br/>lesend, ohne Rückfrage"]
        HCMD["host_command<br/>mit Rückfrage, Sperrmuster"]
        WK["wake_host<br/>über ~/bin/wake"]
        FO["forum_check / forum_log / forum_run<br/>nur wo die Pipeline liegt"]
    end
    AA --> TOOLS
    AB --> TOOLS
    HC -- SSH --> HOSTS["Rechner im Heimnetz<br/>und Forum-Server"]
    HCMD -- SSH --> HOSTS
    WK -- "TR-064" --> FBS["FritzBoxen"]
```
## 4. Angriffsfläche nach der Härtung

Auf allen Rechnern lauscht von außen nur sshd. Auf dem LLM-Server kommt Caddy auf 8443 dazu. Details und Prüfbefehle: [04-haertung.md](04-haertung.md).

```mermaid
flowchart LR
    subgraph NETZE["NETZ_A und NETZ_B"]
        CL["Clients<br/>notebook, server-a, server-b, Agent"]
    end
    subgraph H["gleiche Härtung auf allen Rechnern"]
        FWH["firewalld<br/>nur Dienst ssh"]
        SSH["sshd :22<br/>nur Schlüssel, ein Benutzer,<br/>MaxAuthTries 3"]
        FWH --> SSH
    end
    subgraph N["nur llm"]
        FWN["Rich Rules 8443/tcp<br/>nur aus NETZ_A und NETZ_B"]
        CAD["Caddy :8443 (tls internal)"]
        OLL["Ollama 127.0.0.1:11434"]
        FWN --> CAD --> OLL
    end
    CL -- "22/tcp" --> FWH
    CL -- "8443/tcp" --> FWN
    subgraph AUS["abgeschaltet"]
        X1["Avahi / mDNS, LLMNR"]
        X2["cups"]
        X3["IPv6, DHCPv6-Client"]
        X4["Samba-Client, Portbereich 1025-65535"]
    end
```
