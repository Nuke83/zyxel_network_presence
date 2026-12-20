# WLAN-Anwesenheit in Home Assistant

## Einrichtung

Die Home-Assistant-Integration liest einen oder mehrere Zyxel NWA50AX Pro
im Standalone-Betrieb lokal ohne Nebula Cloud aus.
Das Referenzgerät verwendet Firmware V7.12(1).
Die Integration soll ein eigenes Konto mit Leserechten verwenden, sofern
die Firmware damit den Abruf der Geräteliste erlaubt.
Falls kein Zugriff mit geringeren Berechtigungen möglich ist, darf die
Integration das Administratorkonto verwenden. Sie liest ausschließlich
Daten aus und verändert keine Einstellungen des Access Points.
Sie lässt sich über HACS oder manuell installieren und über die Oberfläche ohne YAML einrichten.

Alle Access Points werden gemeinsam in einer Integration verwaltet.
Für jeden Access Point lassen sich Name, IP-Adresse oder Hostname,
Benutzername, Passwort und Aktivierungsstatus separat einstellen.
Access Points können jederzeit hinzugefügt, bearbeitet oder entfernt
werden. Die Konfiguration der überwachten Geräte und Gruppen bleibt erhalten.

Die Integration nutzt die lokale HTTPS-Schnittstelle der Weboberfläche.
Die Zertifikatsprüfung ist standardmäßig aktiv und lässt sich bei der
Einrichtung und später für jeden Access Point separat deaktivieren.
Dann akzeptiert die Integration auch selbstsignierte, abgelaufene oder
nicht zum Hostnamen passende Zertifikate. HTTPS bleibt aktiv. Die Oberfläche
weist darauf hin, dass die Identität der Gegenstelle ungeprüft bleibt.
Bei einem Zertifikatsfehler gibt es keinen automatischen Wechsel in diesen
Modus. Die gewählte Einstellung gilt für Verbindungstest, Anmeldung und
alle weiteren Abfragen.

Vor dem Speichern eines neuen Access Points prüft die Integration
Verbindung, Anmeldung und Auslesen der Geräteliste. Sie speichert den
Eintrag nur bei erfolgreicher Prüfung. Eine gültige leere Liste genügt.
Bei einem Fehler zeigt Home Assistant an, welcher Schritt gescheitert ist.

Beim Hinzufügen prüft die Integration, ob der Access Point bereits
eingerichtet ist, und verhindert doppelte Einträge. Wenn verfügbar,
verwendet sie dafür eine eindeutige Gerätekennung oder die MAC-Adresse
des Access Points. So erkennt sie dasselbe Gerät auch dann, wenn es
einmal per IP-Adresse und einmal per Hostname angegeben wird.

Änderungen an IP-Adresse, Hostname, Benutzername oder Passwort werden
vor dem Speichern auf dieselbe Weise geprüft. Schlägt die Prüfung fehl,
bleiben die bisherigen Einstellungen erhalten. Umbenennen und Deaktivieren
sind auch ohne Verbindung zum Access Point möglich.

Vor dem Löschen prüft die Integration alle Einschluss- und Ausschlussregeln
der Gruppen. Solange eine Regel den Access Point verwendet, zeigt Home
Assistant die betroffenen Gruppen an und sperrt das Löschen. Erst wenn
alle Verweise entfernt oder geändert wurden, lässt sich der Access Point
löschen.

Mit „Access Point ersetzen“ lässt sich die Hardware eines bestehenden
Eintrags austauschen. Name, Priorität, Gruppenzuordnungen, Filter und
Sensoren bleiben erhalten, sodass bestehende Automationen weiterlaufen.
Vor der Übernahme prüft die Integration die Verbindung, die Anmeldung,
das Auslesen der Geräteliste und mögliche Doppeleinträge. Schlägt eine
Prüfung fehl, bleibt der bisherige Eintrag unverändert.

Die folgenden Abfrage- und Statusregeln gelten nur für aktivierte Access
Points. Deaktivierte Access Points werden weder abgefragt noch als Ausfall
gewertet. Ist kein Access Point aktiviert, melden alle Geräte-Tracker,
Gruppenanwesenheitssensoren und Gruppenzähler `unavailable`.

