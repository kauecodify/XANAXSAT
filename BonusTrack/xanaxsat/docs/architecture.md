# XanaxSat — Documento de Arquitetura

## 1. Visão geral

O XanaxSat é um **módulo adicional** do ecossistema BioMapBR/BioMapSatWeb. Ele não
substitui nenhum componente existente: estende a camada de sensoriamento orbital com
capacidade de vigilância de todos os objetos em órbita (SDA — Space Domain Awareness),
executando-se no BRLIA-Sovereign-Cloud e publicando eventos no barramento NATS do
BioMapSatWeb.

## 2. Diagrama de blocos detalhado

```mermaid
flowchart TB
    subgraph Sensors["Estação terrena / Edge"]
        SDR[SDR banda larga<br/>L/S/C/X/Ku/Ka]
        RADAR[Radar ativo X/Ku<br/>SABER SENTIR-M20 opcional]
        EOIR[EO/IR telescópio<br/>XSIS 222A / ATENA]
        FPGA[FPGA RFSoC / Versal<br/>FFT, detecção, AoA]
        JETSON[Jetson Orin / Hailo-8<br/>IA de borda]
        AGENT[xanaxsat-edge agent]
        SDR --> FPGA --> JETSON --> AGENT
        RADAR --> AGENT
        EOIR --> AGENT
    end

    subgraph Core["BRLIA-Sovereign-Cloud (namespace xanaxsat)"]
        NATS[(NATS JetStream)]
        CATALOG[xanaxsat-catalog]
        TRACK[xanaxsat-track]
        FUSION[xanaxsat-fusion]
        AI[xanaxsat-ai]
        ALERT[xanaxsat-alert]
        AUDIT[xanaxsat-audit]
        API[xanaxsat-api]
        PG[(PostgreSQL)]
        REDIS[(Redis)]
        MINIO[(Ceph/MinIO)]
    end

    subgraph Web["BioMapSatWeb"]
        PORTAL[Portal COP + XanaxSat Dashboard]
        GUARD[Guard / PKI / Ledger]
        CORE[Core DTN / Geo-Routing]
    end

    AGENT -->|"xanaxsat.observations"| NATS
    NATS --> FUSION
    NATS --> CATALOG
    CATALOG <-->|"TLE/GP"| TRACK
    FUSION -->|"trilhas"| TRACK
    TRACK -->|"posições 1 Hz"| NATS
    TRACK --> AI
    AI --> ALERT
    ALERT -->|"xanaxsat.alerts"| NATS
    AUDIT --> MINIO
    API <--> PG
    API <--> REDIS
    NATS --> API
    API --> PORTAL
    GUARD --- AUDIT
    CORE --- AGENT
```

## 3. Microsserviços

### 3.1 `xanaxsat-edge` (`firmware/edge-agent/`)

- **Responsabilidade:** adquirir dados dos sensores (SDR, radar, EO/IR), executar
  processamento FPGA + IA de borda, empacotar observações e publicar em NATS (ou
  armazenar em cache DTN local quando o enlace cair).
- **Entradas:** IQ samples do SDR, retornos de radar, frames EO/IR, efemérides do
  apontamento.
- **Saídas:** pacotes `XanaxSatObservation` no tópico `xanaxsat.observations`.
- **Dependências:** driver SDR (`sdr_driver.py`), interface FPGA (`fpga_interface.py`),
  classificador RF (`rf_classifier.py`), BioMapSatWeb Core para transporte DTN.

### 3.2 `xanaxsat-catalog` (`services/xanaxsat-catalog/`)

- **Responsabilidade:** manter o catálogo orbital próprio: ingere TLE/GP público
  (CSpOC/celestrak), registros do Space-Track (se credenciado) e objetos criados por
  observações não correlacionadas. Persiste em PostgreSQL, cacheia em Redis.
- **Entradas:** `xanaxsat.observations` (objetos não correlacionados), feeds TLE/GP,
  comandos do operador via API.
- **Saídas:** `xanaxsat.catalog` (adicionar/atualizar objetos), consultas de catálogo
  para `xanaxsat-track` e `xanaxsat-fusion`.
