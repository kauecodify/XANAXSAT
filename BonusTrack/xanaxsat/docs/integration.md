# XanaxSat — Plano de Integração

## 1. BRLIA-Sovereign-Cloud

| Componente | Uso no XanaxSat |
|---|---|
| Kubernetes | namespace `xanaxsat`; deployments com 2+ réplicas, PDB, NetworkPolicy |
| NATS (JetStream) | barramento `xanaxsat.*`; streams por tópico (ver docs/protocol.md) |
| PostgreSQL | catálogo orbital, trilhas históricas, metadados do ledger |
| Redis | cache de posições quentes (1 Hz), rate limit da API |
| Ceph/MinIO | snapshots do ledger, dados brutos de observação, feeds TLE |
| Prometheus + OpenTelemetry | métricas (`xanaxsat_*`), ServiceMonitor, traces distribuídos |

Variáveis de conexão via ConfigMap/Secret (`deploy/k8s/xanaxsat-config.yaml`).

## 2. BioMapSatWeb

- **Core (DTN/Geo-Routing):** pacotes do edge usam o transporte DTN Bundle v7 do core;
  `xanaxsat` publica em NATS e consome `biomapsatweb.>` para comandos e correlação
  com sensores de superfície.
- **Guard:** geo-fencing e bloqueio de rota estrangeira (docs/security.md §5).
- **Ledger/PKI:** PKI de workloads e raízes merkle espelhadas no ledger do ecossistema.
- **Portal:** componentes React de `portal/src/` montados como páginas do portal
  BioMapSatWeb (mesma autenticação OIDC, mesmo design system).

## 3. Infraestrutura espacial brasileira

| Ativo | Integração |
|---|---|
| SGDC (GEO 75°W, X/Ka) | enlace de comando do edge + downlink de dados agregados |
| SGDC-2 (planejamento) | capacidade Ka adicional para Amazônia (rota secundária) |
| CBERS-4A/6 | correlação opcional de observação da Terra (via `biomapsatweb.fusion`) |
| Estações AEB (Alcântara, Cuiabá, Santa Maria) e Defesa | hospedagem de edges XanaxSat (SDR/radar/EO-IR) |
| Xmobots Shelter / SARP Harpia | recepção de alertas via `biomapsatweb.alerts` |

## 4. Sensores de superfície (correlação complementar)

| Sensor | Papel na correlação |
|---|---|
| SABER SENTIR-M20 (Embraer/CTEx, SAR X) | radar ativo de superfície, RCS de suporte |
| OTH 0200 Skywave (IACIT) | vigilância além do horizonte, correlação de trajetórias |
| XSIS 222A (Xmobots, EO/IR) | confirmação óptica de passagens |
| ATENA (ARES) | alça optrônica de suporte |
| Monuv VMS | vídeo de estações, evidência de anomalias no solo |
| AEL Torch-X | C2: alertas XanaxSat entram no quadro comum operacional |
| DroneBlocker / SIMAD / ReDrone | correlação de ameaças próximas ao solo (defensivo) |

## 5. SDRs, FPGAs e chips (estado da arte 2025–2026)

| Função | Candidatos primários | Observação soberana |
|---|---|---|
| SDR banda larga | Ettus USRP X410; ADI ADRV9009/ADRV9029; LimeSDR X; BladeRF 2.0 micro | exigir posse do firmware/licença perpétua |
| RF direto em FPGA | Xilinx Zynq UltraScale+ RFSoC Gen 3/4 | pipeline próprio (`firmware/fpga`) |
| FPGA | Versal AI Edge; Intel Agilex 7; Lattice CertusPro-NX (baixo consumo) | CertusPro-NX para segunda fonte |
| IA de borda | NVIDIA Jetson Orin NX/AGX; Hailo-8; Google Coral | dual-source Hailo + Jetson |
| Criptografia | Infineon OPTIGA TPM 2.0 PQC; NXP EdgeLock | Kyber/Dilithium in-device |
| Antenas | phased-array L/S/C/X; refletoras GEO; conformes LEO | integração por EED nacional |
| Parceiros soberanos | Índia: SpaceKidz, Adiance; Mercosul: integradores locais; CEITEC (RF, se disponível) | regras de origem em docs/governance.md |

Regra geral: nenhuma dependência crítica de fornecedor único (EUA ou China); todo
componente crítico tem segunda fonte; firmware com posse pelo Estado.

## 6. Testes de integração e validação

1. **Lab (HIL):** SDR real + `sim/rf_sim.py` injetado; validar classificação RF e
   latência detecção→alerta < 5 s.
2. **Fábrica:** `docker compose up` completo com `orbital_sim.py` publicando 1.200
   objetos; validar pipeline NATS → API → WebSocket.
3. **Campo:** 72 h contínuas na estação piloto; comparar trilhas XanaxSat × catálogo
   CSpOC (meta: > 95% de correlação em LEO > 30° elevação).
4. **Resiliência:** derrubar enlace edge→BRLIA por 1 h; validar DTN e retransmissão
   sem perda de alertas.
5. **Segurança:** tentativa de pacote não assinado (deve ser rejeitado), rota simulada
   estrangeira (deve ser retida pelo Guard).
