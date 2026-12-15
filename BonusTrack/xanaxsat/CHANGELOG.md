# Changelog — XanaxSat

Formato baseado em [Keep a Changelog](https://keepachangelog.com/pt-BR/1.1.0/).

## [0.1.0] — Piloto (Fase 1)

### Adicionado
- Arquitetura em camadas integrada ao BioMapSatWeb e ao BRLIA-Sovereign-Cloud (`docs/architecture.md`).
- Protocolo de pacotes, tópicos NATS, OpenAPI e pseudocódigos de fusão/correlação (`docs/protocol.md`).
- Plano de segurança: PQC (Kyber/Dilithium), PKI soberana, geo-fencing, ledger merkle (`docs/security.md`).
- Plano de integração: BRLIA, BioMapSatWeb, SGDC, CBERS, sensores de superfície, SDRs/chips (`docs/integration.md`).
- Governança: regras de origem, cooperação Índia/Mercosul, auditoria STF (`docs/governance.md`).
- Roadmap faseado 0–36 meses (`docs/roadmap.md`).
- Firmware de borda: `firmware/edge-agent` (agente Python, driver SDR, interface FPGA, classificador RF) e esqueleto RTL `firmware/fpga/sdr_pipeline.v`.
- Microsserviços: `xanaxsat-catalog`, `-track`, `-fusion`, `-ai`, `-alert`, `-audit`, `-api` (+ `-edge` em firmware/), com Dockerfiles.
- Portal React: `XanaxSatDashboard` (CesiumJS), `OrbitalCatalog`, `AlertsPanel`, `api.js`.
- Manifests Kubernetes (`deploy/k8s/`) e ambiente local (`deploy/docker-compose.yaml`).
- Simuladores: `sim/orbital_sim.py` (1200+ objetos LEO/MEO/GEO/HEO), `sim/rf_sim.py`.
- Testes unitários: catálogo, propagação, fusão, alertas, auditoria.
