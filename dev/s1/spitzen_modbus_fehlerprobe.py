"""Fehlerprobe für S-1 „Spitzen kappen ohne Web-Zugang“ (Z-117).

  python3 dev/s1/spitzen_modbus_fehlerprobe.py            alle Änderungen
  FP_TEIL=2/4 python3 dev/s1/spitzen_modbus_fehlerprobe.py nur jede vierte, ab der dritten (zum Aufteilen auf mehrere Läufe)
"""
import os
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from fehlerprobe import probe  # noqa: E402

M = [
 # Auslöser, Ausführung
 ('sekunden=60, versatz=20)', 'sekunden=60, versatz=0)'),
 ('MODUS, MAX = "queued", 3', 'MODUS, MAX = "queued", 1'),
 ('AufZustand("stufe", (r.stufe, r.werte), nur_zustand=True)', 'AufZustand("stufe", (r.stufe,), nur_zustand=True)'),
 ('(r.modus, r.halten, r.handbetrieb) if e)', '(r.modus, r.halten) if e)'),
 ('(r.modus, r.halten, r.handbetrieb) if e)', '(r.modus, r.handbetrieb) if e)'),
 ('nur_zustand=True, dauer=10)', 'nur_zustand=True, dauer=3)'),
 ('            AufVorlage("notstrom", self._notstrom),\n', ''),
 ('            AufStart("start"),\n', ''),
 ('for e in (r.halten, r.halte_sperre, r.bremse, r.kalib, *r.backup) if e)', 'for e in (r.halten, r.halte_sperre, r.bremse, r.kalib) if e)'),
 ('for e in (r.halten, r.halte_sperre, r.bremse, r.kalib, *r.backup) if e)', 'for e in (r.halten, r.halte_sperre, r.bremse, *r.backup) if e)'),
 ('for e in (r.halten, r.halte_sperre, r.bremse, r.kalib, *r.backup) if e)', 'for e in (r.halten, r.halte_sperre, r.kalib, *r.backup) if e)'),
 ('for e in (r.halten, r.halte_sperre, r.bremse, r.kalib, *r.backup) if e)', 'for e in (r.halten, r.bremse, r.kalib, *r.backup) if e)'),
 # Bedingung beim Auslösen
 ('            if a.id in ("stufe", "start"):\n                return a\n', ''),
 ('float(soc) < s and w.zustand(r.steuermodus) == e.opt_auto', 'float(soc) <= s and w.zustand(r.steuermodus) == e.opt_auto'),
 ('w.jetzt().minute % 5 == 0 or _F_DA.search(t) is not None', 'w.jetzt().minute % 5 == 0'),
 ('w.jetzt().minute % 5 == 0 or _F_DA', 'w.jetzt().minute % 10 == 0 or _F_DA'),
 ('and not self._gestoppt(w) and ist_zahl(soc) and float(soc) < s + 3', 'and not self._gestoppt(w) and ist_zahl(soc)'),
 ('<= max([zahl(m[1] if m else 2000, 2000), 500]))', '<= 99999)'),
 ('return a if m is None or str(w.jetzt().month) in', 'return a if str(w.jetzt().month) in'),
 # Einstellungen
 ('and ganz(werte.get("ka", 0), 0) != 1', ''),
 ('return min([max([zahl(wert, 20), 10]), 50])', 'return max([zahl(wert, 20), 10])'),
 ('return min([max([zahl(wert, 20), 10]), 50])', 'return min([zahl(wert, 20), 50])'),
 ('MONATE = [1, 2, 3, 10, 11, 12]', 'MONATE = [1, 2, 3, 10, 11]'),
 ('2000), 50000]), 500, monatsspitze])', '2000), 50000]), 500])'),
 ('2000), 50000]), 500, monatsspitze])', '2000), 50000]), 1000, monatsspitze])'),
 ('w.jetzt().strftime("%y%m")', 'r"\\d{4}"'),
 ('monatsspitze = runden(kw * 1000) if 0 < kw < 100 else 0', 'monatsspitze = runden(kw * 1000)'),
 # Warten vor einer Spitze
 ('self._gestoppt(w) or self._insel(w)), 40)', 'self._gestoppt(w) or self._insel(w)), 5)'),
 ('fertig = yield Warte(lambda: (st(r.stufe) != a_stufe or not self._ein(w)', 'fertig = yield Warte(lambda: (not self._ein(w)'),
 ('or st(r.handbetrieb) != a_hand or self._gestoppt(w) or self._insel(w)), 40)', 'or st(r.handbetrieb) != a_hand or self._insel(w)), 40)'),
 ('            gewartet = not fertig\n', '            gewartet = True\n'),
 # Merker
 ('m_f = m_f if jetzt - m_f < 1800 else 0', 'm_f = m_f if jetzt - m_f < 600 else 0'),
 ('SICHER_S = 150', 'SICHER_S = 0'),
 ('SICHER_S = 150', 'SICHER_S = 100'),
 # Sensoren
 ('(w.jetzt() - gemeldet).total_seconds() < 3600', '(w.jetzt() - gemeldet).total_seconds() < 99999'),
 ('p = watt(w, r.leistung) if', 'p = zahl(st(r.leistung)) if'),
 ('netz = watt(w, r.netzleistung) if', 'netz = zahl(st(r.netzleistung)) if'),
 ('bedarf = netz + p\n', 'bedarf = netz\n'),
 ('bedarf = netz if netz is not None and m_s == "an" and m_m == "r" and p_kurz else None', 'bedarf = None'),
 ('bedarf = netz if netz is not None and m_s == "an" and m_m == "r" and p_kurz else None',
  'bedarf = netz if netz is not None and m_s == "an" and m_m == "r" else None'),
 ('bedarf = netz if netz is not None and m_s == "an" and m_m == "r" and p_kurz else None',
  'bedarf = netz if netz is not None and m_s == "an" and p_kurz else None'),
 ('soll = math.ceil((bedarf - grenze) / 500) * 500', 'soll = math.floor((bedarf - grenze) / 500) * 500'),
 ('            soll = int(min([soll, maxw]))', '            pass'),
 ('st(x) == "unavailable" and self._seit(w, x) < 900]', 'st(x) == "unavailable"]'),
 ('st(x) == "unavailable" and self._seit(w, x) < 900]', 'False]'),
 # Gründe zum Lösen
 ('elif stufe != AKTIV and not (m_s == "beob" and stufe == BEOBACHTEN) and r.stufe not in helfer_weg:', 'elif stufe not in (AKTIV, BEOBACHTEN) and r.stufe not in helfer_weg:'),
 ('elif stufe != AKTIV and not (m_s == "beob" and stufe == BEOBACHTEN) and r.stufe not in helfer_weg:',
  'elif stufe != AKTIV and not (m_s == "beob" and stufe == BEOBACHTEN):'),
 ('elif not an and r.werte not in helfer_weg:', 'elif not an:'),
 ('elif an and monat not in monate:', 'elif False:'),
 ('        elif hand:\n            ende', '        elif False:\n            ende'),
 ('elif halten and seit(r.halten) >= 300:', 'elif halten:'),
 ('elif halten and seit(r.halten) >= 300:', 'elif halten and seit(r.halten) >= 3000:'),
 ('elif soc is None and not soc_kurz:', 'elif soc is None:'),
 ('elif soc is None and not soc_kurz:', 'elif False:'),
 ('elif netz is None and not netz_kurz:', 'elif netz is None:'),
 ('elif netz is None and not netz_kurz:', 'elif False:'),
 ('elif soc is not None and soc >= vorrat + 3:', 'elif soc is not None and soc >= vorrat:'),
 ('elif soc is not None and soc >= vorrat + 3:', 'elif soc is not None and soc > vorrat + 3:'),
 # Wem gehört der Steuermodus?
 ('elif halte_sperre and wr != e.opt_grenze:', 'elif halte_sperre:'),
 ('elif halte_sperre and wr != e.opt_grenze:', 'elif False:'),
 ('elif kalib and wr == e.opt_grenze:', 'elif False:'),
 ('elif modus_fremd and not eigen:\n            fremd', 'elif modus_fremd:\n            fremd'),
 ('elif not eigen and wr != e.opt_auto:', 'elif False:'),
 ('vorrang = not notstrom and (', 'vorrang = ('),
 ('min([seit(r.modus), seit(r.steuermodus)]) < 60', 'seit(r.modus) < 20'),
 ('min([seit(r.modus), seit(r.steuermodus)]) < 60', 'False'),
 ('seit(r.halte_sperre) < 600))', 'seit(r.halte_sperre) < 6))'),
 # Beginn
 ('elif fehlende:\n', 'elif False:\n'),
 ('elif m_s == "" and eigen and modus == AUTOMATIK and not (halten or halte_sperre or bremse or kalib):', 'elif m_s == "" and eigen:'),
 ('elif m_s == "" and eigen and modus == AUTOMATIK and not (halten or halte_sperre or bremse or kalib):', 'elif False:'),
 ('seit(r.steuermodus) >= 60 and modus == AUTOMATIK', 'modus == AUTOMATIK'),
 ('and seit(r.modus) > 120 and', 'and'),
 ('and seit(r.halten) >= 300 and', 'and'),
 ('and not hand and not notstrom and _NETZZIEL_DA', 'and not notstrom and _NETZZIEL_DA'),
 ('and _NETZZIEL_DA.search(st(r.netzziel)) is None', ''),
 ('_NETZZIEL_DA = re.compile(r\'"w" *: *-?[1-9]\')', '_NETZZIEL_DA = re.compile(r\'"w" *:\')'),
 ('and (m_s == "beob" or seit(r.merker) >= 300))', ')'),
 ('and (m_s == "beob" or seit(r.merker) >= 300))', 'and seit(r.merker) >= 300)'),
 # Regeln
 ('pause = m_m == "r" and', 'pause = False and'),
 ('jetzt - n_u >= 115', 'jetzt - n_u >= 30'),
 ('jetzt - n_u >= 115', 'jetzt - n_u >= 175'),
 ('n_u = (m_u if m_u > 0 else jetzt) if weniger else', 'n_u = jetzt if weniger else'),
 ('and (m_s == "beob" or wr == e.opt_sperren) else "r"', 'else "r"'),
 ('elif (p is None and not p_kurz) or', 'elif p is None or'),
 ('elif (p is None and not p_kurz) or', 'elif'),
 ('a.id == "takt" and alter >= 59 and', 'a.id == "takt" and'),
 ('(soll > m_w or lange_weniger)', '(soll != m_w)'),
 # Was ist zu tun?
 ('elif wr == e.opt_auto and wr_zeit > m_t:', 'elif False:'),
 ('elif wr == e.opt_auto and wr_zeit > m_t:', 'elif wr == e.opt_auto:'),
 ('(n_m == "k" and abs(zahl_wert - n_w) > 60)', 'False'),
 ('tat = "" if vorrang else "loesen"', 'tat = "loesen"'),
 ('elif grund is not None or wr != e.opt_auto or (stufe == AKTIV and a.id == "takt"):', 'elif grund is not None or wr != e.opt_auto:'),
 ('elif hindernis is not None and a.id in ("stufe", "start") and stufe == AKTIV and an:', 'elif hindernis is not None and stufe == AKTIV and an:'),
 # Lösen
 ('if notstrom:\n            return True', 'if False:\n            return True'),
 ('w.zustand(r.halte_sperre if wr == e.opt_sperren else r.kalib) == "on":', 'w.zustand(r.halte_sperre if wr == e.opt_sperren else None) == "on":'),
 ('w.zustand(r.halte_sperre if wr == e.opt_sperren else r.kalib) == "on":', 'w.zustand(None if wr == e.opt_sperren else r.kalib) == "on":'),
 ('self._seit(w, r.modus) >= 60):', 'True):'),
 ('or self._seit(w, r.halte_sperre) >= 600)', 'or True)'),
 ('or self._seit(w, r.halte_sperre) >= 600)', ')'),
 ('frei_w = int(min([e.freigabe, maxw])) if maxw > 0 else int(e.freigabe)', 'frei_w = int(e.freigabe)'),
 ('yield Pause(2)\n', 'yield Pause(5)\n'),
 ('yield Warte(lambda: st(r.steuermodus) not in fest, i * 10)', 'yield Warte(lambda: st(r.steuermodus) not in fest, 10)'),
 ('for i in (1, 2, 3):\n                if self._darf_loesen', 'for i in (1, 2):\n                if self._darf_loesen'),
 ('if e.skript and st(r.steuermodus) == e.opt_auto and st(r.halte_sperre) != "on":', 'if e.skript:'),
 ('if sicher and st(r.steuermodus) not in fest:', 'if st(r.steuermodus) not in fest:'),
 ('if m_f == 0 and self._darf_loesen(w, notstrom):', 'if self._darf_loesen(w, notstrom):'),
 ('if m_f == 0 and self._darf_loesen(w, notstrom):', 'if m_f == 0 and st(r.steuermodus) != e.opt_auto:'),
 # Stellen
 ('            if m_s != "an":  # am Beginn den Merker gleich sichern, noch vor dem ersten Befehl\n                yield SICHERN\n', ''),
 ('            if m_s != "an":  # am Beginn', '            if True:  # am Beginn'),
 ('if st(r.steuermodus) != ziel_wr and self._noch_frei(w):', 'if st(r.steuermodus) != ziel_wr:'),
 ('yield Warte(lambda: st(r.steuermodus) == ziel_wr or not self._noch_frei(w), i * 10)', 'yield Warte(lambda: st(r.steuermodus) == ziel_wr, i * 10)'),
 ('return (w.zustand(r.stufe) == AKTIV and self._ein(w) and w.zustand(r.modus) == AUTOMATIK', 'return (w.zustand(r.stufe) == AKTIV and w.zustand(r.modus) == AUTOMATIK'),
 ('return (w.zustand(r.stufe) == AKTIV and self._ein(w) and w.zustand(r.modus) == AUTOMATIK', 'return (self._ein(w) and w.zustand(r.modus) == AUTOMATIK'),
 ('return (w.zustand(r.stufe) == AKTIV and self._ein(w) and w.zustand(r.modus) == AUTOMATIK', 'return (w.zustand(r.stufe) == AKTIV and self._ein(w)'),
 ('(e.opt_auto, e.opt_sperren, e.opt_grenze) and not self._gestoppt(w) and not self._insel(w))', '(e.opt_auto, e.opt_sperren, e.opt_grenze) and not self._insel(w))'),
 ('(e.opt_auto, e.opt_sperren, e.opt_grenze) and not self._gestoppt(w) and not self._insel(w))', '(e.opt_auto, e.opt_sperren, e.opt_grenze) and not self._gestoppt(w))'),
 ('            yield Warte(lambda: n_m == "r" or st(r.steuermodus) != e.opt_grenze or ist_zahl(st(r.entladegrenze)), 10)\n', ''),
 ('s_w = int(max([min([n_w, s_max]) if s_max > 0 else n_w, 500]))', 's_w = int(max([n_w, 500]))'),
 ('and (s_w != n_w or s_t - jetzt > 2):', 'and False:'),
 ('and not passt() and self._noch_frei(w):', 'and not passt():'),
 ('for _i in (1, 2, 3):', 'for _i in (1, 2):'),
 ('elif noch_frei:\n', 'else:\n'),
 ('"f": m_f if m_f > 0 else jetzt,', '"f": jetzt,'),
 ('**({"w": s_w} if ist_wr == ziel_wr else {})})', '})'),
 ('if n_m == "k" and st(r.steuermodus) == e.opt_grenze and self._noch_frei(w):', 'if False:'),
 ('if m_f == 0:  # Logbuch und Meldung', 'if True:  # Logbuch und Meldung'),
 # Rest
 ('        elif tat == "weg":\n            yield merke({})\n', ''),
 ('**({"u": n_u} if n_u > 0 else {}),', ''),
 ('        if m_s == "an" and _S_AN.search(st(r.merker)) is None:\n            yield SICHERN\n', ''),
 ('merke({**merker, "f": jetzt})', 'merke({"s": "an", "m": m_m, "f": jetzt})'),
 # Texte
 ('zusatz = "" if m_m == "r" or beginnt else', 'zusatz = "" if m_m == "r" else'),
 ('zusatz = "" if m_m == "r" or beginnt else tl["ruhe_p"] if p is None else', 'zusatz = "" if m_m == "r" or beginnt else'),
 ('werte = {"stufe": helferwert(werte["stufe"], lang)}', 'pass'),
 ('werte = {"modus": helferwert(werte["modus"], lang)}', 'pass'),
 # nur in 2.0: Schalter und Vorrat aus dem Dialog
 ('return self.e.ein if self.e.ein is not None else', 'return True if self.e.ein else'),
 ('return self.e.ein if self.e.ein is not None else', 'return self.e.ein if self.e.ein else'),
 ('or (e.ein is True and w.gibt_es(r.werte) and text.strip() in ("", "unknown", "{}"))', ''),
 ('text.strip() in ("", "unknown", "{}"))', 'True)'),
 ('vorrat = _vorrat(e.vorrat if e.vorrat is not None else werte.get("s", 20))', 'vorrat = _vorrat(werte.get("s", 20))'),
 ('        if e.vorrat is not None:\n            s = _vorrat(e.vorrat)\n        else:', '        if True:'),
]

# Änderungen ohne sichtbaren Unterschied (Begründung je Zeile)
GLEICHWERTIG = {
    # Dieselbe Frage stellt ``_darf_loesen`` vor jedem Befehl noch einmal: Der Lauf „loesen“ schreibt dann nichts
    ('seit(r.halte_sperre) < 600))', 'seit(r.halte_sperre) < 6))'),
    # gewartet ist nur wahr, wenn der Steuermodus vor und nach den 40 s auf der Sperre stand
    ('and (m_s == "beob" or wr == e.opt_sperren) else "r"', 'else "r"'),
}

if __name__ == "__main__":
    teil = os.environ.get("FP_TEIL")
    if teil:
        k, n = (int(x) for x in teil.split("/"))
        M = M[k::n]
    sys.exit(0 if probe("spitzen_modbus_kern.py", "spitzen_modbus_s1.py", M, GLEICHWERTIG) else 1)
