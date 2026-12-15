# XanaxSat — Especificação de Protocolos

## 1. Pacote XanaxSat (`XanaxSatObservation` / `XanaxSatTrack` / `XanaxSatAlert`)

Todo pacote publicado no barramento usa envelope JSON com cabeçalho comum
(mapeável 1:1 para CBOR/CCSDS no transporte DTN):

```json
{
  "header": {
    "schema": "xanaxsat.observation.v1",
    "msg_id": "obs-20260101T120000Z-000042",
    "sensor_id": "edge-alcantara-sdr-01",
    "sensor_type": "sdr|radar|eoir",
    "source_time": "2026-01-01T12:00:00.000Z",
    "publish_time": "2026-01-01T12:00:00.412Z",
    "priority": "normal|elevated|critical",
    "sovereignty": {
      "classification": "NACIONAL|RESTRITO|SECRETO",
      "geo_fence": ["BR"],
      "no_foreign_route": true
    },
    "signature": {
      "alg": "DILITHIUM3",
      "key_id": "edge-alcantara-sdr-01.2026q1",
      "value": "<base64>"
    }
  },
  "payload": { }
}
```

Regras:

- `msg_id` é único e idempotente; retransmissões DTN repetem o mesmo `msg_id`.
- `priority: critical` apenas para alertas de conjunção/aproximação — fila preferencial.
- `signature` cobre `header` (sem o campo) + `payload`; verificada por todos os consumidores.
- `sovereignty.no_foreign_route: true` obriga geo-routing nacional (Guard do BioMapSatWeb).

### 1.1 `payload` de observação

```json
{
  "object_id": null,
  "rf": {"freq_hz": 2287500000, "band": "S", "bw_hz": 250000, "snr_db": 18.4,
          "modulation": "bpsk", "aoa_deg": {"az": 132.5, "el": 41.0}},
  "radar": {"range_km": 812.4, "doppler_mps": -7412.3, "rcs_m2": 1.2},
  "optical": {"ra_deg": 217.4, "dec_deg": -12.9, "mag": 8.1},
  "station": {"lat_deg": -2.59, "lon_deg": -44.22, "alt_m": 50}
}
```

### 1.2 `payload` de trilha

```json
{
  "track_id": "trk-000123",
  "object_id": "NORAD-44874",
  "state": {"eci_pos_km": [42164.1, 0.0, 0.0], "eci_vel_kms": [0.0, 3.0747, 0.0],
             "epoch": "2026-01-01T12:00:00Z", "frame": "TEME"},
  "orbit_type": "GEO",
  "status": "active|inactive|unknown|debris|uncatalogued",
  "confidence": 0.93,
  "sources": ["sdr", "radar", "catalog"]
}
```

## 2. Tópicos NATS

| Tópico | Produtor | Consumidor | Conteúdo | Retenção |
|---|---|---|---|---|
| `xanaxsat.observations` | edge | fusion, catalog | observações cruas | JetStream 24 h |
| `xanaxsat.tracks` | fusion, track | ai, alert, api | trilhas fundidas | JetStream 7 d |
| `xanaxsat.positions` | track | alert, api | posições 1 Hz (ECI/ECF) | JetStream 1 h |
| `xanaxsat.alerts` | alert | api, portal, audit | alertas com severidade | JetStream 90 d |
| `xanaxsat.catalog` | catalog | track, fusion, api | add/update de objetos | JetStream persistente |
| `xanaxsat.audit` | todos os serviços | audit | eventos para ledger | JetStream persistente |
| `xanaxsat.audit.roots` | audit | STF/MPF via API | raízes merkle assinadas | MinIO + NATS |
| `biomapsatweb.>` | BioMapSatWeb | edge, catalog | comandos/config/correlação | por origem |

Formato de alerta (`payload`):

```json
{
  "alert_id": "alr-20260101T120000Z-000017",
  "kind": "conjunction|suspicious_approach|new_object|unannounced_maneuver|anomalous_emission",
  "severity": "info|warning|critical",
  "object_id": "NORAD-44874",
  "secondary_object_id": "NORAD-53291",
  "tca": "2026-01-01T13:04:11Z",
  "miss_distance_km": 4.2,
  "probability": 0.0021,
  "description": "Conjunção a 4,2 km em TCA 13:04:11Z",
  "audit_ref": "<hash do evento>"
}
```

