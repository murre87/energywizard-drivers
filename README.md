# energywizard-drivers

Drivrutinerna till [EnergyWizard](https://github.com/murre87/energywizard): bil, laddbox, värmepump, sol, batteri och spabad (Easee, SolarEdge, Gecko, Ferroamp, Huawei, Nibe, myUplink, HeishaMon m.fl.). Licens: AGPL-3.0, som resten av EnergyWizard.

Det här är steg 5c av uppdelningen av EnergyWizard (planen finns i Core: `docs/uppdelning/PLAN.md`).

## Hur Core använder det här repot

- **Core äger releasen.** `release-manifest.json` i Core pekar ut exakt vilken version (tagg och commit) av det här repot som ingår, och Core bygger in den i sin image (`smartbox/drivers/`). Användare uppdaterar aldrig drivrutinerna för sig.
- **Så når en drivrutin resten av EnergyWizard:** bara genom `drivers/host.py`. En drivrutin importerar aldrig Cores moduler direkt. Det som får användas står i `SURFACE` i `host.py`, och testerna här kräver att drivrutinerna använder exakt det.
- **Utan Core:** testerna binder en falsk värd (`host.bind(homeassistant=FakeHA(), ...)`), så drivrutiner kan utvecklas och testas utan EnergyWizards motor.

## Att ändra en drivrutin

1. Ändra här, med test. CI måste vara grön.
2. Höj `VERSION` (X.Y.Z), i samma PR eller en egen. När den är mergad till main kör flödet `tagga` testerna och skapar taggen `vX.Y.Z` och en release. Ingen behöver tagga för hand.
3. Öppna en PR i Core som höjer versionen i `release-manifest.json` och kör `python scripts/sync_drivers.py` (hämtar den taggade versionen in i Core). Core:s CI kör hela testsviten mot den nya versionen.

En ändring räknas som levererad först när Core-PR:en är mergad. Behöver en ändring både en ny värdfunktion i Core och en drivrutin: lägg först till värdfunktionen i Core (valfri, bakåtkompatibel), därefter använder drivrutinen den.

## Egna FTW-drivrutiner

Sourcefuls Lua-drivrutiner följer med Core (`smartbox/ftw_drivers/`). En installation kan dessutom lägga egna `.lua`-filer i mappen som `EW_FTW_USER_DRIVERS` pekar ut (som HA-tillägg `addon_configs/<slug>/ftw_drivers`) och välja dem som `ftw.driver` utan ny release. En inbyggd drivrutin med samma namn går före, länkar och filer över 1 MB hoppas över, och styrning kräver `control_unverified: true`. Lua-sandlådan i `lua_host.py` stänger ute filer, processer, `load` och all åtkomst till Python.

## Tester

```
pip install -r requirements-test.txt
python -m pytest
```
