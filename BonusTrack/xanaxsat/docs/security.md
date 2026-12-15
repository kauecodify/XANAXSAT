# XanaxSat — Plano de Segurança

## 1. Princípios

1. **Zero-trust:** nenhuma comunicação sem mTLS; identidade por workload (SPIFFE-like
   via PKI do BioMapSatWeb); menor privilégio por perfil.
2. **Soberania:** dados classificados nunca roteiam ou repousam fora do território
   nacional; verificação em dois pontos (edge e Guard).
3. **Auditabilidade:** todo evento de segurança e todo alerta vão para o ledger imutável.
4. **Defesa em profundidade:** edge endurecido, barramento assinado, serviços sem
   privilégios, portal conforme OWASP.

## 2. PKI soberana

- **Raiz:** autoridade certificadora dedicada ao XanaxSat sob a PKI do BioMapSatWeb
  (compatível com ICP-Brasil quando aplicável a pessoas físicas/jurídicas).
- **Certificados de workload:** cada microsserviço e cada edge tem identidade própria
  (`spiffe://xanaxsat/ns/xanaxsat/sa/<serviço>`); renovação automática a 24 h.
- **Certificados de sensor:** cada SDR/radar/EO-IR tem par de chaves no HSM/TPM local;
  enrolment presencial, registrado no ledger.

## 3. Criptografia pós-quântica (PQC)

| Uso | Algoritmo primário | Fallback |
|---|---|---|
| KEM (troca de chaves) | CRYSTALS-Kyber-768 | X25519 + Kyber híbrido |
| Assinatura de pacotes | CRYSTALS-Dilithium3 | Ed25519 (híbrido) |
| Assinatura de raízes merkle | CRYSTALS-Dilithium5 | RSA-4096 (transição) |
| HSM no edge | Infineon OPTIGA TPM 2.0 (PQC), NXP EdgeLock | HSM de rede na estação |

Estratégia híbrida: durante a transição, todo canal carrega segredo clássico + KEM PQC
e assinatura clássica + Dilithium; um algoritmo quebrado não compromete o canal.

## 4. Gestão de chaves

- **HSM em estações terrenas e no edge:** chaves nunca saem do dispositivo; operações
  de assinatura in-device.
- **Rotação:** chaves de assinatura de pacote: 90 dias; identidades de workload: 24 h;
  chaves de catálogo (integridade do feed TLE próprio): 1 ano.
- **Backup:** chave de recuperação da CA em HSM dual-control (2 custodiantes), log no
  ledger.

## 5. Geo-fencing de dados

- **Regras:** pacotes com `sovereignty.no_foreign_route: true` só trafegam por
  enlaces nacionais (SGDC, links terrestres da RNP/Defesa, ISL nacionais). Dados de
  posições de ativos brasileiros e alertas de aproximação são sempre `no_foreign_route`.
- **Verificação:** o Guard do BioMapSatWeb valida a rota (AS-path e geo-IP dos saltos);
  rota estrangeira → pacote retido em fila nacional + alerta de segurança no ledger.
- **Armazenamento:** Ceph/MinIO nacional, com retenção configurável (padrão: raw 7 dias,
  trilhas 2 anos, alertas 10 anos, ledger permanente).

## 6. Ledger imutável (auditoria STF)

- Estrutura: merkle tree append-only (`services/xanaxsat-audit/ledger.py`); cada folha é
  `SHA-256(header_sem_assinatura + payload + timestamp + prev_root)`.
- Raiz assinada (Dilithium5) e publicada a cada 1.000 eventos ou 5 minutos; snapshot em
  MinIO + espelho para custódia do STF/MPF.
- Provas de inclusão expostas em `/v1/audit/proof/{entry_id}` para verificação
  independente por auditor.

## 7. Zero-trust, RBAC/ABAC e detecção de intrusão

- **RBAC:** perfis `operator`, `analyst`, `manager`, `auditor` (STF/MPF), `partner`
  (Índia/Mercosul, view-only de catálogo público).
- **ABAC:** atributos (classificação do dado, nacionalidade do usuário, origem da
  sessão) decidem acesso a posições sensíveis.
- **Detecção de intrusão:** anomalias de tráfego (Prometheus + regras), assinaturas
  inválidas (tentativa de injeção) e acessos fora de horário/padrão geram alerta no
  próprio ledger e bloqueio temporário da identidade.

## 8. Segurança do portal (OWASP Top 10)

- CSP estrita (`default-src 'self'`), sem inline JS; dependências pinadas e auditadas.
- MFA obrigatório para operador/analista/gestor; auditor via certificado ICP-Brasil.
- Sessões curtas, tokens de 15 min com refresh PKCE; headers `HSTS`, `X-Frame-Options: DENY`.
- Validação server-side de todos os filtros; saída sempre codificada (anti-XSS).
- Testes: SAST no CI, DAST trimestral, pentest anual por terceiro nacional.

## 9. Ética e legalidade

- Escopo estrito: Space Domain Awareness de objetos orbitais. Vedado o uso para
  vigilância de cidadãos ou interceptação de comunicações privadas (Constituição, LGPD).
- Decisões de engajamento são sempre humanas, registradas no ledger e auditáveis.
- Conformidade com AEB (regime de autorização), ITU (coordenação de frequências) e o
  Memorando Técnico nº 01/2026.
