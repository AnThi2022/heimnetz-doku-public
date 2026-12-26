# 04 – Härtung der Rechner

Muster für Fedora-Rechner im Heimnetz, auf denen von außen nur SSH erreichbar sein soll. Der LLM-Server bekommt zusätzlich den HTTPS-Port des Gateways, begrenzt auf die eigenen Netze. Namen und Adressen sind Platzhalter (siehe [README](../README.md#platzhalter)).
Skizze: [01-architektur.md, Abschnitt 4](01-architektur.md#4-angriffsfläche-nach-der-härtung).

## Soll-Zustand

| Bereich | Einstellung | Umsetzung |
|---|---|---|
| SSH | nur Schlüssel, Root nur per Schlüssel, nur ein Benutzer, `MaxAuthTries 3`, `X11Forwarding no`, `PrintLastLog no` | Drop-in-Datei in `/etc/ssh/sshd_config.d/`. Bei sshd gilt der erste Wert, die Datei muss also vor `50-redhat.conf` einsortiert sein |
| Firewall | nur Dienst `ssh` | firewalld in der Standardzone. Entfernen: Portbereich `1025-65535`, `samba-client`, `dhcpv6-client`, `mdns` und alles, was nicht gebraucht wird |
| LLM-Server | zusätzlich `8443/tcp` | Rich Rules nur aus `NETZ_A` und `NETZ_B` |
| mDNS | Avahi maskiert | `systemctl mask avahi-daemon.service avahi-daemon.socket` |
| LLMNR und mDNS im Resolver | aus | `/etc/systemd/resolved.conf.d/90-haertung.conf` mit `LLMNR=no` und `MulticastDNS=no` |
| Drucken | cups aus | `cups.socket`, `cups.service`, `cups.path` deaktivieren |
| IPv6 | aus | `ipv6.method disabled` im NetworkManager-Profil |
| Updates | automatisch, ohne Neustart | `dnf5-plugin-automatic`, `dnf5-automatic.timer`, Drop-in `/etc/dnf/automatic.conf.d/90-<rechner>.conf` mit `apply_updates = yes` und `reboot = never` |
| SELinux | Enforcing | unverändert lassen |

## Fallstricke

- **DHCPv6:** Mit `ipv6.method auto` startet NetworkManager einen DHCPv6-Client, der auf 546/udp lauscht, auch wenn die Adressen per Router Advertisement kommen. Die Firewall blockt den Port, er bleibt aber in `ss` sichtbar. Einen Schalter nur für DHCPv6 gibt es nicht. Wer „nur 22 lauscht“ als Ziel hat, schaltet IPv6 im Profil ab.
- **`ipv6.method disabled`:** NetworkManager lehnt das ab, solange `ipv6.dns-search` gesetzt ist. Vorher leeren: `nmcli con mod "<Profil>" ipv6.dns-search "" ipv6.method disabled`.
- **Flüchtiges Profil:** Gibt es für die Kabelverbindung nur ein automatisch erzeugtes Profil unter `/run/NetworkManager/system-connections/`, speichert `nmcli con mod` es beim ersten Ändern nach `/etc`. Danach die Einstellung `802-3-ethernet.wake-on-lan magic` im gespeicherten Profil prüfen.
- **Portfreigabe ohne Dienst:** Eine Freigabe wie `3389/tcp` ist wirkungslos, wenn kein Dienst lauscht, vergrößert aber die Angriffsfläche. Zusammen mit dem Dienst entfernen oder deaktivieren.
- **Automatische Updates:** Kernel- und Treiber-Updates wirken erst nach einem Neustart. Auf dem LLM-Server den Neustart bewusst auslösen, wenn kein Job läuft.
- **Fremde Drop-ins:** Neben den eigenen Dateien in `sshd_config.d` können weitere liegen. Maßgeblich ist der wirksame Wert aus `sshd -T`.

## Prüfen

```bash
# Lauschende Ports: nur 22, auf dem LLM-Server zusätzlich 8443
sudo ss -tulpn | grep -v '127\.0\.0\.\|\[::1\]\|127.0.0.53%lo'
sudo firewall-cmd --zone=$(sudo firewall-cmd --get-default-zone) --list-all
# sshd, wirksame Werte
sudo sshd -T | grep -Ei '^(passwordauthentication|permitrootlogin|x11forwarding|printlastlog|maxauthtries|allowusers) '
# Login ohne Schlüssel muss scheitern
ssh -o PubkeyAuthentication=no -o BatchMode=yes <host> true
# Dienste, Resolver, IPv6
systemctl is-active avahi-daemon cups.socket dnf5-automatic.timer
resolvectl status | grep -i protocols
nmcli -g ipv6.method con show "<Profil>"
```

Nach der Härtung einen Neustart machen und alles noch einmal prüfen. Danach Wake-on-LAN testen ([02-wake.md](02-wake.md)), weil sich dabei das Netzwerkprofil geändert haben kann.

## Rückwege

| Änderung | Rückweg |
|---|---|
| Firewall | `firewall-cmd --permanent --zone=<zone> --add-service=<dienst>`, `firewall-cmd --reload`. Vorher die Zonendatei sichern |
| sshd | Drop-in ändern, `sshd -t`, `systemctl reload sshd` |
| Avahi | `systemctl unmask avahi-daemon.service avahi-daemon.socket` |
| LLMNR | Drop-in löschen, `systemctl restart systemd-resolved` |
| cups | `systemctl enable --now cups.socket` |
| IPv6 | `nmcli con mod "<Profil>" ipv6.method auto` |
| Updates | `systemctl disable --now dnf5-automatic.timer` |