## Diagnose je Access Point

Jeder Access Point erhält einen eigenen binären Verbindungssensor.
Weitere Sensoren zeigen den Zeitpunkt der letzten erfolgreichen Abfrage,
die Anzahl der verbundenen Geräte, die Abfragedauer und den letzten
Fehler an. Diese Werte stehen für Automationen zur Verfügung.

Der Verbindungssensor meldet `on`, wenn die Geräteliste erfolgreich
abgerufen und ausgewertet wurde. Auch eine gültige leere Liste ergibt
`on` und einen Gerätezähler von 0. Scheitert der Abruf oder die Auswertung,
meldet der Verbindungssensor `off`. Für die Anwesenheitserkennung zählt
dies wie ein unerreichbarer Access Point. Bei abgelehnter Anmeldung
zeigt der Fehlersensor „Anmeldung fehlgeschlagen“.

Lehnt ein Access Point die Zugangsdaten ausdrücklich ab, pausiert die
Integration weitere automatische Anmeldeversuche nur für diesen Access
Point. Home Assistant fordert zur erneuten Anmeldung auf. Bis diese
gelingt, bleibt sein Verbindungssensor auf `off`. Die übrigen Access
Points werden weiter abgefragt. Bei Netzwerkfehlern wiederholt die
Integration die Abfrage automatisch im eingestellten Intervall.

## Geräteverwaltung in Home Assistant

Jeder konfigurierte Access Point erhält eine Geräteseite mit Verbindung,
Geräteanzahl, letzter erfolgreicher Abfrage, Abfragedauer und letztem Fehler.
Soweit verfügbar zeigt die Seite Hersteller, Modell, Firmwareversion,
Seriennummer, MAC-Adresse und einen Link zur Weboberfläche des Access Points.
Jede Gruppe erhält ein virtuelles Gerät mit Gruppenanwesenheit und Geräteanzahl.
Für das gesamte Netzwerk legt die Integration kein zusätzliches Gerät an.

Jeder ausdrücklich eingerichtete Geräte-Tracker erhält eine Geräteseite,
auch wenn sein Filter mehrere WLAN-Geräte erfassen kann. Ist die Zuordnung
über die MAC-Adresse eindeutig, soll die Integration nach Möglichkeit ein
bereits vorhandenes Gerät einer anderen Integration mitverwenden.
Die automatische Erkennung allein erzeugt keinen Geräteeintrag.
Home Assistant Core 2026.12.3 verwaltet Geräte pro Konfigurationseintrag.
Bei gleicher MAC-Adresse bleiben daher die Geräteeinträge unterschiedlicher
Integrationen getrennt.

Tracker teilen sich eine Geräteseite untereinander oder mit anderen
Integrationen nur dann über die MAC-Adresse, wenn der Filter zwingend
eine einzelne vollständige MAC-Adresse verlangt. Zusätzliche Bedingungen
für IP-Adresse oder SSID sind zulässig, solange die MAC-Adresse Pflicht bleibt.
MAC oder IP, reine IP- oder SSID-Filter und MAC-Präfixe erhalten jeweils
eine eigene Geräteseite, selbst wenn aktuell nur ein Gerät passt.
Mehrere Tracker mit derselben zwingend erforderlichen MAC-Adresse teilen
sich eine Geräteseite. Ihre Entitätsnamen enthalten den jeweiligen Trackernamen.

Beim Wechsel des Access Points bleibt die Gerätezuordnung unverändert.
Der aktuelle Access Point erscheint als Sensorwert und ist kein festes
übergeordnetes Gerät. Ändert sich die konfigurierte MAC-Adresse, prüft
die Integration die Zuordnung erneut und löst bei Bedarf die bisherige
Verknüpfung. Entitäten und Automationen bleiben dabei erhalten.

Zum Gerät gehören der `device_tracker` und sechs eigenständige Sensoren
für IP-Adresse, MAC-Adresse, Hostname, verbundenen Access Point, SSID
und den Zeitpunkt „Zuletzt gesehen“.
Alle sechs Sensoren sind standardmäßig aktiv und als Diagnoseentitäten
eingeordnet. Die Entitäten folgen der nativen Namensgebung von Home Assistant.
Die Integration bietet ihre neuen Entitätsnamen und Gerätebezeichnungen
je nach Sprache von Home Assistant auf Deutsch und Englisch an.
Signalstärke, Frequenzband und Verbindungsdauer bleiben in der bisherigen
Darstellung verfügbar und erhalten keine eigenen Sensoren.

