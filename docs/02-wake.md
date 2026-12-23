# 02 – Wake-on-LAN über FritzBox TR-064

Skizze: [01-architektur.md, Abschnitt 2](01-architektur.md#2-rechner-einschalten-über-die-fritzboxen).

## Voraussetzungen am Zielrechner

| Ebene | Einstellung | Prüfen |
|---|---|---|
| BIOS | Wake on LAN an. Stromsparmodus im Aus-Zustand aus (bei Fujitsu ESPRIMO z. B. „Low Power Soft Off“) | LAN-LED leuchtet am ausgeschalteten Rechner |
| NetworkManager | `802-3-ethernet.wake-on-lan magic` im Kabelprofil | `nmcli -f 802-3-ethernet.wake-on-lan con show "<Profil>"` |
| Treiber | `Wake-on: g` | `sudo ethtool <iface> \| grep Wake-on` |
| Kabel | WoL geht nur über LAN, nicht über WLAN | |

Steht das Profil auf `default`, ändert NetworkManager nichts, und der Treiber entscheidet selbst. Bei `r8169` bleibt WoL dann aus. Deshalb ausdrücklich `magic` setzen:

```bash
nmcli con mod "<Profil>" 802-3-ethernet.wake-on-lan magic
```

Hinter einem Powerline-Adapter funktioniert es, solange die Netzwerkkarte im Aus-Zustand Strom hat.

## Im selben Netz: `wol`

`wol <MAC>` sendet einen Broadcast. Router leiten ihn nicht weiter, auch nicht die Verbindung zweier FritzBoxen. Ein „directed broadcast“ auf die Broadcast-Adresse des anderen Netzes hat ebenfalls nicht funktioniert.

## Standortübergreifend: `wake`

```bash
wake server-a
wake server-b
wake <MAC> [Router-IP]
```

[`scripts/wake`](../scripts/wake) ruft die TR-064-Aktion `X_AVM-DE_WakeOnLANByMACAddress` im Dienst `urn:dslforum-org:service:Hosts:1` auf (`http://<router>:49000/upnp/control/hosts`). Die FritzBox am Zielstandort sendet das Magic Packet in ihr LAN. Das klappt für Geräte, die die FritzBox kennt.

### Einrichtung

1. In jeder FritzBox einen Benutzer mit dem Recht „FRITZ!Box Einstellungen“ anlegen.
2. Heimnetz → Netzwerk → Netzwerkeinstellungen: „Zugriff für Anwendungen zulassen“ (TR-064) einschalten.
3. Im Skript Namen, MACs und Router-IPs eintragen, nach `~/bin/wake` kopieren (755).
4. [`config/fritz-wake.conf.example`](../config/fritz-wake.conf.example) nach `~/.config/fritz-wake.conf` (600) kopieren und ausfüllen.

### Test ohne Weckruf

```bash
curl -s --anyauth -u "$FRITZ_USER" \
  -H 'Content-Type: text/xml; charset="utf-8"' \
  -H 'SOAPACTION: "urn:dslforum-org:service:Hosts:1#GetHostNumberOfEntries"' \
  --data-binary '<?xml version="1.0" encoding="utf-8"?><s:Envelope xmlns:s="http://schemas.xmlsoap.org/soap/envelope/" s:encodingStyle="http://schemas.xmlsoap.org/soap/encoding/"><s:Body><u:GetHostNumberOfEntries xmlns:u="urn:dslforum-org:service:Hosts:1"/></s:Body></s:Envelope>' \
  http://ROUTER_A_IP:49000/upnp/control/hosts
```

Antwort mit `<NewHostNumberOfEntries>` heißt: Anmeldung und Erreichbarkeit stimmen.

### Fallstricke

- **`curl --digest` geht nicht.** curl schickt dann erst eine Anfrage ohne Inhalt. Die FritzBox antwortet darauf mit HTTP 500 „XML error“ (UPnPError 502) statt 401, und die Anmeldung kommt nie zustande. Mit `--anyauth` funktioniert es.
- Zugangsdaten per `curl -K -` über stdin übergeben, dann stehen sie nicht in der Prozessliste.
