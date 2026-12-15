# Simuladores XanaxSat

## `orbital_sim.py` — Simulador orbital

Gera 1.000+ objetos sintéticos distribuídos em LEO/MEO/GEO/HEO (proporções do
catálogo real: ~72% LEO, 15% MEO, 8% GEO, 5% HEO), propaga as órbitas e
publica posições em `xanaxsat.positions`.

```bash
python sim/orbital_sim.py --objects 1200 --duration 3600 --step 60
python sim/orbital_sim.py --objects 1200 --publish --nats-url nats://localhost:4222
```

Uso em teste de carga: com `--publish`, alimenta o pipeline completo
(fusion → track → alert → api) para validar 10.000+ trilhas simultâneas.

## `rf_sim.py` — Simulador RF

Gera cenários sintéticos (emissão de satélite ativo, jamming, ruído) e passa
pelo classificador de borda, imprimindo a classificação e confiança.

```bash
python sim/rf_sim.py --duration 60 --rate 2
```

Valida o `RfClassifier` (taxa de acerto esperada > 90% nos cenários gerados)
e serve de entrada para o `xanaxsat-edge` em modo lab/HIL.