Bei mehreren Treffern bleibt der Tracker anwesend. Jeder Sensor zeigt
den gemeinsamen Wert, sofern dieser eindeutig ist, sonst `unknown`.
Bei bestätigter Abwesenheit (`not_home`) bleiben die zuletzt bekannten
Werte für IP-Adresse, MAC-Adresse, Hostname und „Zuletzt gesehen“ auch
über Neustarts hinweg erhalten. Access Point und SSID melden `unknown`.
Bei deaktiviertem Tracker oder einem Trackerstatus von `unavailable`
melden alle sechs Sensoren `unavailable`. Gespeicherte Werte bleiben
erhalten. Bei Teilausfällen zeigt die Integration weiterhin bestätigte
Verbindungen an.

Beim Update ordnet die Integration bestehende Entitäten automatisch zu.
Entitäts-IDs, benutzerdefinierte Namen und Automationen bleiben ohne
erneute Einrichtung erhalten. Beim Löschen eines Access Points, Trackers
oder einer Gruppe entfernt die Integration die zugehörigen Entitäten und
den Geräteeintrag, sofern ihn niemand mehr verwendet. Bei geteilter Nutzung
bleiben der Geräteeintrag und die übrigen Entitäten erhalten.

## Geräte

Die Integration zeigt alle erkannten WLAN-Geräte zur Auswahl an. Auch momentan
abwesende Geräte lassen sich manuell hinzufügen. Jedes überwachte Gerät erhält
einen frei wählbaren Namen und einen eigenen `device_tracker`, der sich einem
Personenprofil zuordnen lässt.

Der Gerätefilter prüft MAC-Adresse, IP-Adresse, beide Adressen (UND) oder
mindestens eine der beiden Adressen (ODER).

Der WLAN-Name (SSID) kann allein oder als zusätzliche Bedingung für
einen Adressfilter verwendet werden. Bei einer Kombination muss dasselbe
Gerät sowohl die SSID als auch die gewählte Adressbedingung erfüllen.

Neben Einzeladressen unterstützt der Filter IP-Bereiche einschließlich
beider Grenzen (`192.168.1.50-192.168.1.100`), Subnetze in CIDR-Schreibweise
(`192.168.1.0/24`) und MAC-Präfixe (`AA:BB:CC:*:*:*`).
Eine Gruppe ist anwesend, sobald mindestens ein verbundenes Gerät den
gesamten Filter erfüllt. Sie bleibt anwesend, solange ein Treffer besteht.

In Gruppen kann der Access Point allein oder zusammen mit SSID- und
Adresskriterien als Einschluss- oder Ausschlusskriterium dienen.

Gruppen können mehrere Einschluss- und Ausschlussregeln mit denselben
Kriterien und Verknüpfungen verwenden. Ohne Einschlussregeln berücksichtigt
die Gruppe alle verbundenen WLAN-Geräte. Sind Einschlussregeln vorhanden,
muss mindestens eine davon zutreffen. In beiden Fällen darf keine
Ausschlussregel zutreffen.
Auch bei mehreren passenden Einschlussregeln zählt jede MAC-Adresse nur
einmal. Ein Ausschluss hat Vorrang und gilt für Anwesenheit, Zähler und
Trefferliste der jeweiligen Gruppe.

Jede Gruppe stellt einen Binärsensor für die Anwesenheit und einen
Sensor für die Anzahl der aktuell verbundenen, passenden Geräte bereit.
Die Liste der Treffer enthält als Sensorattribut je Gerät die MAC-Adresse
sowie IP-Adresse und Hostname, soweit verfügbar.

Für die Ausfallbewertung einer Gruppe zählen nur die aktivierten Access
Points, von denen die Gruppe abhängt. Der Ausfall im Garten beeinflusst
eine auf das Erdgeschoss beschränkte Gruppe nicht. Für eine Gruppe über
das gesamte WLAN zählen alle aktivierten Access Points.

