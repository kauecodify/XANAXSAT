# XanaxSat Portal

Frontend React do **XanaxSat** — extensão do BioMapSatWeb Portal (COP orbital),
com dashboard CesiumJS, catálogo orbital e painel de alertas.

## Componentes

| Arquivo | Papel |
|---|---|
| `src/XanaxSatDashboard.jsx` | COP orbital com CesiumJS (posições 1 Hz via WebSocket, filtros LEO/MEO/GEO/HEO) |
| `src/OrbitalCatalog.jsx` | lista/pesquisa do catálogo orbital |
| `src/AlertsPanel.jsx` | alertas em tempo real com severidade e acknowledgment (registrado no ledger) |
| `src/api.js` | cliente REST + WebSocket da `xanaxsat-api` |

## Desenvolvimento

```bash
cd portal
npm install
VITE_XANAXSAT_API=http://localhost:8080 npm run dev
```

Variáveis de ambiente:

- `VITE_XANAXSAT_API` — URL da `xanaxsat-api` (padrão `http://localhost:8080`).
- `VITE_XANAXSAT_PROFILE` — perfil RBAC (`operator`, `analyst`, `manager`, `auditor`, `partner`).
- `VITE_CESIUM_TOKEN` — token Cesium Ion (opcional; imagens públicas funcionam sem).

## Integração com o BioMapSatWeb Portal

Os componentes são montados como rotas do portal existente, herdando
autenticação OIDC/PKI e o design system do BioMapSatWeb. O `api.js` aceita a
URL da API por variável de ambiente, sem alteração de código.
