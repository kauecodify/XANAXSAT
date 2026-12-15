# xanaxsat-ai — Models

Modelos treinados substituem as heurísticas de `main.py` quando presentes.

| Arquivo esperado | Tarefa | Formato |
|---|---|---|
| `object_classifier.onnx` | classificação ativo/inativo/detrito/desconhecido | ONNX |
| `emission_anomaly.onnx` | detecção de emissão anômala (jamming/spoofing) a partir de features espectrais | ONNX |
| `maneuver_detector.onnx` | detecção de manobra não anunciada em séries de trilhas | ONNX |

Pipeline de treinamento (Fase 2 do roadmap):

1. Dados: observações rotuladas das estações piloto + catálogo público
   (feedback de correlação CSpOC como rótulo fraco).
2. Features: SNR, largura de banda, ciclo de duty, estabilidade de Doppler,
   variação de elementos orbitais.
3. Treino: PyTorch → export ONNX; validação contra heurísticas (nunca pior).
4. Deploy: modelo versionado neste diretório, carregado no start; rollback
   mantendo a heurística determinística como fallback.