- **Dependências:** PostgreSQL, Redis.

### 3.3 `xanaxsat-track` (`services/xanaxsat-track/`)

- **Responsabilidade:** propagação orbital SGP4/SDP4 (via `sgp4`/`skyfield` quando
  disponível; propagação Kepleriana de referência embutida), geração de posições a 1 Hz
  para todos os objetos rastreados, atualização de elementos por observação
  (differential correction simplificada), suporte a manobras (delta-v).
- **Entradas:** TLE/GP do catálogo, observações fundidas do `xanaxsat-fusion`.
- **Saídas:** `xanaxsat.positions` (ECI/ECF, 1 Hz), `xanaxsat.tracks`.
- **Dependências:** catálogo via NATS.

### 3.4 `xanaxsat-fusion` (`services/xanaxsat-fusion/`)

- **Responsabilidade:** fusão multi-sensor — associar observações RF, radar, ópticas e
  de catálogo em trilhas únicas (gating angular + Mahalanobis simplificado, atualização
  por filtro α-β), estimar confiança da trilha e detectar objetos não catalogados.
- **Entradas:** `xanaxsat.observations` de N edges.
- **Saídas:** `xanaxsat.tracks` (trilhas fundidas), observações órfãs → catálogo/alerta
  "novo objeto".
- **Dependências:** NATS.

### 3.5 `xanaxsat-ai` (`services/xanaxsat-ai/`)

- **Responsabilidade:** classificação de objetos (ativo/inativo/desconhecido/detrito),
  detecção de anomalias (manobra não anunciada, aproximação suspeita, mudança de padrão
  de emissão) e estimativa de intenção. Modelos em `services/xanaxsat-ai/models/`;
  heurísticas determinísticas de fallback para operar sem modelo treinado.
- **Entradas:** `xanaxsat.tracks`, histórico de emissões RF.
- **Saídas:** classificações e anomalias → `xanaxsat-alert`.
- **Dependências:** NATS.

### 3.6 `xanaxsat-alert` (`services/xanaxsat-alert/`)

- **Responsabilidade:** aplicar regras de alerta: conjunção (risco de colisão),
  aproximação suspeita de ativo brasileiro, novo objeto não catalogado, manobra não
  anunciada de satélite estrangeiro, emissão anômala (jamming/spoofing/interferência).
- **Entradas:** trilhas, posições, anomalias do `xanaxsat-ai`, catálogo.
- **Saídas:** `xanaxsat.alerts` (com severidade, janela de conjunção, probabilidade).
- **Dependências:** NATS.

### 3.7 `xanaxsat-audit` (`services/xanaxsat-audit/`)

- **Responsabilidade:** ledger imutável append-only (merkle tree) de detecções,
  classificações e alertas, com hash do payload e timestamp; snapshot periódico da raiz
  em MinIO + assinatura para auditoria STF/MPF/Defesa.
- **Entradas:** eventos de todos os serviços (`xanaxsat.audit`).
- **Saídas:** `xanaxsat.audit.roots` (raízes assinadas), API de verificação de provas
  de inclusão.
- **Dependências:** MinIO/Ceph, PostgreSQL (metadados).

### 3.8 `xanaxsat-api` (`services/xanaxsat-api/`)

- **Responsabilidade:** API REST (FastAPI + OpenAPI), gRPC e WebSocket para o portal
  BioMapSatWeb: consultar catálogo, trilhas, posições, alertas e provas de auditoria;
  RBAC/ABAC por perfil (operador, analista, gestor, auditor STF/MPF, parceiro).
- **Entradas:** PostgreSQL/Redis, NATS (WebSocket), requisições do portal.
- **Saídas:** JSON/Protobuf, eventos WebSocket em tempo real.
- **Dependências:** PostgreSQL, Redis, NATS.

## 4. Fluxos de dados

### 4.1 RF → edge → fusion → catalog → alert → portal