Sind alle der Gruppe zugeordneten Access Points deaktiviert, melden
Anwesenheitssensor und Gruppenzähler `unavailable`. Das gilt auch dann,
wenn andere Access Points außerhalb der Gruppe weiterhin aktiv sind.

Ist mindestens ein für die Gruppe relevanter Access Point unerreichbar, meldet der Gruppenzähler
`unavailable`. Seine Attribute enthalten weiterhin die aktuell bestätigten
Treffer der erreichbaren Access Points. Der Anwesenheitssensor bleibt bei
mindestens einem bestätigten Treffer auf `on` und meldet sonst `unavailable`.

Antworten alle für die Gruppe relevanten Access Points, bleibt aber die Gruppenzugehörigkeit
mindestens eines Geräts wegen einer fehlenden IP-Adresse unklar, meldet
der Gruppenzähler `unknown`. Bestätigte Treffer bleiben als Attribute
sichtbar. Der Anwesenheitssensor meldet bei mindestens einem bestätigten
Treffer `on`, andernfalls `unknown`.

Melden mehrere Access Points dieselbe MAC-Adresse, zählt das Gerät
pro Gruppe nur einmal und erscheint nur einmal in der Trefferliste.
Beim Wechsel zwischen Access Points bleibt es durchgehend anwesend,
solange bei jeder Abfrage mindestens ein Treffer vorliegt. Das Attribut
für den verbundenen Access Point wird beim Wechsel aktualisiert.

Bei mehreren Meldungen derselben MAC-Adresse zeigt die Integration
den Access Point mit dem stärksten Signal (RSSI) an. Bei Gleichstand
oder fehlender Signalstärke bleibt der bisherige Access Point ausgewählt,
sofern er das Gerät weiterhin meldet.
Ist kein bisheriger Access Point bekannt oder meldet er das Gerät
nicht mehr, entscheidet bei Gleichstand oder fehlender Signalstärke
die Reihenfolge der Einrichtung. Der zuerst eingerichtete der infrage
kommenden Access Points hat Vorrang.

Für den Access-Point-Filter einer Gruppe zählt je MAC-Adresse ausschließlich
der so ausgewählte Access Point. Das gilt für Einschluss- und Ausschlussregeln.
Gleichzeitige Meldungen anderer Access Points führen daher nicht zu einer
Zuordnung zu mehreren Standorten.

Fehlt bei einem verbundenen Gerät die IP-Adresse, gilt für diesen Eintrag:

| Filter | Ergebnis |
|---|---|
| Nur MAC | Die MAC-Adresse entscheidet. |
| Nur IP | Unbekannt |
| MAC oder IP | Treffer bei passender MAC, sonst unbekannt |
| MAC und IP | Unbekannt bei passender MAC, sonst kein Treffer |

Soweit verfügbar zeigt die Integration MAC-Adresse, IP-Adresse, Hostname,
SSID, Access Point, Signalstärke, Frequenzband, letzten Sichtkontakt und
Verbindungsdauer an.

## Neue WLAN-Geräte

Bei der Ersteinrichtung speichert die Integration alle beim ersten
erfolgreichen Abruf erkannten MAC-Adressen ohne Ereignis als bekannt.
Erst danach können neu erkannte MAC-Adressen ein Ereignis auslösen.

Alle Access Points teilen sich eine Liste bekannter MAC-Adressen. Beim
ersten erfolgreichen Abruf eines später hinzugefügten Access Points
ergänzt die Integration diese Liste einmalig ohne Ereignisse um die dort
verbundenen Geräte. Alle bisherigen Einträge bleiben erhalten.

Beim Ersetzen eines Access Points bleibt die gemeinsame Liste erhalten.
Anders als beim Hinzufügen gilt die Ereignismeldung bereits für den
ersten erfolgreichen Abruf des übernommenen Ersatzgeräts. Ist sie
aktiviert, löst jede bislang unbekannte MAC-Adresse ein Ereignis aus.

Bei aktivierter Ereignismeldung löst eine erstmals erkannte MAC-Adresse
ein Ereignis in Home Assistant aus. Die Integration speichert bekannte
MAC-Adressen über Neustarts hinweg. Eine erneute Verbindung mit derselben
MAC-Adresse löst kein weiteres Entdeckungsereignis aus. Benachrichtigungen
legt der Nutzer über Home-Assistant-Automationen fest.

