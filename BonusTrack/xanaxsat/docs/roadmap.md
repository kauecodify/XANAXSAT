# XanaxSat — Roadmap Faseado

## Fase 1 — Piloto (0–6 meses)

**Meta:** piloto funcional em até 30 dias; operação contínua em 6 meses.

| Marco | Prazo | Entrega |
|---|---|---|
| M1.1 | Dia 30 | Piloto funcional: SGDC + 1 SDR (estação piloto) + catálogo orbital + portal MVP (COP orbital) no BRLIA |
| M1.2 | Mês 2 | Ingestão TLE/GP público automática; correlação RF × catálogo > 90% (LEO > 30° elev.) |
| M1.3 | Mês 3 | Alertas de novo objeto + emissão anômala em produção; ledger merkle ativo |
| M1.4 | Mês 4 | 2ª estação (validação de geolocalização por DF/AoA) |
| M1.5 | Mês 6 | 72 h de operação contínua validadas; SLA de catálogo/alertas 99,9% |

## Fase 2 — Expansão (6–18 meses)

| Marco | Prazo | Entrega |
|---|---|---|
| M2.1 | Mês 9 | Radar ativo (SABER SENTIR-M20) integrado; fusão RF + radar |
| M2.2 | Mês 11 | EO/IR (XSIS 222A / ATENA) integrado; astrometria e correlação óptica |
| M2.3 | Mês 13 | IA de anomalias em produção (manobra não anunciada, aproximação suspeita) |
| M2.4 | Mês 15 | Cooperação Índia (SpaceKidz/Adiance): hardware qualificado, regras de origem |
| M2.5 | Mês 18 | 10.000+ objetos rastreados simultâneos; 3+ estações |

## Fase 3 — Operação plena (18–36 meses)

| Marco | Prazo | Entrega |
|---|---|---|
| M3.1 | Mês 22 | Auditoria STF em produção: provas merkle acessíveis aos auditores |
| M3.2 | Mês 26 | Interoperabilidade Mercosul: API de parceiros (catálogo público) |
| M3.3 | Mês 30 | Integração completa com BioMapSatWeb Portal (COP unificado) e Torch-X |
| M3.4 | Mês 33 | 50.000+ objetos catalogados; detritos incluídos; SGDC-2 como rota secundária |
| M3.5 | Mês 36 | Certificação de operação plena; pentest externo; revisão de soberania |

## Critérios de saída por fase

- **Fase 1:** latência detecção→alerta < 5 s (RF/radar), < 30 s (óptico); zero perda de
  alertas em queda de enlace de 1 h (DTN validada).
- **Fase 2:** fusão multi-sensor com confiança > 0,9 em trilhas de ativos brasileiros;
  dupla fonte em todos os componentes críticos.
- **Fase 3:** auditoria STF sem divergência de raiz em 12 meses; API de parceiros com
  rate limit e sem vazamento de dado sensível (pentest aprovado).

## Riscos macro do cronograma

- Atraso em homologação de hardware (EED/Índia) → antecipar qualificação em lab (HIL).
- Credenciamento Space-Track → operar com TLE/GP público até credenciamento.
- Dependência de banda Ka do SGDC → rota terrestre (RNP) como primária no piloto.
