# XanaxSat — Governança

## 1. Regras de origem e rastreabilidade

Todo componente de hardware e software declara origem em um registro de proveniência
versionado no ledger imutável:

| Campo | Exemplo |
|---|---|
| `component` | `sdr-rf-front-end` |
| `supplier` | EED brasileira (IACIT, AEL, Embraer/Savis, Omnisys) ou parceiro soberano |
| `origin_country` | BR / IN / Mercosul / outro (declarado) |
| `supply_risk` | baixo / médio / crítico |
| `second_source` | fornecedor alternativo obrigatório para itens críticos |
| `firmware_rights` | posse integral / licença perpétua / restrição (bloqueia aquisição) |

Política:

- Nenhum item **crítico** (SDR, FPGA, IA de borda, PQC) pode ter dependência exclusiva
  de um único país ou fornecedor.
- Firmware e RTL são sempre com posse integral do código pelo Estado (ou licença
  perpétua incondicional).
- Mudanças de fornecedor exigem revisão do comitê técnico e registro no ledger.

## 2. Cooperação com a Índia (SpaceKidz, Adiance)

- **Escopo:** sensores, processadores e integração de hardware; intercâmbio técnico.
- **Sem nova tutela:** a Índia não detém controle operacional, acesso a dados
  classificados ou poder de veto; contribuição é de fornecimento e capacitação.
- **Instrumento:** contrato de fornecimento + acordo de cooperação técnica com cláusula
  de posse de código e de não transferência de dados sensíveis.

## 3. Cooperação Mercosul

- **Interoperabilidade:** API de parceiros (perfil `partner`) expõe apenas catálogo
  público (objetos, órbita, status), nunca posições sensíveis de ativos brasileiros.
- **Dados compartilhados:** observações agregadas de objetos catalogados por regra
  acordada; trilhas de interesse comum.
- **Soberania dos dados:** cada parceiro mantém seus dados em seu território; troca é
  sob demanda, logada e auditável.

## 4. API de auditoria para o STF/MPF/Defesa

- Perfil `auditor` com acesso a `/v1/audit/roots` e `/v1/audit/proof/{entry_id}`.
- Provas de inclusão merkle permitem verificação **independente** (código de verificação
  público em `services/xanaxsat-audit/ledger.py`) de que nenhum evento foi alterado ou
  removido.
- Raízes espelhadas em custódia externa (STF/MPF) a cada snapshot; divergência de raiz
  gera alerta crítico automático.
- Acesso auditor é view-only, sem poder de modificar ou apagar registros.

## 5. Compliance

| Norma | Aplicação |
|---|---|
| LGPD | XanaxSat não processa dados pessoais; log de acesso de operadores segue LGPD |
| Legislação espacial (AEB) | registro de operação de sensoriamento orbital; cooperação com AEB |
| ITU | respeito a coordenações de frequências; escuta passiva |
| Memorando Técnico nº 01/2026 | classificação de áreas e organizações, soberania, supervisão judicial |
| Constituição | vedação de vigilância de cidadãos e interceptação de comunicações |

## 6. Política de soberania de dados

1. Dados classificados (`NACIONAL`+) armazenados exclusivamente em Ceph/MinIO nacional.
2. Rotas com `no_foreign_route` verificadas pelo Guard; retenção e alerta em violação.
3. Replicação internacional proibida; backup apenas em território nacional.
4. Exceções (ex.: feed TLE público) são apenas de leitura, sem dado sensível no envio.

## 7. Papéis e responsabilidades

| Papel | Responsabilidade |
|---|---|
| Operador | monitoria COP, ack de alertas |
| Analista | criação/correção de objetos, análise de anomalias |
| Gestor | decisões de resposta (human-in-the-loop), aprovação de cooperação |
| Auditor STF/MPF | verificação do ledger, acesso a provas |
| Comitê técnico | origem de componentes, roadmap, Mudanças de fornecedor |