## 3. API REST (resumo; OpenAPI completo em `services/xanaxsat-api/openapi.yaml`)

| Método | Rota | Perfil mínimo | Descrição |
|---|---|---|---|
| GET | `/healthz` | público | liveness |
| GET | `/v1/catalog/objects` | operador | lista/pagina catálogo (filtros orbit_type, status) |
| GET | `/v1/catalog/objects/{id}` | operador | detalhe de objeto + TLE vigente |
| POST | `/v1/catalog/objects` | analista | cria objeto (ex.: não catalogado confirmado) |
| GET | `/v1/tracks` | operador | trilhas ativas |
| GET | `/v1/tracks/{track_id}/positions` | operador | série temporal de posições |
| GET | `/v1/alerts` | operador | alertas (filtros kind/severity/from) |
| POST | `/v1/alerts/{alert_id}/ack` | operador | acknowledgment com registro em auditoria |
| GET | `/v1/audit/roots` | auditor | raízes merkle assinadas |
| GET | `/v1/audit/proof/{entry_id}` | auditor | prova de inclusão merkle |
| WS | `/v1/ws` | operador | stream `positions`, `tracks`, `alerts` |

Autenticação: mTLS + OIDC (PKI soberana do BioMapSatWeb); RBAC/ABAC por perfil
(`operator`, `analyst`, `manager`, `auditor`, `partner`).

## 4. Protocolo WebSocket do portal

- Endpoint `wss://<api>/v1/ws` (mesma PKI do REST).
- Subscribe: `{"action":"subscribe","topics":["positions","tracks","alerts"],
  "filter":{"orbit_type":"LEO"}}`.
- Servidor empurra envelopes `{"topic":"alerts","payload":{...alerta...}}` a cada evento.
- Reconexão com `Last-Event-ID` para não perder alertas (offset NATS).

## 5. Fusão multi-sensor (pseudocódigo)

```text
function update_tracks(tracks, observation):
    candidates = []
    for track in tracks:
        pred = propagate(track.state, now() - track.state.epoch)
        d_ang = angular_distance(observation.los(), pred.los())        # gating angular
        d_range = |observation.range - pred.range| (se disponível)
        score = mahalanobis2(d_ang, d_range, track.covariance)
        if score < GATE_THRESHOLD:  # ex.: 9.21 (chi², 2 graus, 99%)
            candidates.append((score, track))
    if candidates is empty:
        if observation.snr/confiança >= MIN_NEW_OBJECT:
            orphan_pool.add(observation)          # 3 confirmações → novo objeto
        return
    best = argmin(candidates.score)
    best.track.state = alpha_beta_update(best.track.state, observation)
    best.track.sources.add(observation.sensor_type)
    best.track.confidence = fuse_confidence(best.track.confidence, observation.quality)
    if best.track.object_id is null and best.track.confidence >= MATCH_CATALOG_THRESHOLD:
        request_catalog_correlation(best.track)   # TLE/GP público
```

## 6. Correlação de objetos não catalogados (pseudocódigo)

```text
function correlate_or_create(orphan_pool, catalog):
    for obs in orphan_pool.aged(> 3 observações independentes):
        match = catalog.nearest(obs, max_delta = {ang: 0.5 deg, range: 25 km, doppler: 50 m/s})
        if match:
            catalog.update_elements(match, obs)        # differential correction
            track.link(match.id)
        else:
            obj = catalog.create_uncatalogued(obs)     # ID próprio XS-<ano>-<seq>
            audit.append("new_object", obj)            # ledger imutável
            alerts.publish(kind="new_object", severity="warning", object=obj)
            orphan_pool.remove(obs)
```

## 7. gRPC

`xanaxsat.proto` (resumo): serviços `CatalogService` (ListObjects, GetObject),
`TrackService` (StreamPositions em server-streaming), `AlertService` (Ack, Subscribe),
`AuditService` (GetRoot, VerifyProof). Transporte TLS 1.3 + mTLS obrigatório.