```mermaid
sequenceDiagram
    participant SDR as SDR/FPGA
    participant EDGE as xanaxsat-edge
    participant NATS as NATS
    participant FUS as xanaxsat-fusion
    participant CAT as xanaxsat-catalog
    participant TRK as xanaxsat-track
    participant AI as xanaxsat-ai
    participant AL as xanaxsat-alert
    participant AUD as xanaxsat-audit
    participant API as xanaxsat-api
    participant P as Portal COP

    SDR->>EDGE: IQ + features espectrais
    EDGE->>EDGE: classificação RF (IA de borda)
    EDGE->>NATS: xanaxsat.observations
    NATS->>FUS: observação
    FUS->>FUS: gating + associação a trilhas
    alt observação correlacionada
        FUS->>NATS: xanaxsat.tracks (atualizada)
    else observação órfã
        FUS->>CAT: candidato a novo objeto
        CAT->>NATS: xanaxsat.catalog (novo objeto)
    end
    NATS->>TRK: trilha/catálogo
    TRK->>NATS: xanaxsat.positions (1 Hz)
    NATS->>AI: trilha + posições
    AI->>AL: anomalias / intenção
    AL->>NATS: xanaxsat.alerts
    AL->>AUD: evento de auditoria
    AUD->>AUD: merkle append
    NATS->>API: posições/alertas
    API->>P: WebSocket tempo real
```

### 4.2 Modo degradado (DTN)

Quando o enlace edge → BRLIA cai, o `xanaxsat-edge` armazena pacotes em cache local
(bundle DTN v7, `deploy` no retorno do enlace) e continua operando; ao reconectar,
retransmite em ordem de prioridade (alertas > trilhas > observações brutais).

## 5. Modelo de ameaças e contramedidas

| Ameaça | Vetor | Contramedida |
|---|---|---|
| Spoofing de observações | Pacote falsificado injetado em NATS | mTLS + assinatura Dilithium do pacote no edge; PKI soberana |
| Comprometimento do edge | Acesso físico na estação | Secure boot, HSM/TPM (Infineon OPTIGA PQC), atestation no enrolment |
| Exfiltração de dados | Roteamento por jurisdição estrangeira | Geo-fencing no Guard do BioMapSatWeb; bloqueio por regra de rota |
| Adulteração de auditoria | Edição de logs | Ledger merkle append-only; raízes assinadas e replicadas em MinIO + STF |
| Jamming adversário do sensor | Interferência no RF | Detecção de emissão anômala (`rf_classifier`), diversidade de sensores (radar/EO) |
| DoS na API | Flood de requisições | Rate limit, mTLS, WAF no portal, RBAC/ABAC |
| Supply chain | Componente comprometido | Regras de origem (docs/governance.md), dupla fonte por componente crítico, posse do firmware |

## 6. Requisitos não funcionais

- **Latência:** detecção → alerta < 5 s (RF/radar), < 30 s (óptico); posições 1 Hz.
- **Disponibilidade:** 99,9% para catálogo e alertas (replicas + PodDisruptionBudget).
- **Escalabilidade:** 50.000+ objetos catalogados, 10.000+ rastreados simultâneos,
  1 Gbps+ de dados RF (processamento FPGA no edge, só features no barramento).
- **Resiliência:** DTN e cache local no edge; operação degradada sem enlaces.
- **Interoperabilidade:** CCSDS, DTN, IP, OpenAPI/gRPC, NATS.
- **Conformidade:** LGPD, legislação espacial (AEB), ITU, Memorando Técnico nº 01/2026.

## 7. Plano de implantação faseado

1. **Fase 1 — Piloto:** 1 SDR + 1 estação (Alcântara ou Cuiabá), catálogo público
   (TLE/GP), propagação + portal MVP, NATS no BRLIA. Meta: 30 dias para piloto funcional.
2. **Fase 2 — Expansão:** + radar (SABER) e EO/IR (XSIS 222A/ATENA), fusão multi-sensor,
   IA de anomalias, 2ª estação (Santa Maria), cooperação Índia (SpaceKidz/Adiance).
3. **Fase 3 — Operação plena:** 50k objetos, auditoria STF em produção, API de parceiros
   Mercosul, integração completa com BioMapSatWeb Portal e Torch-X.
