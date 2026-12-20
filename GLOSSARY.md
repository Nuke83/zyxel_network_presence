# WLAN-Anwesenheit

Home Assistant kann Automationen auslösen, wenn sich die WLAN-Anwesenheit eines Geräts ändert.

## Begriffe

**WLAN-Anwesenheit**:
Ein Gerät ist anwesend, wenn es mit mindestens einem der überwachten Access Points verbunden ist.
_Vermeiden_: Personenanwesenheit, Internetzugang

**Gerätefilter**:
Ein Auswahlkriterium für WLAN-Geräte anhand des WLAN-Namens (SSID), der MAC-Adresse oder der IP-Adresse. MAC- und IP-Adresse lassen sich mit UND oder ODER verknüpfen. Die SSID kann allein gelten oder die Adressauswahl weiter einschränken.

**Überwachtes Gerät**:
Ein automatisch erkanntes und ausgewähltes oder manuell hinzugefügtes Gerät, dessen **WLAN-Anwesenheit** verfolgt wird.

**Geräte-Tracker**:
Eine benannte Überwachung der **WLAN-Anwesenheit** anhand eines **Gerätefilters**. Je nach Filter können mehrere WLAN-Geräte zu demselben Tracker passen.

**Bekanntes Gerät**:
Ein WLAN-Gerät, dessen MAC-Adresse bereits im überwachten WLAN erkannt wurde. Es muss dafür nicht als **überwachtes Gerät** ausgewählt sein.

**Access-Point-Filter**:
Ein Auswahlkriterium für eine Gruppe, das Geräte anhand des Access Points auswählt, mit dem sie verbunden sind.

**Einschlussregel**:
Ein **Gerätefilter**, der Geräte für eine Gruppe auswählt. Ohne Einschlussregeln umfasst die Auswahl alle verbundenen WLAN-Geräte.

**Ausschlussfilter**:
Ein **Gerätefilter**, der passende Geräte aus einer Gruppe ausschließt, selbst wenn sie deren Einschlusskriterien erfüllen.

**Gruppenanwesenheit**:
Mindestens ein mit dem WLAN verbundenes Gerät erfüllt den gemeinsamen **Gerätefilter** der Gruppe.

**Geräteanzahl**:
Die Zahl unterschiedlicher MAC-Adressen, die aktuell den **Gerätefilter** einer Gruppe erfüllen. Meldungen mehrerer Access Points für dieselbe MAC-Adresse zählen einmal.

**Unbekannt** (`unknown`):
Alle Access Points antworten, aber eine fehlende IP-Adresse verhindert eine eindeutige Aussage über die **WLAN-Anwesenheit**.

**Nicht verfügbar** (`unavailable`):
Mindestens ein Access Point ist unerreichbar und keiner der erreichbaren Access Points bestätigt die **WLAN-Anwesenheit**.
