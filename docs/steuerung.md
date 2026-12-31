# Akku-Steuerung

Teil der [Anleitung](anleitung.md) · English: [control.md](control.md)

> **Noch an keiner Anlage gelaufen.** Die Abläufe kommen aus 1.x und sind mit ihr verglichen. In 2.0 laufen sie bisher
> nur in Test-Installationen mit einem nachgebauten Wechselrichter. Teste jede Funktion, bevor du dich auf sie verlässt.
> Die Steuerung schreibt in deinen Wechselrichter. Du nutzt sie auf eigene Verantwortung.

**Inhalt**

- [Überblick](#überblick)
- [Voraussetzungen](#voraussetzungen)
- [Einrichten](#einrichten)
- [Die Seite „Steuerung“](#die-seite-steuerung)
- Laden: [aus dem Netz](#laden-aus-dem-netz) · [Laden & Halten](#laden--halten) · [Zeitplan](#zeitplan) ·
  [Vollladen](#vollladen) · [Sanftes Netzladen](#sanftes-netzladen) ·
  [Netzladen nach Strompreis](#netzladen-nach-strompreis)
- Zellschutz: [Lade-Bremse](#lade-bremse) · [Lade-Grenze](#lade-grenze) · [Entlade-Bremse](#entlade-bremse) ·
  [Kalibrierhilfe](#kalibrierhilfe) · [Winter-Schonung](#winter-schonung) · [Ausgleichs-Halten](#ausgleichs-halten)
- Reserve und Netz: [Reserve nachführen](#reserve-nachführen) · [Lastspitzen](#lastspitzen) ·
  [Einspeisen](#einspeisen) · [Eigenverbrauch](#eigenverbrauch)
- Extras: [Ladesperre](#ladesperre-modul-nachrüsten) · [Handbetrieb](#handbetrieb) ·
  [Meldungen: wohin?](#meldungen-wohin) · [Knöpfe in Meldungen](#knöpfe-in-meldungen) · [Wochenbericht](#wochenbericht)
- [Wenn Home Assistant ausfällt](#wenn-home-assistant-ausfällt)
- [Wenn die BYD-Sensoren kurz ausfallen](#wenn-die-byd-sensoren-kurz-ausfallen)
- [Sicherheit](#sicherheit)
- [Testen](#testen)
- [Wenn die Steuerung nicht tut, was sie soll](#wenn-die-steuerung-nicht-tut-was-sie-soll)

## Überblick

| Funktion | wofür |
|---|---|
| **Akku-Steuerung** | die Grundlage: Automatik, Laden aus Netz, Entladen – mit Ziel und Höchstdauer |
| **Laden & Halten** | voll laden und bis zu einer Uhrzeit halten, z. B. vor einer angekündigten Abschaltung |
| **Zeitplan** | Laden & Halten jede Nacht zur selben Zeit |
| **Vollladen** | alle 14 Tage einmal voll, damit der Ladestand stimmt |
| **Sanftes Netzladen** | beim Laden aus dem Netz am Ende langsamer werden |
| **Netzladen nach Strompreis** | bei schwacher PV in den billigsten Stunden laden (neu) |
| **Lade-Bremse** | PV-Ladeleistung senken, wenn eine Zelle zu hoch steigt |
| **Lade-Grenze** | höchste Ladeleistung aus PV |
| **Entlade-Bremse** | schützt eine schwache Zelle, wenn der Akku fast leer ist |
| **Kalibrierhilfe** | hilft dem BMS, seinen Ladestand nachzustellen |
| **Winter-Schonung** | schwache Zelle im Winter nicht lange fast leer liegen lassen |
| **Ausgleichs-Halten** | dem BMS Zeit zum Ausgleichen der Zellen geben |
| **Reserve nachführen** | im Winter eine Reserve halten, ohne dass der Wechselrichter nachlädt |
| **Lastspitzen** | höchste Viertelstunde im Monat anzeigen und klein halten |
| **Einspeisen** | abends aus dem Akku ins Netz |

Nur die **Akku-Steuerung** und **Laden & Halten** brauchst du für den Anfang. Der Rest ist freiwillig.

### Zwei Stufen

Die meisten Funktionen haben zwei Schalter:

| Wo | Stufen | Bedeutung |
|---|---|---|
| **Menü** der Integration | Aus / Nur beobachten / Aktiv | Darf die Integration diese Funktion überhaupt ausführen? Das stellst du einmal. |
| **Karte** | Aus / Beobachten / Aktiv | der tägliche Schalter |

Geschaltet wird nur, wenn **beide** auf „Aktiv“ stehen. Bei „Beobachten“ steht auf der Seite „Aktivität“, was die
Funktion getan hätte. Fehlt Vollladen oder Entlade-Bremse der Helfer, in dem sie sich die alten Werte merken, steht
stattdessen der Grund da.

So fängst du an: im **Menü „Aktiv“**, in der **Karte „Beobachten“**. Nach ein paar Tagen die Seite „Aktivität“ ansehen.
Passt es, in der Karte auf „Aktiv“.

Nur im Menü gibt es die Stufe bei Akku-Steuerung, Laden & Halten, Ladesperre, Netzladen nach Strompreis, Knöpfen in
Meldungen und Wochenbericht.

## Voraussetzungen

- Ein Fronius **GEN24 Plus** mit BYD HVS oder HVM.
- **Am Wechselrichter** (Fronius-Oberfläche, Kommunikation → Modbus): **Modbus TCP** an und die Steuerung über Modbus
  erlaubt. Für „Laden aus Netz“ muss auch das Laden der Batterie aus dem Netz erlaubt sein.
- Die Integration **Fronius Modbus** von callifo ([`fronius_modbus`](https://github.com/callifo/fronius_modbus)):
  **Marketplace** → „Fronius Modbus“ → **Installieren**, dann unter Geräte & Dienste hinzufügen. Getestet mit 1.4.2. Die
  eingebaute Integration „Fronius“ reicht nicht: Ihr fehlt zum Beispiel die Notstromreserve.
  Du hast noch die von redpomodoro? Lösch sie nicht, siehe [Umstieg](#umstieg-von-redpomodoro).
- **Mit Web-Zugang:** In fronius_modbus Benutzer und Passwort der Fronius-Oberfläche eintragen. Nur dann gibt es die
  **Notstromreserve**. Die braucht Laden & Halten, und mit ihm viele andere Funktionen.
- **Firmware des Wechselrichters:** am besten 1.40.7-1 oder neuer. Fronius Modbus ist nur mit neuer Firmware getestet und
  warnt vor älterer, weil GEN24 damit bei eingeschalteter Solar API ausfielen. Unter 1.38.6-1 scheitert vermutlich auch
  die Anmeldung für den Web-Zugang, selbst mit richtigem Passwort. **1.42.9-1:** Bei einigen GEN24 nahm Modbus damit keine
  Verbindung mehr an, bei anderen läuft es ohne Probleme ([Meldungen dazu](https://github.com/callifo/fronius_modbus/issues/147)).
  Mit 1.43.7-1 läuft es dort bei einem Nutzer wieder (Stand Dezember 2026).
- **Notstrom** (PV Point oder Full Backup), wenn der Akku bei einem Stromausfall das Haus versorgen soll. Den braucht
  der Wechselrichter auch, um die **Notstromreserve zu halten**: An einer Anlage entlud der Akku ohne eingerichteten
  Notstrom darunter. Mit PV Point hielt er sie die ganze Nacht. Gesehen an einer Anlage; dabei wurde auch der SoC-Modus
  umgestellt.

**Kostal oder SMA (Test):** Statt fronius_modbus nimmt die Steuerung drei Entitäten von 2.0. Ab Werk schreiben sie nichts,
und es geht nur „Nur beobachten“. Einrichten: Anleitung → [SMA](anleitung.md#sma) bzw.
[Kostal](anleitung.md#akku-steuerung-nur-beobachten-test). Nach dem Gerätetest kannst du 2.0 mit Häkchen erlauben, wirklich
zu schreiben. Dann gehen **Laden aus Netz** und **Entladen** von Hand, bisher fast nur an nachgebauten Geräten ausprobiert:
an zwei echten SMA nur kurz, an einem echten Kostal noch nicht
([Kostal oder SMA steuern](anleitung.md#kostal-oder-sma-steuern-von-hand-test)). Die anderen Funktionen auf dieser Seite
schreiben dort weiter nichts.

> **Nur eine Steuerung.** Kein zweites Programm darf den Speicher über Modbus steuern, z. B. evcc oder die
> Ladeleistungsbegrenzung des BYD-Loggers. Auch kein Zeitplan im Wechselrichter. Sonst überschreiben sie sich
> gegenseitig.

### Umstieg von redpomodoro

Hast du noch die alte Integration „Fronius Modbus“ von **redpomodoro**? Dann steig auf die von callifo um, statt neu
anzufangen. So bleiben fast alle Entitäten und ihr Verlauf erhalten:

1. Lösche die Integration **nicht** unter Geräte & Dienste, auch wenn sie nicht mehr lädt oder eine Meldung dich dazu
   auffordert.
2. Schalte Automationen aus, die den Akku steuern. Läuft die alte Integration noch, stell „Storage control mode“ auf
   „Auto“. Sonst läuft ein Laden oder eine Sperre während des Umstiegs weiter.
3. Mach eine Sicherung und bring Home Assistant auf 2026.9 oder neuer. Die alte Integration lädt danach nicht mehr, das ist
   normal. Installiere **keine** Fassung 0.3.x als Zwischenschritt: Dabei gehen die meisten alten Entitäten endgültig
   verloren.
4. Tausche die Integration aus:
   - **Im Marketplace** (ab Home Assistant 2026.11): Eine Reparatur-Meldung fordert dich auf, die alte zu deinstallieren.
     Mach das nicht, sondern folge [callifos Anleitung](https://github.com/callifo/fronius_modbus/wiki/Migration#switch-to-this-repository)
     (auf Englisch).
   - **In HACS** (2026.9 und 2026.10): zuerst das alte Repository entfernen, dann „Fronius Modbus“ von callifo laden, dann
     Home Assistant neu starten. Andersherum löscht HACS die neuen Dateien. Will HACS, dass du vorher die Konfiguration
     löschst, wähle „Ignorieren“ („Ignore“).

   Meldet Home Assistant dabei „Integration fronius_modbus nicht gefunden“, wähle **nicht** „Vorherige Konfigurationen
   entfernen“. Das löscht den alten Eintrag. Richte „Fronius Modbus“ am Ende auch nicht neu ein, der alte Eintrag geht
   weiter.
5. Fragt Home Assistant danach nach der Anmeldung, wähle die Rolle und gib das Passwort der Fronius-Oberfläche ein. Sonst
   fehlt die Notstromreserve.
6. Wähle Sensoren mit neuer Entitäts-ID neu. Das sind die der PV-Stränge: Aus MPPT1 wird „MPPT-Modul 0“, aus MPPT2
   „MPPT-Modul 1“. Steht Home Assistant auf Deutsch oder hast du das Gerät des Wechselrichters oder diese
   Entitäten umbenannt, sind es auch Leistung und Energiezähler fürs Laden und Entladen des Akkus. Sieh hier nach:
   - **Einstellungen → Dashboards**, Zeile „Energie“ → **⋮ → Bearbeiten**. Daraus rechnen auch die Karten.
   - In 2.0 unter **Konfigurieren → Allgemein**, falls dort schon
     [Energiezähler](anleitung.md#archiv-bms-log-und-zähler) stehen.
   - In deinen Automationen und Dashboards. Auch alle Optionen und Zustände heißen neu, zum Beispiel beim Steuermodus
     `charge_from_grid` statt „Charge from Grid“. „Storage power“ fällt weg, dafür gibt es Lade- und Entladeleistung
     einzeln. Schalte die Automationen erst danach wieder ein.

**Schon gelöscht?** Lies [diesen Abschnitt](https://github.com/callifo/fronius_modbus/wiki/Migration#if-you-already-deleted-019),
bevor du neu einrichtest. Die alten Entitäten kommen nur beim ersten Einrichten zurück und nur bis 30 Tage nach dem Löschen.
**Schon über 0.3.x gegangen?** Dann lässt sich der Verlauf noch
[auf die neuen Entitäten kopieren](https://github.com/callifo/fronius_modbus/wiki/Migration#if-you-already-went-through-03x).

Stand Dezember 2026, nach callifos Beschreibung (auf Englisch) und dem Quelltext. Wir haben den Umstieg nicht selbst
ausprobiert.

## Einrichten

### 1. Helfer anlegen

Die Steuerung merkt sich alles in Helfern: Modus, Ziel, Leistung, Stufen. Die Karte legt sie an.

1. Dashboard „BYD Akku“ → Reiter **Steuerung**. Er erscheint, sobald fronius_modbus eingerichtet ist, im Test auch
   mit Kostal oder SMA.
2. Oben steht **„Helfer des Pakets fehlen“** mit der Anzahl → **Ansehen** → **Anlegen**.

![Helfer anlegen](bilder/de/54-helfer.png)

Das dauert wenige Sekunden, ohne Neustart. Eingeschaltet wird dadurch nichts: Alle Stufen stehen auf „Aus“, der Modus
auf „Automatik“. Du findest die Helfer unter Geräte & Dienste → Helfer in der Kategorie „BYD Akku“.

### 2. Akku-Steuerung einschalten

**Geräte & Dienste → BYD HVS/HVM Manager → Konfigurieren → Akku-Steuerung.** Drei Felder sind leer. Wähle dort die
Entitäten von fronius_modbus:

| Feld | Entität |
|---|---|
| Speicher-Steuermodus | die Auswahl mit `auto`, `charge_from_grid` … |
| Netz-Ladeleistung | die Zahl in Watt |
| Netz-Entladeleistung | die Zahl in Watt |

![Dialog Akku-Steuerung](bilder/de/55-dialog-steuerung.png)

Die Helfer sind schon eingetragen. **Meldung an:** dein Handy. Stufe **Aktiv** → **OK**. Der letzte
Absatz im Dialog gilt nur beim Umzug von 1.x.

### 3. Ausprobieren

1. In der Karte zuerst **Leistung, Ziel und Höchstdauer** einstellen. Frisch angelegt stehen dort nur 500 W und eine
   halbe Stunde.
2. **Laden aus Netz** → den Text lesen → **Starten**.
3. Nachsehen: Der Wechselrichter lädt mit der eingestellten Leistung.
4. **Jetzt beenden.** Der Speicher-Steuermodus steht wieder auf `auto`.

### 4. Weitere Funktionen

Eine nach der anderen: im Menü öffnen, leere Felder auswählen, Stufe „Aktiv“, in der Karte „Beobachten“. Diese Felder
sind am Anfang leer:

| Menü | Feld auswählen |
|---|---|
| Laden & Halten | **Notstromreserve**. Nicht „Modbus-Speicherreserve“ und nicht „SoC-Minimum (Web-API)“. |
| Bremsen | **PV-Ladebegrenzung** (Lade-Bremse und Lade-Grenze) |
| Kalibrierhilfe | **Entladebegrenzung** |
| Netzziel | **Eigenverbrauchs-Optimierung** und **Ziel-Einspeisung** |
| Lastspitzen | **Zähler Netzbezug** und **Netzleistung jetzt** |
| Spitzen kappen ohne Web-Zugang | **Netzleistung jetzt** und **Entladebegrenzung** |
| Netzladen nach Strompreis | **Strompreis-Sensor** und **PV-Prognose** |

Reserve nachführen, Winter-Schonung, Ausgleichs-Halten und die Entlade-Bremse nehmen die Notstromreserve aus „Laden &
Halten“. Fehlt noch etwas, sagt es der Dialog beim Speichern.

**Reihenfolge:** Vollladen, Zeitplan, Winter-Schonung und Ausgleichs-Halten brauchen Akku-Steuerung und Laden & Halten.
Richte die beiden also zuerst ein und teste sie.

**Stromausfall erkennen** (Laden & Halten): Trage dort die Sensoren ein, die Notstrom melden, z. B. „Netzstatus“ von
fronius_modbus. Nicht „Netzverbindung“: Die meldet auch nachts „getrennt“, wenn das Netz da ist.

## Die Seite „Steuerung“

![Seite Steuerung](bilder/de/33-steuerung-seite.png)

- **Oben** steht, was der Akku gerade tut und welche Funktion ihn steuert.
- **Links** alle Funktionen mit Zustand und Schalter. Ein Tipp auf den Namen öffnet die Einstellungen.
- **Stellschrauben:** Steuermodus, Notstromreserve, Netz-Ladeleistung und Ziel am Zähler, und wer sie gerade hält. Gelb
  heißt: von außen umgestellt.
- **Feineinstellungen** (nur Admins): weitere Werte je Funktion, z. B. Spannungen und Uhrzeiten, stellst du in 2.0 im
  Menü ein. Die Karte nennt nur den Weg dorthin. Stehen aus 1.x noch Werte im Helfer der Funktion, gehen sie vor. Dann
  nennt die Karte Helfer und Werte. Lösche sie im Helfer, wenn das Menü gelten soll.
- **C-Rate:** Hinter jeder Lade- und Entladeleistung des Akkus steht sie in Klammern, z. B. „2,5 kW (0,20 C)“. Gilt eine
  Leistung je Turm, gilt sie für einen Turm. Ausblenden mit `c_rate: false`.
- **Prüfstand:** was jede Funktion in den letzten Tagen getan hat. Grün = eingegriffen, orange = hätte eingegriffen,
  rot = Warnung. Steht dort „entscheiden“: lange genug beobachtet, jetzt „Aktiv“ oder „Aus“ wählen.

![Prüfstand](bilder/de/22-pruefstand.png)

**Fahrplan:** der Ladestand der letzten 12 Stunden und die Prognose für die nächsten 24, mit Zeitplan und Vollladen.
Darunter steht, was als Nächstes kommt. Du kannst den Punkt ziehen, um Laden & Halten zu planen: höher heißt mehr laden,
weiter rechts länger halten. Die Prognose braucht eine Solarprognose im Energie-Dashboard.

![Fahrplan](bilder/de/34-fahrplan.png)

**„In 2.0 aus – schaltet nichts“** an einer Funktion heißt: Die Stufe im Menü steht auf „Aus“. „2.0 auf Beobachten –
schaltet nicht“ heißt: Im Menü steht „Nur beobachten“, und es ist auch keine alte Automation an. Ist nach dem Umzug von
1.x die alte noch an, steht dort beim Öffnen grau „Alte Automation steuert, 2.0 beobachtet“. Das ist kein Fehler: Deine
alte Automation schaltet weiter ([umstellen](anleitung.md#funktionen-umstellen)). Die beiden Hinweise zum Beobachten gibt
es nur an Funktionen, die in der Karte auf „Aktiv“ stehen.

**„Würde aus dem Netz auf 90 % laden“** steht oben, wenn der Akku-Modus auf „Laden aus Netz“ steht, die Akku-Steuerung im
Menü aber nur beobachtet, aus ist oder nicht bereit ist. Die Zeile darunter nennt den Grund. Der Wechselrichter bekommt
keinen Befehl, und ein von Hand gestarteter Modus endet nicht von selbst: „Jetzt beenden“ stellt ihn zurück. Auch ein
fälliges Vollladen stellt den Akku-Modus auf „Laden aus Netz“ und meldet, dass es lädt. Lädt dann niemand, bleibt er so, bis
der Akku voll ist oder du „Jetzt beenden“ drückst. Könnte noch eine alte oder eigene Automation den Akku-Modus umsetzen,
zeigt die Karte es wie gewohnt.

**„Der Wechselrichter lädt weiter aus dem Netz“** ist eine Warnung: Die alte Automation wurde mitten im Laden ausgeschaltet,
und 2.0 beobachtet nur. Dann beendet das Laden niemand, auch nicht am Ziel. **Zurücksetzen** stellt den Akku-Modus und den
Wechselrichter auf Automatik. Beide Anzeigen gibt es genauso beim Entladen: „Würde bis 20 % entladen“ und „Der
Wechselrichter entlädt den Akku weiter“.

**Mehrere Wechselrichter mit Akku?** Die Karte nimmt den Speicher-Steuermodus, der im Dialog „Akku-Steuerung“ steht. Ist
dort auch ein Skript eingetragen, stellt **Zurücksetzen** zuerst auf `auto` und startet es 3 Sekunden später. Fehlt der
eingetragene Steuermodus in Home Assistant, stellt die Karte keinen anderen um und bittet dich, es von Hand zu tun.

Steht im Dialog noch keiner, erkennt die Karte das Weiterladen nur mit den drei Register-Sensoren. Ohne sie steht dort „Würde
… laden“, auch wenn ein Wechselrichter noch lädt, und „Jetzt beenden“ stellt nur den Akku-Modus um.

Die Sensoren kommen vom Akku-Gerät in fronius_modbus, und zwar von dem Wechselrichter, den 2.0 steuert. Im Dashboard „BYD
Akku“ trägst du sie im Code-Editor ein. Nimm die beiden Leistungen in Prozent, nicht „Speicher-Ladeleistung“ und
„Speicher-Entladeleistung“ in Watt:

```yaml
akku:
  control:
    storctl_entity: sensor.…_interner_speicher_steuermodus
    outwrte_entity: sensor.…_entladeleistung  # in %
    inwrte_entity: sensor.…_ladeleistung      # in %
```

**„Zeitplan bis … (lädt derzeit nicht)“** im Fahrplan heißt: Der Zeitplan würde laden, aber die Akku-Steuerung beobachtet nur
oder ist aus. Gehalten wird erst nach dem Laden, darum fällt die Kurve weiter. Steht der Akku-Modus dabei von Hand oder durch
ein Vollladen auf „Laden aus Netz“ oder „Entladen“, setzt der Zeitplan aus, bis du ihn auf „Automatik“ zurückstellst.
„Laden & Halten“ stellt ihn am Ende selbst zurück. Setzt der Zeitplan das nächste Zeitfenster voraussichtlich aus, nennt
seine Statuszeile den Grund.

Diese drei Anzeigen sehen nur Administratoren. Andere Nutzer lesen weiter „Der Akku lädt aus dem Netz“ und im Fahrplan
„Zeitplan lädt bis …“, auch wenn niemand lädt.

## Laden aus dem Netz

![Akku-Steuerung](bilder/de/07-akku-steuerung.png)

1. **Leistung**, **Ziel-Ladestand** und **Höchstens** (Stunden) einstellen.
2. **Laden aus Netz** → **Starten**.
3. Am Ziel oder nach der Höchstdauer geht es von selbst zurück auf **Automatik**. „Jetzt beenden“ bricht ab.

Alle 5 Minuten prüft die Steuerung, ob der Wechselrichter wirklich tut, was er soll. Hängt er, stellt sie ihn richtig
und meldet das. Lässt er sich nicht stellen, sagt die Meldung, ob sie es wieder versucht oder ob du ihn selbst umstellen
musst.

**Entladen** speist aus dem Akku ins Netz, bis das Ziel erreicht ist. Stelle das Ziel vorher unter den Ladestand. Manche
Wechselrichter nehmen das nicht an. Dann den Knopf mit `modes: [Automatik, Laden aus Netz]` ausblenden.

**Nur bestimmte Personen:** Im Dialog unter „Erweitert“ lassen sich **Erlaubte Benutzer-IDs** eintragen. Änderungen
aller anderen nimmt die Steuerung zurück. „Automatik“ darf jeder wählen. Die Sperre gilt nicht für Laden & Halten und
die anderen Funktionen. Die bedienen in der Karte ohnehin nur Admins.

## Laden & Halten

Lädt bis zum Ziel und hält den Akku dort bis zu einer Uhrzeit.

![Laden & Halten starten](bilder/de/08-laden-halten-starten.png)

1. Ziel einstellen, **Halten bis** wählen → **Starten**.
2. Liegt der Akku unter dem Ziel, lädt er zuerst aus dem Netz.
3. Dann hebt die Integration die **Notstromreserve** des Wechselrichters an. Unter die Reserve entlädt er nicht.
4. Am Ende steht die alte Reserve wieder da. Der Akku entlädt erst nach ein paar Minuten wieder.

**Bei Stromausfall** gibt der Wechselrichter den Akku selbst frei, auch wenn Home Assistant nicht läuft. Dafür ist die
Reserve da. Wörtlich steht das für die Reserve nicht in der Fronius-Anleitung. Darum **vor dem Ernstfall testen**
([so geht es](#testen)).

Gut zu wissen:

- **Ziel über 95 %:** Geladen wird bis zum Ziel, gehalten bei 95 %. Mehr hat ein GEN24 als Reserve nicht angenommen. Die
  Grenze steht im Menü „Laden & Halten“ unter „Erweitert“. Beim Start in der Karte kannst du [doch bei 100 %
  halten](#einmal-bei-100--halten).
- **Höchstens 3 Tage.** Im Dialog einstellbar.
- **Vollladen zum Ende:** Beginnt gerade dann das Vollladen, lädt es zuerst fertig. Erst danach steht das alte Ziel
  wieder da.
- **„Entladen“ von Hand** danach entlädt bis zum Ziel des Haltens. Erst dann kommt das alte Ziel zurück.
- **Alle 15 Minuten sieht 2.0 nach,** ob die Reserve stimmt, und holt eine verlorene Änderung nach. Stellst du die
  Reserve im Halten selbst über das Ziel, geht sie darum zurück. Weiter anheben kann 2.0 die Reserve nur, wenn im Dialog
  „Vorher aus dem Netz bis zum Ziel laden“ an ist. Dazu muss der Akku höchstens 5 Punkte unter dem Ziel oder mindestens
  10 über der Reserve stehen. Endet das Netzladen vorzeitig und lädt danach die Sonne weiter, zieht das Halten so bis
  zum Ziel mit. Kommt ein Anheben nicht an und holt 2.0 es nicht nach, sagt die Warnung, dass du das Ziel noch einmal
  ändern musst.
- **Ohne Netzladen bleibt die Reserve, wo sie beim Start stand,** auch wenn danach die Sonne lädt. Stand der Akku genau auf
  der Reserve, zeigt der Helfer „Reserve vorher“ zum Beispiel 50,4 statt 50. Das ist so gewollt.
- **Klappt der Start nicht** und lässt sich danach auch die Reserve nicht zurückstellen, versucht 2.0 es noch einmal und
  später alle 15 Minuten. Es bleibt bei der einen Warnung mit dem Grund. „Laden aus Netz“, das du inzwischen selbst
  gewählt hast, läuft weiter.
- **„Jetzt beenden“ am Handy** und eine eigene Automation, die den Schalter ausschaltet, beenden auch ein laufendes
  Netzladen. Wählst du danach „Laden aus Netz“ neu, läuft dieses Laden weiter.

### Einmal bei 100 % halten

Liegt das Ziel über der höchsten Notstromreserve (ab Werk 95 %), fragt die Karte beim Start:

<img src="bilder/de/79-halten-bei-100.png" width="420" alt="Rückfrage beim Start mit Ziel 100 %: Entladen sperren oder mit Reserve starten">

- **Entladen sperren, 100 % halten:** Der Wechselrichter sperrt das Entladen, statt die Reserve anzuheben. Das gilt nur für
  diesen einen Lauf. Aus dem Netz nachgeladen wird dabei nicht, ohne Sonne sinkt der Ladestand langsam.
- **Mit Reserve starten:** hält wie sonst bei höchstens 95 %.

**Achtung:** Ob der Wechselrichter den Akku bei Stromausfall trotz Sperre freigibt, ist nicht getestet. Schlimmstenfalls
ist der Akku voll und das Haus dunkel. Trag im Menü „Laden & Halten“ unter „Stromausfall erkennen“ einen Sensor
ein, dann löst 2.0 die Sperre bei einem Ausfall, solange Home Assistant läuft. Für angekündigte Abschaltungen nimm die
Reserve. An einer echten Anlage ist das Halten bei 100 % in 2.0 noch nicht gelaufen.

Gefragt werden nur Admins und nur, wenn Laden & Halten in 2.0 auf „Aktiv“ steht. Steuert bei dir noch die alte Automation
aus 1.x, fragt die Karte ab Paket 1.78.0 auch. Dann löst die Automation die Sperre, und der Sensor für den Stromausfall
gehört in die Automation. Zeitplan und Winter-Schonung halten weiter über die Reserve.

### Halten über Entladesperre

Dasselbe für jeden Lauf, ab Werk aus. Statt die Reserve anzuheben, sperrt Laden & Halten immer das Entladen über Modbus.
Die Karte fragt dann nicht mehr. Einschalten: im Menü „Laden & Halten“ unter „Erweitert“.

**Achtung:** Ob der Wechselrichter den Akku bei Stromausfall trotz Sperre freigibt, ist nicht getestet. Schlimmstenfalls
ist der Akku voll und das Haus dunkel. Für angekündigte Abschaltungen deshalb die Notstromreserve nehmen.

Die Ladesperre und das Ausgleichs-Halten vertragen sich nicht damit.

## Zeitplan

Startet Laden & Halten zu festen Zeiten, z. B. für günstigen Nachtstrom.

<img src="bilder/de/29-zeitplan.png" width="420" alt="Zeitplan">

1. **Zeit hinzufügen** → Beginn, Ende, Wochentage, dazu „Laden und halten“ mit Ziel oder „Nur halten“.
2. Stufe **Beobachten**, später **Aktiv**.

Leistung und Höchstdauer kommen aus der Akku-Steuerung. Höchstens 8 Zeiten, je mindestens 30 Minuten. Der Zeitplan setzt
aus, wenn der Akku-Modus nicht „Automatik“ ist, Laden & Halten schon läuft oder das Vollladen dran ist. Den Grund nennt
die Karte. Ließ sich eine Entladesperre vom letzten Laden & Halten noch nicht lösen, startet er, sobald das gelungen ist.

Lohnt sich nur, wenn der Strom beim Laden mindestens etwa 15 % billiger ist. So viel geht beim Laden und Entladen
verloren.

## Vollladen

Das BMS rechnet seinen Ladestand mit. Nach einem Vollladen stimmt er am besten. Im Sommer macht das die Sonne, im Winter
oft wochenlang nicht.

Mit einem Kostal oder SMA braucht es vorher mehr: [Vollladen mit Kostal oder SMA](anleitung.md#vollladen-mit-kostal-oder-sma-test).

- War der Akku länger als **14 Tage** nicht voll, ist es fällig. Geprüft wird nachts um 01:00. Uhrzeit und Tage stellst
  du in der Karte ein, die Tage ab 1. Hat der Wächter selbst voll geladen, zählen die Tage ab dem Start dieser Ladung.
  Bei „alle 1 Tag“ lädt er also jede Nacht. Zeitplan, Winter-Schonung, Ausgleichs-Halten und Netzladen nach Strompreis
  rechnen genauso und setzen in dieser Nacht aus.
- **Neuer Versuch:** Wird der Akku beim Laden nicht voll, versucht er es frühestens nach 3 Tagen wieder. Zeitplan,
  Winter-Schonung, Ausgleichs-Halten und Netzladen nach Strompreis rechnen das mit und setzen bis dahin nicht aus.
- **Erinnern:** nur eine Meldung. **Aktiv:** lädt aus dem Netz auf 100 %, mit 1,5 kW.
- 3 Stunden vorher kommt eine Ankündigung. Läuft dann noch Laden & Halten oder „Laden aus Netz“, steht dabei, dass es
  bis dahin beendet sein muss. Lädt der Akku gerade aus dem Netz auf 100 %, kommt keine Ankündigung. **Nächste Ladung
  aussetzen** verschiebt das Vollladen um einen Tag.
- **Nachts / Tagsüber:** „Tagsüber“ lädt erst nach der Kalibrierhilfe, ab 10:30. Das ist noch an keiner Anlage getestet.
  Beim ersten Mal dabei sein.
- Läuft zur Prüfzeit noch Laden & Halten, etwa ein Zeitfenster des Zeitplans, wartet es bis zu 5 Minuten auf dessen Ende.
- **Am Ende** kommt eine Meldung, ob der Akku voll wurde. Ob er es ist, weiß nur das BMS. Steht in der Akku-Steuerung der
  Ladestand des Wechselrichters, trag im Dialog „Vollladen“ unter **Helfer und Sensoren** (aufklappen) bei **Ladestand des
  BMS (%)** den von byd_hvs ein: Der Wechselrichter zeigt die 100 % oft einige Sekunden früher. Fehlen dem BMS am Ende noch
  höchstens 5 %, wartet die Meldung bis zu 3 Minuten darauf. Beendest du es selbst, kommt sie sofort. Die Zellspannung darin
  ist die vom Ende des Ladens. Startet Home Assistant in dieser Zeit neu, kommt die Meldung danach. Ist der Ladestand gar nicht
  lesbar, wartet sie etwa eine halbe Stunde und sagt dann, dass nicht bekannt ist, ob der Akku voll wurde.
- **Deine Werte kommen zurück:** Ziel, Leistung und Höchstdauer der Akku-Steuerung stellt das Vollladen am Ende wieder so
  ein wie vorher, auch wenn der Start nicht klappt. Lässt sich ein Wert gerade nicht zurückstellen, nennt ihn die Meldung,
  und es versucht das alle 10 Minuten wieder, höchstens 12 Stunden lang. Was du inzwischen selbst verstellt hast, bleibt.
  Gemerkt werden die Werte im Helfer „Akku Vollladen Merker“ (mindestens 100 Zeichen). Fehlt er oder sind die Werte nicht
  lesbar, startet das Vollladen nicht und sagt es dir. Ist der Text darin beschädigt, zählt er als leer.
- **Zellschutz:** Ab 3,45 V an der höchsten Zelle geht die Leistung herunter, über 3,70 V bricht es ab. Lag die Zelle schon
  vor dem Laden darüber, greift beides nach etwa zwei Minuten.

## Sanftes Netzladen

Beim Laden aus dem Netz greift die Lade-Bremse nicht. Dafür gibt es diese Funktion: Steigt die höchste Zelle am Ende,
senkt sie die Leistung. Ab 3,40 V auf 1.200 W, ab 3,41 V auf 600 W.

Bei mehreren Türmen kannst du **Leistung je Turm** einschalten (Dialog oder Karte). Dann gelten die Leistungen je Turm,
mal der Anzahl Türme. Am Ladeende schaltet oft ein Turm vor dem anderen ab; der andere bekommt dann allein die ganze
Leistung. Die Anzahl Türme liest 2.0 aus dem Sensor „Towers“ von byd_hvs, auch wenn seine ID die Seriennummer enthält.
Findet 2.0 ihn nicht, trag ihn im Dialog ein.

Ist der Wechselrichter während der Ladung kurz nicht erreichbar oder startet Home Assistant neu, gilt die erreichte Stufe
weiter, bis die Ladung zu Ende ist.

Das Laden dauert etwas länger. Ob es den Zellen wirklich hilft, ist nicht belegt.

## Netzladen nach Strompreis

**Neu in 2.0, ohne Vorbild in 1.x.** Für dynamische Stromtarife: Ist die PV-Prognose schwach, lädt der Akku nachts im
billigsten Block.

Du brauchst:

- einen **Strompreis-Sensor mit Preisliste**. Erkannt werden Nord Pool (aus dem Marketplace), EPEX Spot (auch für
  aWATTar, smartENERGY, Tibber), ENTSO-e, Energi Data Service, Frank Energie und Amber. Nord Pool und Tibber aus Home
  Assistant selbst haben keine Liste.
- eine **PV-Prognose in kWh** für morgen. Beginnt dein Fenster nach Mitternacht, für heute.
- Akku-Steuerung und Laden & Halten auf „Aktiv“.

So arbeitet sie:

1. Zu Beginn des Fensters (22:00 bis 06:00) sucht sie den billigsten Block von 3 Stunden.
2. Geladen wird nur, wenn die Prognose unter 10 kWh liegt **und** der Block mindestens 20 % billiger ist als die Stunden
   danach.
3. Dann startet sie Laden & Halten mit Ziel 80 % bis zum Ende des Blocks. Danach steht das alte Ziel wieder da.

Alle Werte stehen im Dialog. Sie setzt aus, wenn Laden & Halten schon läuft, der Akku-Modus nicht „Automatik“ ist,
Notstrom erkannt ist, die Kalibrierhilfe eingreift, das Vollladen fällig ist, der Zeitplan die Stunden belegt oder der
Akku schon voll genug ist. Ist eine Entladesperre vom letzten Laden & Halten noch nicht gelöst, wartet sie darauf. Jede
Entscheidung steht auf der Seite „Aktivität“ unter „Netzladen nach Strompreis“.

Die Karte kennt diese Funktion noch nicht. Die Stufe stellst du im Menü oder am Gerät „BYD HVS/HVM Manager“. Erst
ein paar Nächte **Nur beobachten**.

## Lade-Bremse

Zellschutz beim Laden aus PV. Erreicht die höchste Zelle **3,45 V**, senkt sie die PV-Ladeleistung in Schritten, nie
unter 1,8 kW. Unter 3,37 V gibt sie wieder frei, sonst erst, wenn der Akku 10 Minuten nicht geladen hat. Eine Wolke oder
ein voller Akku allein lösen sie nicht: Steigt die Zelle bei vollem Akku weiter, senkt sie weiter.

Sie arbeitet nur im Akku-Modus „Automatik“. Solange sie eingreift, warten Lade-Grenze, Kalibrierhilfe und das Halten über
Entladesperre. Bei vollem Akku und Sonne kann das Stunden dauern. Fällt die höchste Zellspannung kurz aus, wartet sie ab
und löst erst nach 15 Minuten ohne Wert.

## Lade-Grenze

Der Akku lädt aus PV höchstens mit **5 kW**, ab einem Ladestand von **80 %** oder immer. Was er nicht nimmt, geht ins
Netz. Die Werte stellst du in der Karte. Mit **Grenze je Turm** gilt die Grenze je Turm, mal der Anzahl Türme
(Anzahl Türme wie beim sanften Netzladen, im Menü „Bremsen“ änderbar).

Sie greift erst, wenn der Akku nahe an der Grenze lädt. Die Lade-Bremse hat Vorrang. Die **PV-Ladebegrenzung** stellst
du im Menü „Bremsen“ im Abschnitt Lade-Bremse ein, auch wenn die Lade-Bremse aus bleibt.

## Entlade-Bremse

Für einen Akku mit einer schwachen Zelle. Fällt sie beim Entladen unter **3,00 V** und liegt der Ladestand unter 25 %,
hebt die Bremse die Notstromreserve auf den Ladestand. Der Akku entlädt nicht weiter, das Haus nimmt den Rest aus dem
Netz.

- Frei gibt sie, sobald der Ladestand 3 Punkte darüber liegt, und bei Stromausfall.
- Danach stellt sie die Reserve von vorher zurück und sieht noch nach, ob sie stimmt. So lange, meist 5 bis 15 Minuten,
  macht „Reserve nachführen“ Pause.
- Änderst du die Reserve, während sie hält, gilt dein Wert als neuer Ausgangswert. Ist die Zelle noch zu tief, greift sie
  nach 1 bis 11 Minuten neu ein und stellt am Ende auf deinen Wert zurück. Willst du trotzdem weiter entladen, stelle die
  Stufe auf „Aus“ oder „Nur beobachten“.
- Die Reserve von vorher merkt sie sich im Helfer „Akku Entlade-Bremse Merker“ (mindestens 60 Zeichen). Fehlt er oder
  ist er zu kurz, greift sie nicht ein und schreibt den Grund auf die Seite „Aktivität“. Geht der Merker während eines
  Eingriffs verloren, gibt sie trotzdem frei, kennt den alten Wert aber nicht: Dann steht auf der Seite „Aktivität“,
  dass du die Reserve von Hand einstellen musst.
- Alle 14 Tage darf der Akku einmal ganz leer werden. Sonst stimmt der Ladestand des BMS unten nicht mehr.
- Sie arbeitet mit der Notstromreserve. Ohne eingerichteten Notstrom hält der Wechselrichter sie nicht (an einer
  Anlage gesehen, [Voraussetzungen](#voraussetzungen)).

## Kalibrierhilfe

Das BMS stellt seinen Ladestand nach, wenn die tiefste Zelle bei kleinem Strom langsam durch einen Spannungsbereich
läuft. Nachts zieht das Haus meist zu viel. Die Kalibrierhilfe begrenzt deshalb zwischen 02:00 und 10:00 und unter 30 %
Ladestand die Entladeleistung auf wenige hundert Watt. Den Rest nimmt das Haus aus dem Netz.

Nach einem vollständigen Durchgang macht sie 3 Tage Pause. Sie **hilft nur**, erzwingen lässt sich die Kalibrierung
nicht. Zellspannungen außerhalb von 2,5 bis 4,0 V zählen nicht. Ob es geklappt hat, steht im BMS-Log. Die Vorgabe
„Durchgang fertig unter“ 3,14 V passt für HVS und HVM. Hast du für die HVM früher 3,17 V eingetragen, stell wieder 3,14 V
ein.

Nimmt der Wechselrichter die Entladeleistung 10 Minuten lang nicht an, meldet sie das einmal. Der Akku entlädt dann ohne
diese Grenze, und der Durchgang zählt nicht.

Hast du eine Zelle, die schon unter 2,9 V fällt? Dann lass sie aus.

## Winter-Schonung

Für den Winter mit wenig PV und einem schwachen Modul. Liegt der Akku fast leer (bis 5 %) und die tiefste Zelle 6
Stunden lang unter 3,00 V, lädt sie über Laden & Halten auf 10 % und hält das 24 Stunden. Ist eine Entladesperre vom letzten
Laden & Halten noch nicht gelöst, wartet sie darauf.

**Noch an keiner Anlage gelaufen.** Ob langes Liegen fast leer der Zelle schadet und ob 10 % helfen, kann nur der
Hersteller sagen. Läuft eine Reklamation, frag vorher dort.

## Ausgleichs-Halten

Für einen Turm, in dem ein Modul den anderen hinterherhinkt. Das BMS gleicht am besten aus, wenn der Akku in einem
bestimmten Bereich ruht.

1. Um 17:00, nur unter 45 % Ladestand: Laden auf **80 %**.
2. Das Haus entlädt ihn auf **70 %**. Dort hält er bis 12:00 am nächsten Tag.
3. Danach steht die Stufe wieder auf „Beobachten“. Jeder Durchgang braucht ein neues „Aktiv“.

Beide Werte stellst du im Dialog in ganzen Prozent ein. Das **Fenster** (Ziel zum Halten) liegt mindestens 5 % unter dem
oberen Ziel. Im Zweifel etwas höher wählen: Liegt es zu tief, gleicht das BMS gar nicht mehr aus. Ist schon gesenkt, gilt
eine Änderung erst beim nächsten Durchgang.

Es bricht ab, wenn eine Zelle zu hoch oder zu tief kommt, und endet früher, wenn alles ausgeglichen ist. Ob ein Modul
hinterherhinkt, prüft es erst nach 20 Minuten im Fenster. Auch bei einem gesunden Akku lädt es also vorher aus dem Netz auf
80 %. Wie viel es am Rückstand ändert, ist nicht nachgemessen.

### Ziel selbst suchen (experimentell)

Ab Werk aus, noch an keiner Anlage gelaufen. Du schaltest es im Dialog „Ausgleichs-Halten“ ein. Statt auf ein festes Ziel
zu senken, vergleicht 2.0 beim Entladen jede Minute die Module. Liegt eines 3 Minuten lang mindestens 15 mV unter den
anderen seines Turms, hält der Akku dort, aber mindestens 5 % unter dem oberen Ziel, also höchstens bei 75 %. Findet es bis
65 % nichts, endet der Durchgang.

**So testest du es:** Suche einschalten, im Menü „Aktiv“ und in der Karte „Beobachten“ wählen. Läuft noch die alte
Automation, schalte sie vorher aus, sonst kann die Zeile auf der Seite „Aktivität“ fehlen. Warte, bis der Akku einmal
von selbst durch 80 bis 65 % entlädt. Auf der Seite „Aktivität“ steht dann eine dieser Zeilen:

| Zeile | Bedeutung |
| --- | --- |
| „würde hier anhalten …: Ziel 72 %“ | Die Suche findet an deinem Akku ein Fenster. |
| „hätte bis 65 % kein Fenster gefunden“ | Kein Modul hinkte deutlich genug hinterher, soweit die Zellwerte lesbar waren. |
| „hätte nicht suchen können“ | Unten bei 65 % waren die Zellwerte der Module nicht lesbar. |

Kam der Akku von 100 %, kann ein echter Durchgang anders ausfallen.

- **Nicht belegt:** Wie viel mehr das bringt als ein festes Ziel, ist nur gerechnet. 15 mV und 3 Minuten stammen aus den
  Aufzeichnungen einer einzigen Anlage. Hinkt nur eine Zelle statt eines ganzen Moduls, findet die Suche nichts.
- **Voraussetzung:** mindestens zwei Module je Turm und die Zellspannungen aus byd_hvs. Das Ausgleichs-Halten muss denselben
  Ladestand-Sensor benutzen wie die Akku-Steuerung. Ist das Feld „Ladestand (%)“ im Dialog leer oder steht dort derselbe
  Sensor, ist das so. Sind es zwei verschiedene, meldet 2.0 das unter **Einstellungen → Reparaturen**, sobald auch Laden &
  Halten in 2.0 an und die alte Automation dafür aus ist. Steht das Ausgleichs-Halten in der Karte auf „Aus“, kommt der Hinweis
  nicht. Läuft noch eine alte Automation für eine der beiden Funktionen, sieh selbst nach: Auch sie muss denselben benutzen.
  Das gilt auch ohne „Ziel selbst suchen“: Schon 1 Punkt Unterschied kann genügen, und der Durchgang kommt nicht ins Fenster
  oder bricht ab.
- **Lädt der Akku zwischendurch** (Sonne), zählt der Abstand nicht. Danach sucht 2.0 erst weiter, wenn der Ladestand wieder
  so tief ist wie davor. Dass er lädt, sieht 2.0 an der Akku-Leistung aus dem Dialog „Laden & Halten“.
- **Angehalten wird nur, wenn der angezeigte Ladestand gerade gefallen ist.** Bleibt die Anzeige stehen, hält die Suche nicht
  an: Ein Ziel über dem echten Stand könnte den Akku aus dem Netz laden. Kommt der Ladestand nur in ganzen Prozent, hält sie
  darum im Modell bis 1 % tiefer an.
- **Lass das Abfrageintervall in 2.0 bei 30 s.** Kommen die Werte nur alle 10 Minuten, hält die Suche umso tiefer an, je mehr das Haus
  braucht: im Modell (12,8 kWh) bei 400 W um 1 bis 2 %, bei 1 kW um 1 bis 3 %, bei 2 kW um 2 bis 4 %, bei 3 kW um 3 bis 7 %.
  Darüber hält sie oft, ab etwa 4 kW immer erst an der unteren Grenze (65 %). Bei einem kleineren Akku ist das schon bei
  weniger Verbrauch so.
- **Läuft die Anzeige dem Akku hinterher,** erkennt die Suche das nicht. Hinkt schon der Wert des BMS nach, rechnet in der Regel
  auch der Wechselrichter damit und lädt nicht nach. Hinkt er nur in Home Assistant nach, etwa ein geglätteter Sensor, liegt
  das Ziel über dem echten Stand, und der Wechselrichter kann nachladen. Nimm dafür also keinen geglätteten Sensor.
- **Zellwerte 15 Minuten nicht lesbar:** Dann gilt ein festes Ziel, der mittlere der letzten drei gefundenen Werte, sonst
  das „Fenster“, aber nie mehr als der angezeigte Ladestand. Als nicht lesbar gelten sie auch, wenn sie sich in einem Turm
  30 Minuten lang nicht ändern. Schaltest du die Suche mitten im Durchgang aus, gilt immer das „Fenster“.
- **Auch das feste Ziel kommt erst,** wenn der angezeigte Ladestand etwa 0,5 % tiefer fällt als bisher in diesem Durchgang.
  Hat die Sonne zwischendurch geladen, hält der Akku darum womöglich tiefer als am „Fenster“.
- **Einzelne falsche Werte:** Liegt der Ladestand beim Senken plötzlich mehr als 3 % unter dem Ziel, etwa bei 0 %, gilt das
  erst, wenn sich der Wert 15 Minuten lang nicht ändert. Stellt das BMS seinen Ladestand wirklich so viel tiefer, kann der
  Wechselrichter aus dem Netz nachladen, bis er die Reserve wieder erreicht hat.
- **Lücken:** War 2.0 eine Weile aus oder fällt der Ladestand um mehr als 4 % auf einmal, hält die Suche erst an, wenn er danach
  noch einmal fällt. Nur an der unteren Grenze entscheidet sie gleich in der nächsten Minute. War Home Assistant selbst aus
  und zeigt der Sensor danach noch einen alten Wert, kann das Ziel zu hoch liegen. Dann lädt der Wechselrichter womöglich
  kurz aus dem Netz.

## Reserve nachführen

Für den Winter: Der Akku soll eine Reserve behalten, z. B. 40 %, ohne dass der Wechselrichter sie aus dem Netz nachlädt.
Das tut er nämlich, sobald der Ladestand unter die Reserve sinkt. Und der sinkt von selbst: bei der HVS um rund 3 Punkte
am Tag (an einer Anlage gemessen), bei der HVM vermutlich um weniger. Von 40 auf 5 % dauert das bei der HVS also rund
zwölf Tage.

- Bis zum **Startwert** wird normal entladen.
- Darunter senkt die Funktion die Reserve Punkt für Punkt mit, bis zur **Untergrenze**.
- Nach dem Einschalten, oder wenn du den Startwert höher stellst, dauert es 10 bis 15 Minuten, bis die Reserve steigt. So
  lange entlädt der Akku noch. Liegt er dann schon unter dem Startwert, hält er beim aktuellen Ladestand.
- Lädt die Sonne wieder über den Startwert, geht die Reserve dorthin zurück.
- **Entlädt der Akku trotzdem weiter**, kommt eine Meldung, und die Karte zeigt 24 Stunden lang „Reserve hat nicht
  gehalten“ (nur auf „Aktiv“). Dafür muss der Ladestand unter der Reserve viel schneller sinken als durch den
  Eigenverbrauch des Akkus. Die Reserve sinkt trotzdem weiter mit. Was du prüfen kannst, steht
  [unten](#wenn-die-steuerung-nicht-tut-was-sie-soll).

**Zuerst testen**, welche Einstellung bei dir das Nachladen auslöst ([Testen](#testen)). Als Ladestand den des
Wechselrichters nehmen, nicht den von byd_hvs. Solange die Reserve hält, wird der Akku nie leer, und das BMS kalibriert
unten nicht.

**Notstrom eingerichtet?** Die Funktion arbeitet mit der Notstromreserve. Ohne eingerichteten Notstrom hält der
Wechselrichter sie nicht (an einer Anlage gesehen, [Voraussetzungen](#voraussetzungen)).

**Andere Wechselrichter:** Als Notstromreserve geht jede Zahl in %, nicht nur die von fronius_modbus. Entwickelt und
beobachtet ist die Funktion nur an einem Fronius GEN24, an anderen nie getestet.

- **Sungrow, SMA und GoodWe:** kein „Aktiv“, nur „Nur beobachten“. Ein Sungrow lädt aus dem Netz nach, sobald der
  Ladestand unter der Reserve liegt, laut einem Nutzerbericht mit voller Leistung. Diese Funktion hält die Reserve aber
  absichtlich knapp über dem Ladestand. SMA und GoodWe speichern die Reserve dauerhaft im Gerät und sind nicht für
  laufendes Schreiben gedacht. Erkennt 2.0 einen dieser Hersteller (am Namen der Zahl, an der Integration oder am Gerät),
  lässt der Dialog „Aktiv“ nicht zu. Erkennt 2.0 ihn nicht, gilt die Warnung trotzdem.
- **Andere:** „Aktiv“ erst nach dem Häkchen „Anderer Wechselrichter: Warnung gelesen“. Die Funktion schreibt an einer
  HVS rund 3-mal am Tag. Nimmt der Wechselrichter den Wert nicht an, versucht sie es 30 Minuten lang alle 5 Minuten,
  danach einmal je Stunde.
- „Nur beobachten“ schreibt nichts in den Wechselrichter. Die Seite „Aktivität“ zeigt, was die Funktion getan hätte.

## Lastspitzen

<img src="bilder/de/31-lastspitzen.png" width="420" alt="Lastspitzen">

Manche Netzbetreiber verrechnen die höchste Viertelstunde im Monat. Drei Teile, zwei Menüs:

- **Monatsspitze** (Menü Lastspitzen): zeigt die höchste Viertelstunde der letzten zwölf Monate. Gezählt wird auch, wenn
  die Karte auf „Aus“ steht. Jede neue Spitze wird sofort gesichert und übersteht so auch einen Absturz von Home Assistant.
- **Netzladen begrenzen** (Menü Lastspitzen): Beim Laden aus dem Netz bleiben Haus und Akku zusammen unter der
  Obergrenze.
- **Spitzen kappen** (Menü Netzziel): Wird der Akku leer, holt er schon vorher gleichmäßig etwas Strom aus dem Netz. So
  bleibt Vorrat für große Verbraucher.

Das Kappen kostet etwas mehr Strom. Es lohnt sich nur, wenn dein Netzbetreiber die Spitze verrechnet.

### Spitzen kappen ohne Web-Zugang

> **Experimentell und noch an keinem Wechselrichter getestet.** Auch mit Leistungspreis bringt es wenig: gerechnet null
> bis wenige Euro im Jahr.

„Spitzen kappen“ im Menü Netzziel braucht das Kunden-Passwort des Wechselrichters. Diese Funktion hat ein eigenes Menü
und kommt ohne aus, nur über Modbus:

- **Ladestand unter dem Vorrat** (Vorgabe 20 %): Sie sperrt das Entladen. Das Haus läuft aus dem Netz, der Rest im Akku
  bleibt für Spitzen.
- **Spitze:** Braucht das Haus länger als rund 40 Sekunden mehr als deine Obergrenze, gibt sie so viel frei, wie darüber
  liegt, in Schritten von 500 W. Danach sperrt sie wieder.
- **Ladestand 3 Punkte über dem Vorrat:** Sie löst die Sperre.

**Einrichten:**

1. **Akku-Steuerung** und **Lastspitzen** einrichten.
2. Den Text-Helfer anlegen, den die Funktion braucht: in der Karte „Akku-Steuerung“ bei **Lastspitzen** auf **Helfer
   anlegen** drücken (nur Admins). Von Hand geht es auch: **Einstellungen → Geräte & Dienste → Helfer → Helfer erstellen →
   Text-Eingabe**, Name „Akku Spitzen Modbus Merker“. Fehlt er, sagt es der Dialog.
3. Menü **Spitzen kappen ohne Web-Zugang**: Häkchen **Eingeschaltet** setzen, zuerst die Stufe „Nur beobachten“ wählen.
4. In der Karte die Stufe von **Lastspitzen** einschalten. Sie gilt für beide Funktionen zugleich: Steht sie auf „Aktiv“
   und das Menü auch, greift sie ein.

Alle anderen Funktionen haben Vorrang. Ist „Spitzen kappen“ über den Web-Zugang an, arbeitet sie nicht. Unter dem Vorrat
startet die Kalibrierhilfe nicht, das BMS stellt seinen Ladestand dann seltener nach.

> **Achtung:** Der Wechselrichter behält die Sperre, auch wenn Home Assistant ausfällt. Im Winter kann der Akku dann
> tagelang nichts liefern. Hast du Notstrom, stelle die Funktion nicht auf „Aktiv“: Ob der Akku bei einem Stromausfall
> trotz Sperre liefert, ist nicht geklärt.
>
> **Zum Ausschalten** zuerst das Häkchen wegnehmen, vier Minuten warten, dann die Stufe auf „Aus“. Hast du die Stufe
> zuerst ausgeschaltet, sagt dir ein Hinweis unter **Reparaturen**, wie du die Sperre löst.

## Einspeisen

<img src="bilder/de/32-einspeisen.png" width="420" alt="Einspeisen">

Speist zu einer festen Zeit mit fester Leistung ins Netz, bis der Akku den eingestellten Ladestand hat. Gedacht für
Sommerabende mit hohen Preisen. Bei einem festen Einspeisetarif bringt es kein Geld. Im Menü **Netzziel** kannst du eine
PV-Prognose eintragen. Dann speist es nur ein, wenn morgen genug Sonne kommt.

> **Spitzen kappen und Einspeisen:** Der Wechselrichter behält den eingestellten Wert, auch wenn Home Assistant ausfällt
> oder du die Stufe im Menü ausschaltest. Darum zum Beenden **zuerst in der Karte** beide Stufen auf „Aus“ stellen und
> eine Minute warten. Im Notfall: Karte → Eigenverbrauch → **Automatisch**.

Steht unter **Eigenverbrauch** schon ein eigener Zielwert, den 2.0 nicht gesetzt hat, warten beide. Nach 10 Minuten
meldet 2.0 das einmal. Sollen sie arbeiten, stell dort auf **Automatisch**.

## Eigenverbrauch

Normalerweise regelt der Wechselrichter am Zähler auf 0 W. Hast du einen **zweiten Speicher**, der das auch tut,
arbeiten beide manchmal gegeneinander. Dann hilft ein eigener Zielwert von z. B. 20 W Einspeisung. Ohne zweiten Speicher
brauchst du das nicht.

Der Teil steht nur in der Karte und hat keinen Menüpunkt. Nicht umstellen, während aus dem Netz geladen wird.

## Ladesperre (Modul nachrüsten)

Hält den Akku für den Einbau eines Moduls auf etwa 30 %, auch wenn die Sonne scheint. Einrichten: Menü **Laden &
Halten** → Abschnitt **Ladesperre beim Halten** → Stufe **Aktiv**. Gestartet wird sie in der Akku-Karte unter [Modul
nachrüsten](karten.md#modul-nachrüsten-oder-tauschen).

Am Ende löst 2.0 die Sperre, auch eine, die du schon vorher von Hand gewählt hast. Ist der Wechselrichter gerade nicht
lesbar, holt 2.0 das nach, sobald er wieder da ist, und versucht es alle 5 Minuten. Schalter und Ziel gehen sofort
zurück. Du kannst also gleich neu starten: Es gilt nur, was du für den neuen Lauf wählst.

**Fällt Home Assistant aus, bleibt das Laden gesperrt**, bis jemand den Steuermodus wieder auf `auto` stellt. Darum nur
für die Tage bis zum Einbau benutzen.

## Handbetrieb

Zum Probieren von Hand, z. B. direkt in fronius_modbus. Auf der Seite „Steuerung“ unten: **1 h** oder **4 h**. So lange
stellt die Akku-Steuerung Steuermodus und Leistung nicht zurück. Die anderen Funktionen laufen weiter. Danach gilt
wieder die normale Prüfung. Der Kasten erscheint nur für Admins und nur, wenn die Akku-Steuerung im Menü nicht auf „Aus“
steht.

## Meldungen: wohin?

Alle Funktionen melden dorthin, was du im Menü **Akku-Steuerung** unter **Meldung an** gewählt hast. Soll eine Funktion
woandershin melden, geht das im Menü **Meldungen**: je Funktion dein Handy, nur Home Assistant oder „Wie die
Akku-Steuerung“. Das gilt für Laden & Halten, Ladesperre, Vollladen, Reserve nachführen, Kalibrierhilfe, Lade-Grenze,
Netzziel, Spitzen kappen ohne Web-Zugang und Wochenbericht. Die anderen Funktionen schicken keine Meldungen.

Kommst du von 1.x und meldet dort eine Automation woandershin, steht das schon im Dialog. Es gilt erst, wenn du speicherst.

## Knöpfe in Meldungen

Für die Home-Assistant-App: Die Ankündigung des Vollladens bekommt **Heute nicht**, die Meldungen von Laden & Halten
bekommen **Jetzt beenden**.

1. Im Menü **Akku-Steuerung** unter „Meldung an“ dein Handy wählen.
2. Menü **Knöpfe in Meldungen**: eintragen, **wer** die Knöpfe benutzen darf. Ohne Eintrag wirken sie für niemanden.
   Stufe „Aktiv“.

Vom Sperrbildschirm lässt sich nur beenden oder aussetzen, nie etwas starten. Mit **Link in der Meldung** (z. B.
`/byd-akku/0`) öffnet ein Tipp auf die Meldung gleich deine Seite.

## Wochenbericht

Einmal pro Woche (Montag 09:00) eine Meldung: welche Funktion eingegriffen hat, wie oft das BMS kalibriert hat und wie
viel aus dem Netz geladen wurde. Mit einem Strompreis-Sensor auch, was es etwa gekostet hat. Ist nichts passiert, kommt
nichts.

## Wenn Home Assistant ausfällt

| Was gerade läuft | Folge |
|---|---|
| Laden & Halten (über Reserve), Entlade-Bremse, Reserve nachführen | Die Reserve bleibt stehen. Der Akku wird nur nicht weiter entladen. |
| Laden aus Netz | Der Wechselrichter lädt weiter, schlimmstenfalls bis 100 %. |
| Ladesperre, Entladesperre, Lade-Bremse, Lade-Grenze, Kalibrierhilfe, Spitzen kappen ohne Web-Zugang | Die Sperre oder Grenze bleibt stehen. |
| Spitzen kappen, Einspeisen | Der Wert bleibt stehen. Der Akku lädt oder entlädt weiter. |

Läuft Home Assistant wieder, räumt die Integration auf, auch nach einem Absturz: Jeden Eingriff sichert sie sofort. Nur
wenn genau in dieser Sekunde der Strom ausfällt, kann er vergessen sein. Sieh dann nach, ob der Speicher-Steuermodus auf
`auto` und die Notstromreserve auf ihrem alten Wert steht.

**Empfehlung: den Rückfall des Wechselrichters einschalten.** Die eingebaute Integration **Fronius** (nicht
fronius_modbus) kann das ab Home Assistant 2026.11: Geräte & Dienste → Fronius → ⋮ → **Neu konfigurieren** → „Die
Leistungs- und Akku-Begrenzungen zurücksetzen, falls Home Assistant stoppt“. Der Wechselrichter lässt Grenzen dann eine
Stunde nach dem Ausfall fallen.

- Gemessen ist das an einem GEN24 10.0 beim Netzladen: Es endete nach rund 60 Minuten. Bei den Sperren und Bremsen ist
  es nicht gemessen.
- Notstromreserve und Einspeisewert betrifft es nicht.
- Die Fronius-Integration danach **nicht deaktivieren**. Sonst springt der Steuermodus nach 60 Minuten auf `auto`, auch
  mitten im Laden.

## Wenn die BYD-Sensoren kurz ausfallen

Ab byd_hvs 0.9.0 sind nach jeder fehlgeschlagenen Abfrage alle BYD-Sensoren bis zur nächsten „nicht verfügbar“. Bis zu
**15 Minuten** überbrückt 2.0 das: Was läuft, läuft weiter, und nichts Neues beginnt. Danach endet es geordnet. Schaltest
du selbst etwas aus, gilt das sofort. Das trifft vor allem Anlagen, deren Ladestand vom BYD-Sensor kommt und nicht vom
Wechselrichter.

Laden & Halten braucht den Ladestand beim Start. Fehlt er, wartet es bis zu 3 Minuten, startet dann nicht und meldet das.
Stand vom Halten davor noch eine höhere Notstromreserve, stellt es sie dabei gleich zurück.

## Sicherheit

- **Erst beobachten, dann aktiv.** Jede Funktion ein paar Tage auf „Beobachten“ und die Seite „Aktivität“ ansehen.
- **Nach dem ersten echten Eingriff nachsehen:** Steht der Speicher-Steuermodus wieder auf `auto` und die
  Notstromreserve auf ihrem alten Wert?
- **Alles beenden:** Knopf **Alles zurücksetzen** am Gerät „BYD HVS/HVM Manager“ (Einstellungen → Geräte & Dienste, nur
  für Admins) oder in der Karte „Akku-Steuerung“ **Alles zurücksetzen …**. Die Karte zeigt vorher, was beendet und
  zurückgestellt wird, und danach, wie weit es ist. Beides beendet, was läuft, stellt jede Stufe „Aktiv“ auf „Aus“ (auch
  Netzladen nach Strompreis), beendet Laden & Halten und stellt den Modus auf **Automatik**. Lade-Bremse, Lade-Grenze
  und Entlade-Bremse bleiben, wie sie sind; „Nur beobachten“ auch. Jede Funktion räumt selbst auf, das dauert bis zu 5
  Minuten. Erst dann steht auf der Seite „Aktivität“ „Zurückgesetzt“. Das läuft in Home Assistant weiter, auch ohne
  offene Seite. Was du dabei wieder einschaltest oder neu startest, bleibt an, und „Aktivität“ nennt es am Ende. „Laden aus
  Netz“ und Laden & Halten gelten als neu gestartet, wenn sie davor mindestens 10 Sekunden aus waren. Die Karte zeigt das
  Ergebnis 30 Minuten lang, auch nach dem Neuladen der Seite. Den Wechselrichter stellt der Knopf nur über Funktionen auf „Aktiv“ zurück; sonst steht „Nicht alles
  zurückgesetzt: Wechselrichter“ auf der Seite „Aktivität“. Während Notstrom geht er nicht. Von Hand geht es so: Modus
  auf **Automatik**, Laden & Halten **Beenden**, die Stufen in der Karte auf „Aus“.
- Was kann nebeneinander laufen? Das regeln die Funktionen selbst: Laden & Halten startet nie doppelt, die Lade-Bremse
  geht vor, und im Akku-Modus „Laden aus Netz“ oder „Entladen“ halten die anderen still.
- **Auch in 1.x noch nicht oder kaum an einer Anlage gelaufen:** Winter-Schonung, Ausgleichs-Halten, Lade-Grenze,
  Spitzen kappen (mit und ohne Web-Zugang), Einspeisen, Vollladen tagsüber und die Entladesperre bei Stromausfall.

### Raten zurücksetzen

Nach manueller Steuerung bleiben beim GEN24 die Lade- und Entladeraten mitunter unter 100 % stehen. Dann lädt oder
entlädt der Akku nicht richtig, obwohl der Steuermodus auf `auto` steht. Abhilfe ist ein eigenes Skript. Es braucht die
eingebaute Integration **Modbus** mit einem Hub zum Wechselrichter:

```yaml
script:
  akku_raten_zuruecksetzen:
    alias: Akku – Raten zurücksetzen
    sequence:
      - action: modbus.write_register   # keine Vorgabe
        data: { hub: <HUB>, slave: <ID>, address: 40348, value: 0 }
      - action: modbus.write_register   # Entladerate 100 %
        data: { hub: <HUB>, slave: <ID>, address: 40355, value: 10000 }
      - action: modbus.write_register   # Laderate 100 %
        data: { hub: <HUB>, slave: <ID>, address: 40356, value: 10000 }
```

Die Adressen gelten für das Registerformat „int + SF“. Vorher mit der Modbus-Dokumentation von Fronius vergleichen. Das
Skript trägst du im Dialog **Akku-Steuerung → Erweitert → Skript nach „Automatik“** ein, bei den Bremsen und der
Kalibrierhilfe unter „Skript nach dem Lösen“.

## Testen

Am besten bei Tag und mit Blick auf die Karte.

**Akku-Steuerung:** Bei „Automatik“ den Speicher-Steuermodus von Hand auf `charge_from_grid` stellen. Nach spätestens 5
Minuten muss er wieder auf `auto` stehen, mit einer Meldung.

**Laden & Halten – vor dem Ernstfall:**

1. Halten ohne Laden: Ziel = jetziger Ladestand, „Halten bis“ in einer Stunde. Der Akku entlädt nicht mehr, das Haus
   nimmt den Strom aus dem Netz. Beenden: Die alte Reserve steht wieder da.
2. Laden und Halten: Ziel 5 bis 10 % höher, kurze Haltezeit.
3. **Stromausfall:** während des Haltens das Netz trennen. Der Akku muss das Haus versorgen. Nur, wenn du weißt, wie du
   dein Haus sicher trennst, sonst mit dem Installateur.

Mit Entladesperre denselben Test noch einmal machen, auch Punkt 3: einmal mit, einmal ohne laufendes Home Assistant.

| Funktion | Test |
|---|---|
| **Zeitplan** | Eine Zeit anlegen, die gleich beginnt, 30 Minuten dauert und 5 % über dem Ladestand liegt. Es muss von selbst starten und enden. |
| **Vollladen** | Den Helfer „Akku zuletzt voll“ 15 Tage zurückstellen (Uhrzeit nicht 00:00) und die Prüfzeit auf in 5 Minuten. „Laden aus Netz“ muss mit Ziel 100 % starten. Mit „Automatik“ abbrechen: Ziel, Leistung und Dauer wie vorher. |
| **Lade-Grenze** | Sonniger Vormittag: Der Akku lädt höchstens mit der Grenze. Abends steht der Steuermodus wieder auf `auto`. |
| **Entlade-Bremse** | Im Menü „Bremsen“ die Schwelle „Bremsen unter“ kurz über die tiefste Zelle stellen, während der Akku unter 25 % entlädt. Die Reserve muss steigen, der Akku stehen bleiben. Mit „Aus“ kommt die alte Reserve zurück. |
| **Sanftes Netzladen** | Eine Netzladung ab etwa 75 % begleiten. Bei 3,40 V muss die Leistung auf 1.200 W fallen. |
| **Reserve nachführen** | Nachts bei ruhendem Akku die Notstromreserve von Hand 3 Punkte über den Ladestand stellen. Lädt der Wechselrichter binnen 15 Minuten nach, passt die Funktion. Danach gleich zurückstellen. Lädt er nicht nach, passt sie bei dir nicht. Nicht bei Sungrow, SMA und GoodWe. |
| **Einspeisen** | Ein Fenster anlegen, das gleich beginnt, mit kleiner Leistung. Am Zähler muss die Einspeisung stehen, am Ende „Automatisch“. |
| **Ladesperre** | Tag mit PV-Überschuss: „Modul nachrüsten“ mit Ziel = jetziger Ladestand starten. Der Akku darf nicht mehr laden. Beenden: Alles steht wie vorher. |
| **Knöpfe** | Laden & Halten starten, in der Meldung „Jetzt beenden“ antippen. Es muss enden. |

Nach jedem Test die geänderten Werte zurückstellen.

## Wenn die Steuerung nicht tut, was sie soll

Schau zuerst unter **Einstellungen → Reparaturen** und auf der Seite **Aktivität** (in älteren Versionen von Home
Assistant **Logbuch**).

| Problem | Lösung |
|---|---|
| Reiter „Steuerung“ fehlt | fronius_modbus einrichten (im Test auch Kostal oder SMA) und die Seite neu laden. |
| „Helfer des Pakets fehlen“, oder unter Reparaturen „Helfer fehlen“ | Als Admin **Ansehen → Anlegen**. |
| Der Dialog lässt sich nicht speichern | Ein Feld ist leer. Die Meldung sagt, welches. |
| Knöpfe der Karte ändern nichts am Wechselrichter | Menü → Akku-Steuerung: Stufe „Aktiv“? |
| Reparaturen: „Vollladen: niemand lädt aus dem Netz“ | Das Vollladen steht auf „Aktiv“, die Akku-Steuerung nicht. Sie muss auch auf „Aktiv“, sonst schaltet niemand den Wechselrichter um. |
| „2.0 beobachtet nur – alte Automation an“ | Die alte Automation aus 1.x ausschalten. |
| „Laden aus Netz“ endet sofort | Das Ziel liegt unter dem Ladestand, oder die Höchstdauer ist zu kurz. |
| „Der Speicher-Steuermodus stand gleich nach der Korrektur wieder auf …“ | Ein zweites Programm schreibt über Modbus. Eines der beiden abschalten. |
| „Das Entladen ist seit 6 Stunden gesperrt“ | Etwas außerhalb von 2.0 hat gesperrt, oder die Sperre blieb nach einem Absturz stehen. Nicht gewollt: in der Karte **Zurücksetzen**, oder in fronius_modbus den Speicher-Steuermodus auf `auto` stellen. Gewollt, etwa während das Auto lädt: nichts tun. Mit Handbetrieb kommt die Meldung nicht. |
| „… wartet: Im Eigenverbrauch steht ein eigener Zielwert“ | Einspeisen und Spitzen kappen arbeiten nur, wenn der Eigenverbrauch auf „Automatisch“ steht. Siehe [Einspeisen](#einspeisen). |
| „Notstromreserve nicht gefunden“ | fronius_modbus braucht den Web-Zugang. |
| fronius_modbus: Anmeldung schlägt fehl, obwohl das Passwort stimmt | Firmware des Wechselrichters ansehen, siehe [Voraussetzungen](#voraussetzungen). Nach einem Update das Passwort der gewählten Rolle in der Fronius-Oberfläche neu setzen, Wechselrichter und Home Assistant neu starten, dann neu anmelden. Das Update allein reichte nicht bei jedem. |
| „Die Entladesperre vom letzten Lauf ist noch nicht gelöst“ | Der Wechselrichter nahm „auto“ nicht an. 2.0 versucht es alle 5 Minuten wieder. Ist fronius_modbus erreichbar? Danach Laden & Halten noch einmal starten. |
| „Die Notstromreserve wurde nicht auf … % gesetzt“ | Über 95 % nimmt der Wechselrichter den Wert womöglich nicht an: „Höchste Notstromreserve“ auf 95 %. Sonst Benutzer und Passwort in fronius_modbus prüfen. Die Meldung sagt, ob der Akku gerade nicht oder nach einem gesenkten Ziel zu hoch gehalten wird. 2.0 versucht es alle 15 Minuten wieder. Steht dort „Danach das Ziel noch einmal ändern“, tut es das nicht: Ziel dann selbst noch einmal ändern. |
| „Reserve hat nicht gehalten“, oder die Reserve sinkt alle 15 Minuten mit | Im Verlauf den Ladestand des Wechselrichters und die „Notstromreserve“ nebeneinander ansehen. **Ladestand unter der Reserve:** Der Wechselrichter hält sie nicht. Zuerst: Ist am Wechselrichter Notstrom (PV Point oder Full Backup) eingerichtet? Ohne hielt er sie an einer Anlage nicht, mit PV Point schon. Steht der Speicher-Steuermodus auf `auto`? Ändert eine Automation die Reserve? **Ladestand auf oder über der Reserve:** Menü → Reserve nachführen: Unter „Ladestand (%)“ steht ein Sensor, der tiefer liegt. Den des Wechselrichters eintragen. Bis das geklärt ist: Stufe „Aus“. |
| Lade-Bremse oder Lade-Grenze greift nicht | Nur im Akku-Modus „Automatik“, nur beim Laden aus PV, nur mit beiden Stufen auf „Aktiv“. |
| Lastspitzen: keine Balken | Menü → Lastspitzen muss an sein. Der erste Wert kommt nach einer vollen Viertelstunde. |
| Teil „Eigenverbrauch“ fehlt | fronius_modbus braucht den Web-Zugang. |
| „2.0 liest hier mehrere Helfer“ | In zwei Dialogen steht für dieselbe Aufgabe ein anderer Helfer. Überall denselben eintragen. |
