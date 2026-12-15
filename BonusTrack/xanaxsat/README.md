# XanaxSat — Sensor Orbital de Vigilância em Tempo Real

**XanaxSat** é um sensor orbital de *Space Domain Awareness* (SDA) que detecta, classifica
e rastreia em tempo real todos os objetos em órbita da Terra (LEO, MEO, GEO, HEO) —
satélites ativos, detritos catalogados e objetos não catalogados — por meio de
sensoriamento RF passivo (SDR), radar ativo e EO/IR, com fusão multi-sensor e IA de borda.

## O que é

- **Escuta** sinais RF de satélites (bandas L, S, C, X, Ku, Ka) via SDR de banda larga.
- **Detecta** objetos por radar ativo e por assinatura óptica (EO/IR), quando disponíveis.
- **Cruza** observações com catálogos orbitais (TLE/GP público e catálogo próprio) para
  identificar, classificar e rastrear cada objeto.
- **Estima** trajetória (SGP4/SDP4 + propagação própria), status operacional e **intenção**
  (manobra não anunciada, aproximação suspeita, emissão anômala).
- **Publica** eventos em tempo real no BioMapSatWeb via NATS, para o portal COP e alertas.

## O que NÃO é

- Não é uma arma: não realiza interferência (jamming), spoofing ou neutralização.
- Não substitui o SGDC, o SABER SENTIR-M20 ou o OTH 0200 Skywave — **complementa**
  a camada de sensoriamento orbital.
- Não armazena dados fora do território nacional.

## Diferencial de soberania

| Camada | Soberania |
|---|---|
| Hardware | SDR/FPGA/antena phased-array com produção ou integração por EED brasileira (IACIT, AEL, Embraer/Savis, Omnisys) e chips de parceiros soberanos (Índia, Mercosul) |
| Firmware | Código aberto ou licenciado com **posse do código-fonte** pelo Estado brasileiro |
| Software | Microsserviços `xanaxsat-*` no BRLIA-Sovereign-Cloud, logs imutáveis e geo-fencing |
| Dados | Ceph/MinIO nacional, retenção configurável, auditoria STF/MPF/Defesa |

## Arquitetura

```mermaid
flowchart TB
    subgraph Portal["Camada de Aplicação (BioMapSatWeb Portal + XanaxSat Dashboard)"]
        COP[COP orbital] --- AL[Alertas de aproximação] --- CAT[Catálogo] --- AUD[Auditoria STF]
    end
    subgraph Svc["Camada de Serviços XanaxSat (NATS + FastAPI)"]
        catalog[xanaxsat-catalog] --- track[xanaxsat-track] --- fusion[xanaxsat-fusion] --- ai[xanaxsat-ai]
        alert[xanaxsat-alert] --- audit[xanaxsat-audit] --- api[xanaxsat-api]
    end
    subgraph Edge["Camada de Sensoriamento (Edge)"]
        sdr[SDR RF] --- radar[Radar ativo] --- eoir[EO/IR] --- fpga[FPGA]
        agent[xanaxsat-edge]
    end
    subgraph Comms["Camada de Comunicação (BioMapSatWeb Core)"]
        dtn[DTN Bundle v7] --- geo[Geo-Routing] --- qos[QoS] --- isl[ISL / SGDC / CBERS]
    end
    subgraph Sec["Camada de Segurança e Soberania (BioMapSatWeb Guard/Ledger/PKI)"]
        pqc[PQC] --- gf[Geo-Fencing] --- ilog[Logs Imutáveis] --- pki[PKI / Zero-Trust / RBAC]
    end
    subgraph Infra["Camada de Infraestrutura (BRLIA-Sovereign-Cloud)"]
        k8s[Kubernetes] --- nats[NATS] --- pg[PostgreSQL] --- redis[Redis] --- minio[Ceph/MinIO] --- prom[Prometheus]
    end
    Edge -->|"observações"| Svc
    Svc -->|"xanaxsat.* (NATS)"| Portal
    Svc --> Infra
    Edge --> Comms
    Sec --- Svc
```

Fluxo de dados principal:

```
SDR/Radar/EO-IR → xanaxsat-edge → (NATS: xanaxsat.observations)
  → xanaxsat-fusion (correlação + trilha) → xanaxsat-catalog (correlação com TLE/GP)
  → xanaxsat-track (propagação SGP4) → xanaxsat-ai (anomalias/intenção)
  → xanaxsat-alert (conjunção, aproximação, novo objeto, manobra, emissão)
  → xanaxsat-audit (merkle tree imutável) → xanaxsat-api → Portal COP
```

## Pré-requisitos

- Docker + Docker Compose (execução local) **ou** cluster Kubernetes do BRLIA-Sovereign-Cloud.
- NATS, PostgreSQL, Redis e MinIO (fornecidos pelo `deploy/docker-compose.yaml` em local,
  ou pelos serviços existentes do BRLIA em produção).
- Python 3.11+ (desenvolvimento) e Node 18+ (portal).

## Como executar localmente

```bash
cd BonusTrack/xanaxsat
docker compose -f deploy/docker-compose.yaml up --build
```

Serviços expostos:

| Serviço | URL |
|---|---|
| `xanaxsat-api` | http://localhost:8080 (OpenAPI em `/docs`) |
| Portal (build do dev) | http://localhost:5173 |
| NATS monitor | http://localhost:8222 |
| MinIO console | http://localhost:9001 |

## Como executar no BRLIA

```bash
kubectl apply -f deploy/k8s/namespace.yaml
kubectl apply -f deploy/k8s/
```

Os manifestos assumem que NATS, PostgreSQL, Redis e MinIO do BRLIA já existem no
namespace `xanaxsat` (ver `deploy/k8s/*.yaml`; ajuste os endpoints no ConfigMap).

## Integração com o BioMapSatWeb

- Tópicos NATS publicados: `xanaxsat.positions`, `xanaxsat.tracks`, `xanaxsat.alerts`,
  `xanaxsat.catalog`, `xanaxsat.audit`, `xanaxsat.observations`.
- Tópicos consumidos: `biomapsatweb.>`.
- API REST/gRPC/WebSocket: ver `docs/protocol.md` e `services/xanaxsat-api/openapi.yaml`.
- Portal: componentes React em `portal/src/` prontos para montar no BioMapSatWeb Portal.

## Testes

```bash
cd BonusTrack/xanaxsat
python -m pytest tests/ -q
```

## Simulador

```bash
python sim/orbital_sim.py --objects 1200 --duration 3600   # 1200+ objetos LEO/MEO/GEO/HEO
python sim/rf_sim.py --duration 60                          # sinais RF simulados para o edge
```

## Roadmap resumido

1. **Fase 1 (0–6 meses):** piloto — SGDC + 1 SDR + 1 estação terrena + catálogo orbital + portal MVP (COP orbital).
2. **Fase 2 (6–18 meses):** radar + EO/IR + fusão multi-sensor + IA de anomalias + cooperação Índia.
3. **Fase 3 (18–36 meses):** operação plena, auditoria STF, interoperabilidade Mercosul, API de parceiros.

Detalhes em `docs/roadmap.md`.