Das Ereignis enthält die MAC-Adresse und den Zeitpunkt der Erkennung
sowie, soweit verfügbar, IP-Adresse, Hostname, Access Point, SSID,
Signalstärke und Frequenzband.

Nutzer können einzelne MAC-Adressen nur dann manuell aus der gemeinsamen
Liste bekannter Geräte entfernen, wenn mindestens ein Access Point
aktiviert ist, die letzte Abfrage aller aktivierten Access Points
erfolgreich war und keiner davon die MAC-Adresse gemeldet hat.
Das Entfernen betrifft nur die Liste bekannter Geräte. Konfigurierte
Tracker, Gruppenzuordnungen und bestehende Automationen bleiben erhalten.
Bei erneuter Erkennung gilt die entfernte MAC-Adresse wieder als neu.

## Status und Automationen

Geräte-Tracker und Gruppen lassen sich einzeln deaktivieren, ohne ihre
Konfiguration zu löschen. Während der Pause melden der betroffene Tracker
oder beide Sensoren der betroffenen Gruppe `unavailable`. Die automatische
Geräteerkennung läuft weiter. Beim erneuten Aktivieren wird der Status
sofort aktualisiert.

Aktive Gruppen wenden ihren Filter auf alle verbundenen WLAN-Geräte an.
Ein passendes Gerät zählt auch dann zur Gruppe, wenn sein individueller
Tracker deaktiviert ist oder kein individueller Tracker eingerichtet wurde.

Das Abfrageintervall beträgt standardmäßig 15 Sekunden und lässt sich
in der Home-Assistant-Oberfläche ohne Neustart ändern.

Bei jeder Abfrage gelten folgende Regeln:

- `home`: Mindestens ein Access Point meldet einen Treffer, auch wenn andere unerreichbar sind.
- `unavailable`: Es gibt keinen Treffer und mindestens ein Access Point ist unerreichbar.
- `unknown`: Alle Access Points antworten, es gibt keinen Treffer und mindestens ein Eintrag bleibt wegen fehlender IP-Adresse unbekannt.
- `not_home`: Alle Access Points liefern ihre Gerätelisten erfolgreich und jeder Eintrag lässt sich als Treffer ausschließen.

Die Integration wartet
keine weiteren Abfragen ab. Verzögerungen und Aktionen konfiguriert der
Nutzer in Home Assistant.

## Technische Prüfung am NWA50AX Pro

Die lokale HTTPS-Startseite liefert ein HTML-Anmeldeformular. Es sendet
die Daten per POST an `/` als `application/x-www-form-urlencoded`.
Das Formular enthält `username`, `pwd`, `password` und `CSRFToken`.
Vor dem Absenden kopiert die Seite `pwd` nach `password`. Für den
Login lädt der Client das Formular frisch und verwendet Cookies und
Token derselben Sitzung. Die Anmeldung gelang im lokalen Test.

Die Weboberfläche nutzt POST an `/cgi-bin/zysh-cgi` mit `filter=js2`,
`cmd=show wireless-hal station info` und `write=0`. Die Antwort enthält
JavaScript-Zuweisungen statt reinem JSON. Nur Daten parsen, keinen Code
ausführen. Wiederholte Abrufe derselben Sitzung lieferten MAC-Adressen
mit gültiger IPv4-Adresse, SSID, Band, RSSI und Zeitangabe.
Kein eindeutiges Hostnamenfeld. Der Logout wurde mit HTTP 200 beantwortet.
Eine abgelaufene Sitzung allein
ist kein Nachweis für falsche Zugangsdaten.

## Noch zu klären

- Unterstützung eines separaten Lesekontos im Standalone-Betrieb.

- Abgleich mit der Anzeige unter Monitor > Wireless >
  Station Info > Station List. Das [Zyxel-Handbuch für Version 7.12–7.40](https://download.zyxel.com/NWA50AX_PRO/user_guide/NWA50AX%20PRO-UG.pdf#page=177)
  beschreibt die Ansicht. Bedeutung der Zeitangabe und Sitzungsdauer prüfen.
