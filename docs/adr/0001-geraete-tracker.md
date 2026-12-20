# Gerätezuordnung nach konfiguriertem Tracker

Ein Gerätefilter kann mehrere WLAN-Geräte erfassen, und die Treffer können wechseln.
Deshalb erhält jeder konfigurierte Tracker eine Geräteseite, während die reine Erkennung keinen Geräteeintrag erzeugt.
Nur wenn der Filter eine einzelne vollständige MAC-Adresse zwingend voraussetzt, teilen sich Tracker für diese Adresse eine Geräteseite, möglichst auch mit anderen Integrationen. Ein einzelner aktueller Treffer genügt dafür nicht, weil beim nächsten Abruf ein anderes WLAN-Gerät denselben Filter erfüllen kann.

## Home Assistant Core 2026.12.3

Home Assistant führt Geräteeinträge je Konfigurationseintrag. Tracker mit
derselben zwingenden MAC-Adresse teilen sich innerhalb der Integration
weiterhin ein Gerät. Andere Integrationen behalten bei gleicher MAC-Adresse
ihren eigenen Eintrag. Beim Löschen entfernen wir nur den eigenen Eintrag.
