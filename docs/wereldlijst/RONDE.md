# De wekelijkse ronde: radar en wereldlijst

*PLAN #37.12, B90, B91. PO 2026-11-23: "Ja, de wereldlijst" (als vaste wekelijkse ronde).* Sinds de feed van Data Commons
stilstaat (B91), komen nieuwe factchecks uit de wereldlijst en de eigen checks. Elke maandagochtend zet een ingeplande taak
(`wereldlijst-ronde`, 6:00) de voorstellen van de week klaar; de PO kiest; daarna gaan ze mee in de volgende uitgave. Dezelfde
werkwijze als de eerste lijst van 2026-11-23, die de PO zonder opmerkingen goedkeurde.

**Sinds 2026-11-28 één ronde met de radar** (PO: "wil je voor mij de radar run en de wereldlijst samenvoegen tot 1 run?"):
de radar op X draait niet meer los op zondag, maar als stap 0 van deze ronde, en zijn kandidaten voor een eigen check staan
onderaan dezelfde keuzepagina. Eén keuzemoment voor de PO per week.

`<dag>` is de maandag van de ronde (`--tot`, standaard vandaag); de week loopt van zeven dagen ervoor tot en met die dag.

## Deel 1: de ronde (de ingeplande taak)

0. **De radar.** Start op de achtergrond (Bash, `run_in_background`): `python -m doublecheck.radarlijst ophalen && python -m
   doublecheck.hittewacht --log data/radar/hittewacht.log -- python -m doublecheck.radarlijst lijst` (~40 minuten: de
   nieuwste export van de Community Notes en de lijst van de week, lokaal, $0). Ga intussen door met stap 1 tot 5. Is de
   lijst klaar, lees dan de Engelse lijst (`data/radar/lijst/<dag van de export>-en.md`) en houd hoogstens twintig
   onderwerpen over met de maatstaf van B89: ertoe doen en internationaal (oorlog, gezondheid, verkiezingen, klimaat,
   migratie, wereldleiders, grote bedrijven, een verhaal dat terugkomt), met bereik, liefst met beeld of video, en nog door
   niemand gecheckt; weg gaan roddels over sterren, sport en amusement, en wat te Amerikaans of te klein is. Wat weg gaat:
   `python -m doublecheck.radarlijst weg <nummers> --taal en`. Wat een wereldlijst-voorstel al dekt, gaat ook weg.
   `weg` nummert de rest opnieuw: lees de lijst daarna opnieuw voor de nummers.
   Schrijf de overgebleven als `data/overzicht/<dag>/radar.json`: per onderwerp `sleutel` (`radar-<nummer in de lijst>`),
   `onderwerp` (één Engelse zin in **onze eigen woorden**, nooit de tekst van een note), `posts`, `notes`, `beeld`, `talen`,
   `eerst`, `links` (hoogstens drie, alleen `https://x.com/i/status/…`, nooit een link naar een note) en `waarom`. Andere
   velden weigert de pagina. Lukt de radar niet (geen export, geen net), dan de pagina zonder radar en dat melden.

1. **De opdrachten.** `python -m doublecheck.wereldlijst ronde` schrijft vier opdrachten in `data/overzicht/<dag>/`
   (`opdracht-europa.md`, `-amerikas`, `-midden-oosten-afrika`, `-azie`): de vaste opdracht van de eerste ronde
   (`doublecheck/wereldlijst_onderzoek.md`) met de week, het deel van de wereld, nuttige redacties en wat Factiz al heeft
   (de eigen checks en elke eerdere wereldlijst). Samen twintig voorstellen.
2. **De onderzoekers.** Vier onderzoekers tegelijk (Agent, `general-purpose`), elk met de tekst van één opdrachtbestand,
   letterlijk. Elk schrijft zijn voorstellen naar het bestand dat de opdracht noemt.
3. **De schaal.** `python -m doublecheck.wereldlijst schalen` zet bij elke check het woord van de schaal van het archief
   (onwaar, misleidend, deels-waar, waar, onbewezen, satire) dat de tabel van `verdicts` kent. Wat open blijft, zet de
   nakijker met de hand in het voorstel: het oordeel van de redactie op die schaal, nooit een eigen oordeel (DR2). Een
   bewerkt of uit zijn verband gehaald beeld is *misleidend*, een verzonnen bewering of citaat *onwaar*.
4. **Nalezen.** Open de pagina van elke check en bevestig het oordeelwoord, de datum, de titel en de link; klopt iets niet,
   verbeter het of laat de check weg (en zonder erkende check het voorstel). Geen zin van een redactie overgenomen; elke zin
   met het nummer van zijn check; geen link naar de post van een privépersoon; geen lange streep of uitroepteken.
5. **Nakijken.** `python -m doublecheck.wereldlijst nakijken` moet zonder fouten eindigen (de regels van het weekbestand,
   elke check in de week, geen dubbele sleutel). Haalt een deel van de wereld er minder dan vijf, dan is dat zo; nooit een
   voorstel dat de regels niet haalt.
6. **De pagina.** Wacht tot de radar klaar is (stap 0). `python -m doublecheck.wereldlijst pagina` schrijft `data/overzicht/<dag>/overzichten.html`. Publiceer die
   als nieuwe Artifact met `capabilities: {"db": {}}` en icon `globe`; de PO kiest per overzicht goed, twijfel of weg (de
   collectie `keuzes` van de pagina). Zet de link in `data/overzicht/<dag>/pagina.txt`.
7. **Melden en stoppen.** Meld de PO de link en per deel van de wereld wat erin zit, de kandidaten van de radar in een
   regel elk, en wat open of twijfelachtig bleef.
   Niet verder: geen weekbestand, geen vertaling, geen uitgave, niets op het Cloudflare-account.

## Deel 2: na de keuze van de PO (in een gewone sessie)

8. **De keuzes lezen.** Uit de collectie `keuzes` van de pagina in `pagina.txt` (ArtifactData, `list`), als
   `{sleutel: goed|twijfel|weg}` in `data/overzicht/<dag>/keuzes.json`. Een opmerking van de PO lees je mee.
9. **Het weekbestand.** `python -m doublecheck.wereldlijst akkoord --tot <dag> --keuzes data/overzicht/<dag>/keuzes.json
   --akkoord '<datum>, PO: "<haar woorden>"'` schrijft `content/wereldlijst/<dag>.json`: goed gepubliceerd, twijfel als
   concept, weg eruit. Dan `python -m doublecheck.wereldlijst controleren`.
9b. **De radar.** `wereldlijst.radar_gekozen(keuzes)` zegt welke kandidaten de PO koos (*Check schrijven*): per gekozen
    onderwerp een eigen check, met de opdracht `docs/radar-opdracht.md` (PLAN #37.10); twijfel vraag je eerst na. Het
    weekbestand neemt alleen de overzichten mee.
10. **Vertalen.** `python -m doublecheck.wereldvertaling plan|indienen|ophalen` (alle talen van de site; samen met de eigen
    checks hoogstens $5 per week).
11. **Uitgeven.** Met de volgende uitgave: `python -m doublecheck.uitrol voorbereiden`, en live alleen met een ja van de PO.
